using System.Net;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using WmsApi.Data;
using WmsApi.Models;

namespace WmsApi.Services;

public class AiUnavailableException : Exception
{
    public int StatusCode { get; }
    public AiUnavailableException(string message, int statusCode = 503) : base(message) => StatusCode = statusCode;
}

// Talks to the Python AI service, stores the result and writes the audit trail.
// The AI service only COMPUTES; every decision is stored and approved here (accountability).
public class AiMaintenanceService
{
    private readonly AiDbContext _db;
    private readonly IHttpClientFactory _http;
    private readonly ILogger<AiMaintenanceService> _log;

    public AiMaintenanceService(AiDbContext db, IHttpClientFactory http, ILogger<AiMaintenanceService> log)
        => (_db, _http, _log) = (db, http, log);

    public async Task<JsonElement> GetAsync(string path, CancellationToken ct = default)
    {
        try
        {
            using var resp = await _http.CreateClient("ai").GetAsync(path, ct);
            if (!resp.IsSuccessStatusCode)
                throw new AiUnavailableException($"AI service returned {(int)resp.StatusCode}.");
            using var doc = JsonDocument.Parse(await resp.Content.ReadAsStringAsync(ct));
            return doc.RootElement.Clone();
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException)
        {
            throw new AiUnavailableException("AI service is not reachable.");
        }
    }

    // Analyse one reading, persist prediction + recommendation + audit entries.
    public async Task<AiPrediction> RunAsync(Equipment eq, EquipmentReading reading, CancellationToken ct = default)
    {
        var body = new
        {
            machineId = eq.Code,
            type = eq.MachineType,
            airTemperatureK = reading.AirTemperatureK,
            processTemperatureK = reading.ProcessTemperatureK,
            rotationalSpeedRpm = reading.RotationalSpeedRpm,
            torqueNm = reading.TorqueNm,
            toolWearMin = reading.ToolWearMin
        };

        JsonElement root;
        try
        {
            using var resp = await _http.CreateClient("ai").PostAsJsonAsync("/predict", body, ct);
            var text = await resp.Content.ReadAsStringAsync(ct);
            if (resp.StatusCode == HttpStatusCode.UnprocessableEntity)
                throw new AiUnavailableException("AI service rejected the sensor values: " + Trim(text, 300), 400);
            if (!resp.IsSuccessStatusCode)
                throw new AiUnavailableException($"AI service returned {(int)resp.StatusCode}.");
            using var doc = JsonDocument.Parse(text);
            root = doc.RootElement.Clone();
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException)
        {
            _log.LogWarning(ex, "AI service not reachable");
            throw new AiUnavailableException("AI service is not reachable.");
        }

        var pred = root.GetProperty("prediction");
        var modelVersion = await EnsureModelVersionAsync(Str(root, "modelVersion"), Dbl(pred, "modelThreshold"), ct);

        // A newer prediction replaces still-open recommendations of the same machine.
        var open = await _db.AiRecommendations
            .Where(r => r.EquipmentId == eq.Id && r.Status == AiStatus.Pending).ToListAsync(ct);
        foreach (var old in open)
        {
            old.Status = AiStatus.Superseded;
            _db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
            {
                ActorType = "SYSTEM", Actor = "system", Action = "RECOMMENDATION_SUPERSEDED",
                EquipmentId = eq.Id, PredictionId = old.PredictionId, RecommendationId = old.Id,
                PreviousStatus = AiStatus.Pending, NewStatus = AiStatus.Superseded,
                Details = "Replaced by a newer prediction."
            });
        }

        var prediction = new AiPrediction
        {
            EquipmentId = eq.Id,
            ReadingId = reading.Id,
            ModelVersionId = modelVersion.Id,
            FailureProbability = Dbl(pred, "failureProbability"),
            RiskLevel = Str(pred, "riskLevel"),
            AlertThreshold = Dbl(pred, "alertThreshold"),
            PredictedFailure = pred.TryGetProperty("predictedFailure", out var pf) && pf.ValueKind == JsonValueKind.True,
            Summary = root.TryGetProperty("explanation", out var ex2) ? Str(ex2, "summary") : "",
            ResultJson = root.GetRawText(),
            PredictedAt = DateTime.UtcNow
        };
        _db.AiPredictions.Add(prediction);

        var actor = "AI:" + modelVersion.Version;
        AiRecommendation? rec = null;
        if (root.TryGetProperty("recommendation", out var r))
        {
            var oversight = root.TryGetProperty("humanOversight", out var ho) ? ho : default;
            var requires = oversight.ValueKind == JsonValueKind.Object
                && oversight.TryGetProperty("requiresApproval", out var ra) && ra.ValueKind == JsonValueKind.True;
            rec = new AiRecommendation
            {
                Prediction = prediction,
                EquipmentId = eq.Id,
                ActionType = Str(r, "action"),
                Title = Str(r, "title"),
                Description = Str(r, "description"),
                Priority = (int)Dbl(r, "priority"),
                DeadlineHours = r.TryGetProperty("deadlineHours", out var dh) && dh.ValueKind == JsonValueKind.Number ? (int)dh.GetDouble() : null,
                EstimatedCostEur = Dbl(r, "estimatedActionCostEur"),
                EstimatedDowntimeHours = Dbl(r, "estimatedDowntimeHours"),
                ExpectedSavingEur = Dbl(r, "expectedSavingEur"),
                RequiresApproval = requires,
                OversightNotes = OversightText(oversight),
                Status = requires ? AiStatus.Pending : AiStatus.Informational,
                CreatedAt = DateTime.UtcNow
            };
            _db.AiRecommendations.Add(rec);
        }

        await _db.SaveChangesAsync(ct);   // assigns the ids used by the audit rows

        _db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
        {
            ActorType = "AI", Actor = actor, Action = "PREDICTION_CREATED",
            EquipmentId = eq.Id, PredictionId = prediction.Id,
            Details = $"Failure probability {prediction.FailureProbability:P1}, risk {prediction.RiskLevel}."
        });
        if (rec != null)
            _db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
            {
                ActorType = "AI", Actor = actor, Action = "RECOMMENDATION_CREATED",
                EquipmentId = eq.Id, PredictionId = prediction.Id, RecommendationId = rec.Id,
                NewStatus = rec.Status, Details = $"{rec.ActionType}: {rec.Title}"
            });
        await _db.SaveChangesAsync(ct);

        prediction.ModelVersion = modelVersion;
        return prediction;
    }

    private async Task<ModelVersion> EnsureModelVersionAsync(string version, double threshold, CancellationToken ct)
    {
        var mv = await _db.ModelVersions.FirstOrDefaultAsync(m => m.Version == version, ct);
        if (mv != null) return mv;
        foreach (var other in await _db.ModelVersions.Where(m => m.IsActive).ToListAsync(ct))
            other.IsActive = false;
        mv = new ModelVersion
        {
            Version = version, Algorithm = "Random Forest + SHAP", Threshold = threshold,
            RegisteredAt = DateTime.UtcNow, IsActive = true
        };
        _db.ModelVersions.Add(mv);
        _db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
        {
            ActorType = "SYSTEM", Actor = "system", Action = "MODEL_VERSION_REGISTERED", Details = version
        });
        await _db.SaveChangesAsync(ct);
        return mv;
    }

    private static string OversightText(JsonElement o)
    {
        if (o.ValueKind != JsonValueKind.Object) return "";
        var parts = new List<string>();
        if (o.TryGetProperty("reasons", out var reasons) && reasons.ValueKind == JsonValueKind.Array)
            parts.AddRange(reasons.EnumerateArray().Select(x => x.GetString() ?? "").Where(x => x != ""));
        if (o.TryGetProperty("flags", out var flags) && flags.ValueKind == JsonValueKind.Array && flags.GetArrayLength() > 0)
            parts.Add("Flags: " + string.Join(", ", flags.EnumerateArray().Select(x => x.GetString())));
        return Trim(string.Join(" ", parts), 1500);
    }

    public static string Str(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String
            ? v.GetString() ?? "" : "";

    public static double Dbl(JsonElement e, string name) =>
        e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number
            ? v.GetDouble() : 0;

    public static string Trim(string s, int max) => s.Length <= max ? s : s[..max];
}

// Privacy / GDPR storage limitation: after Ai:RetentionDays the usernames in the AI records are
// replaced by a one-way pseudonym (the same person keeps the same pseudonym, so the history of
// decisions stays consistent, but the person is no longer directly identifiable).
public class AiRetentionService : BackgroundService
{
    private readonly IServiceScopeFactory _scopes;
    private readonly IConfiguration _config;
    private readonly ILogger<AiRetentionService> _log;

    public AiRetentionService(IServiceScopeFactory scopes, IConfiguration config, ILogger<AiRetentionService> log)
        => (_scopes, _config, _log) = (scopes, config, log);

    public static string Pseudonym(string username, string salt)
    {
        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(salt + ":" + username.ToLowerInvariant()));
        return "user-" + Convert.ToHexString(hash)[..8].ToLowerInvariant();
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        await Task.Delay(TimeSpan.FromMinutes(1), stoppingToken);
        while (!stoppingToken.IsCancellationRequested)
        {
            try { await RunOnceAsync(stoppingToken); }
            catch (Exception ex) when (ex is not OperationCanceledException)
            { _log.LogWarning(ex, "AI retention job failed"); }
            await Task.Delay(TimeSpan.FromHours(24), stoppingToken);
        }
    }

    public async Task<int> RunOnceAsync(CancellationToken ct)
    {
        var days = int.TryParse(_config["Ai:RetentionDays"], out var d) && d > 0 ? d : 365;
        var salt = _config["Ai:PseudonymSalt"] ?? "wms-ai";
        var cutoff = DateTime.UtcNow.AddDays(-days);
        using var scope = _scopes.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AiDbContext>();
        var changed = 0;

        var logs = await db.MaintenanceAuditLogs
            .Where(l => l.ActorType == "USER" && l.Timestamp < cutoff && !l.Actor.StartsWith("user-"))
            .ToListAsync(ct);
        foreach (var l in logs) { l.Actor = Pseudonym(l.Actor, salt); changed++; }

        var recs = await db.AiRecommendations
            .Where(r => r.DecidedAt != null && r.DecidedAt < cutoff && r.DecidedBy != null && !r.DecidedBy.StartsWith("user-"))
            .ToListAsync(ct);
        foreach (var r in recs) { r.DecidedBy = Pseudonym(r.DecidedBy!, salt); changed++; }

        var actions = await db.MaintenanceActions
            .Where(a => a.CompletedAt < cutoff && !a.PerformedBy.StartsWith("user-"))
            .ToListAsync(ct);
        foreach (var a in actions) { a.PerformedBy = Pseudonym(a.PerformedBy, salt); changed++; }

        if (changed > 0)
        {
            db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
            {
                ActorType = "SYSTEM", Actor = "system", Action = "RETENTION_PSEUDONYMISATION",
                Details = $"{changed} records older than {days} days pseudonymised."
            });
            await db.SaveChangesAsync(ct);
            _log.LogInformation("AI retention: pseudonymised {Count} records.", changed);
        }
        return changed;
    }
}
