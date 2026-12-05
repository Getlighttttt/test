using System.Security.Claims;
using System.Text.Json;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using WmsApi.Data;
using WmsApi.Models;
using WmsApi.Services;

namespace WmsApi.Controllers;

public record ReadingInput(double AirTemperatureK, double ProcessTemperatureK,
    double RotationalSpeedRpm, double TorqueNm, double ToolWearMin);
public record PredictRequest(int EquipmentId, ReadingInput? Reading);
public record ApproveRequest(string? Comment);
public record RejectRequest(string? Reason);
public record CompleteRequest(string? Notes);

// AI Predictive & Prescriptive Maintenance. The AI only advises: every action needs a human decision,
// every step is written to MaintenanceAuditLogs. Reading is allowed for every logged-in user, running the AI,
// deciding and the audit journal are for the dispatcher (Dispecer).
[ApiController]
[Authorize]
[Route("api/ai")]
public class AiMaintenanceController : ControllerBase
{
    private readonly AiDbContext _db;
    private readonly AiMaintenanceService _ai;
    private readonly IConfiguration _config;

    public AiMaintenanceController(AiDbContext db, AiMaintenanceService ai, IConfiguration config)
        => (_db, _ai, _config) = (db, ai, config);

    private string Username => User.Identity?.Name ?? "unknown";

    private static JsonElement? ParseJson(string? json)
    {
        if (string.IsNullOrWhiteSpace(json)) return null;
        try { using var d = JsonDocument.Parse(json); return d.RootElement.Clone(); }
        catch (JsonException) { return null; }
    }

    // Latest prediction (highest id) of every machine.
    private IQueryable<AiPrediction> LatestPredictions() =>
        _db.AiPredictions.Where(p => p.Id == _db.AiPredictions
            .Where(q => q.EquipmentId == p.EquipmentId).Max(q => q.Id));

    private static object PredictionDto(AiPrediction p) => new
    {
        id = p.Id,
        equipmentId = p.EquipmentId,
        failureProbability = p.FailureProbability,
        riskPercent = Math.Round(p.FailureProbability * 100, 1),
        riskLevel = p.RiskLevel,
        alertThreshold = p.AlertThreshold,
        predictedFailure = p.PredictedFailure,
        modelVersion = p.ModelVersion?.Version,
        predictedAt = p.PredictedAt,
        summary = p.Summary
    };

    private object RecommendationDto(AiRecommendation r, string? equipmentCode = null, string? equipmentName = null) => new
    {
        id = r.Id,
        predictionId = r.PredictionId,
        equipmentId = r.EquipmentId,
        equipmentCode,
        equipmentName,
        actionType = r.ActionType,
        title = r.Title,
        description = r.Description,
        priority = r.Priority,
        deadlineHours = r.DeadlineHours,
        estimatedCostEur = r.EstimatedCostEur,
        estimatedDowntimeHours = r.EstimatedDowntimeHours,
        expectedSavingEur = r.ExpectedSavingEur,
        requiresApproval = r.RequiresApproval,
        oversightNotes = r.OversightNotes,
        status = r.Status,
        createdAt = r.CreatedAt,
        decidedBy = User.IsInRole("Dispecer")
            ? r.DecidedBy : null,

        decidedAt = r.DecidedAt,

        decisionReason = User.IsInRole("Dispecer")
            ? r.DecisionReason : null
    };

    private IActionResult AiError(AiUnavailableException ex) =>
        StatusCode(ex.StatusCode, new { message = ex.Message });

    // ------------------------------------------------------------------ dashboard
    [HttpGet("dashboard")]
    public async Task<IActionResult> Dashboard()
    {
        var equipment = await _db.Equipment.Where(e => e.IsActive).ToListAsync();
        var latest = await LatestPredictions().ToListAsync();
        var pendingByEquipment = await _db.AiRecommendations
            .Where(r => r.Status == AiStatus.Pending).Select(r => r.EquipmentId).Distinct().ToListAsync();

        var overview = equipment
            .Select(e => new { e, p = latest.FirstOrDefault(x => x.EquipmentId == e.Id) })
            .OrderByDescending(x => x.p?.FailureProbability ?? -1)
            .Select(x => new
            {
                equipmentId = x.e.Id, code = x.e.Code, name = x.e.Name, category = x.e.Category,
                machineType = x.e.MachineType,
                riskPercent = x.p == null ? (double?)null : Math.Round(x.p.FailureProbability * 100, 1),
                riskLevel = x.p?.RiskLevel,
                predictedAt = x.p?.PredictedAt,
                hasPendingAction = pendingByEquipment.Contains(x.e.Id)
            }).ToList();

        var recent = await _db.AiRecommendations.Include(r => r.Prediction)
            .OrderByDescending(r => r.Id).Take(5).ToListAsync();
        var codes = equipment.ToDictionary(e => e.Id);

        return Ok(new
        {
            equipmentMonitored = equipment.Count,
            highRiskEquipment = latest.Count(p => AiRisk.Rank(p.RiskLevel) >= 3),
            pendingActions = await _db.AiRecommendations.CountAsync(r => r.Status == AiStatus.Pending),
            approvedInProgress = await _db.AiRecommendations.CountAsync(r => r.Status == AiStatus.Approved),
            completedMaintenance = await _db.AiRecommendations.CountAsync(r => r.Status == AiStatus.Completed),
            riskDistribution = new
            {
                low = latest.Count(p => p.RiskLevel == "LOW"),
                medium = latest.Count(p => p.RiskLevel == "MEDIUM"),
                high = latest.Count(p => p.RiskLevel == "HIGH"),
                critical = latest.Count(p => p.RiskLevel == "CRITICAL"),
                notAnalysed = equipment.Count - latest.Count
            },
            riskOverview = overview,
            recentRecommendations = recent.Select(r => RecommendationDto(r,
                codes.TryGetValue(r.EquipmentId, out var e) ? e.Code : null,
                codes.TryGetValue(r.EquipmentId, out var e2) ? e2.Name : null))
        });
    }

    // ------------------------------------------------------------------ equipment
    [HttpGet("equipment")]
    public async Task<IActionResult> EquipmentList()
    {
        var equipment = await _db.Equipment.Where(e => e.IsActive).OrderBy(e => e.Code).ToListAsync();
        var latest = await LatestPredictions().Include(p => p.ModelVersion).ToListAsync();
        var readings = await _db.EquipmentReadings
            .Where(r => r.Id == _db.EquipmentReadings.Where(q => q.EquipmentId == r.EquipmentId).Max(q => q.Id))
            .ToListAsync();

        return Ok(equipment.Select(e =>
        {
            var p = latest.FirstOrDefault(x => x.EquipmentId == e.Id);
            var rd = readings.FirstOrDefault(x => x.EquipmentId == e.Id);
            return new
            {
                id = e.Id, code = e.Code, name = e.Name, category = e.Category, machineType = e.MachineType,
                latestReading = rd == null ? null : (object)new
                {
                    rd.Id, rd.RecordedAt, rd.AirTemperatureK, rd.ProcessTemperatureK,
                    rd.RotationalSpeedRpm, rd.TorqueNm, rd.ToolWearMin, rd.Source
                },
                latestPrediction = p == null ? null : PredictionDto(p)
            };
        }));
    }

    [HttpGet("equipment/{id:int}")]
    public async Task<IActionResult> EquipmentDetail(int id)
    {
        var e = await _db.Equipment.FirstOrDefaultAsync(x => x.Id == id);
        if (e == null) return NotFound(new { message = "Unknown equipment" });

        var readings = await _db.EquipmentReadings.Where(r => r.EquipmentId == id)
            .OrderByDescending(r => r.Id).Take(10).ToListAsync();
        var history = await _db.AiPredictions.Include(p => p.ModelVersion)
            .Where(p => p.EquipmentId == id).OrderByDescending(p => p.Id).Take(20).ToListAsync();
        var current = history.FirstOrDefault();
        AiRecommendation? rec = current == null ? null
            : await _db.AiRecommendations.Where(r => r.PredictionId == current.Id).OrderByDescending(r => r.Id).FirstOrDefaultAsync();

        return Ok(new
        {
            equipment = new { e.Id, e.Code, e.Name, e.Category, e.MachineType },
            latestReading = readings.FirstOrDefault(),
            readings = readings.Select(r => new
            {
                r.Id, r.RecordedAt, r.AirTemperatureK, r.ProcessTemperatureK,
                r.RotationalSpeedRpm, r.TorqueNm, r.ToolWearMin, r.Source
            }),
            latestPrediction = current == null ? null : PredictionDto(current),
            // Full AI answer: SHAP factors, diagnosis, human-oversight block.
            aiResult = current == null ? null : ParseJson(current.ResultJson),
            recommendation = rec == null ? null : RecommendationDto(rec, e.Code, e.Name),
            history = history.Select(p => PredictionDto(p))
        });
    }

    // ------------------------------------------------------------------ predictions
    [Authorize(Roles = "Dispecer")]
    [HttpPost("predict")]
    public async Task<IActionResult> Predict(PredictRequest req, CancellationToken ct)
    {
        var eq = await _db.Equipment.FirstOrDefaultAsync(e => e.Id == req.EquipmentId && e.IsActive, ct);
        if (eq == null) return NotFound(new { message = "Unknown equipment" });

        EquipmentReading? reading;
        if (req.Reading != null)
        {
            var x = req.Reading;
            if (x.AirTemperatureK is < 250 or > 350 || x.ProcessTemperatureK is < 250 or > 380 ||
                x.RotationalSpeedRpm is < 0 or > 5000 || x.TorqueNm is < 0 or > 150 || x.ToolWearMin is < 0 or > 500)
                return BadRequest(new { message = "Sensor values are outside the allowed range." });

            reading = new EquipmentReading
            {
                EquipmentId = eq.Id, AirTemperatureK = x.AirTemperatureK, ProcessTemperatureK = x.ProcessTemperatureK,
                RotationalSpeedRpm = x.RotationalSpeedRpm, TorqueNm = x.TorqueNm, ToolWearMin = x.ToolWearMin,
                Source = "MANUAL", RecordedAt = DateTime.UtcNow
            };
            _db.EquipmentReadings.Add(reading);
            await _db.SaveChangesAsync(ct);
        }
        else
        {
            reading = await _db.EquipmentReadings.Where(r => r.EquipmentId == eq.Id)
                .OrderByDescending(r => r.Id).FirstOrDefaultAsync(ct);
            if (reading == null) return BadRequest(new { message = "No sensor reading for this equipment." });
        }

        try
        {
            var p = await _ai.RunAsync(eq, reading, ct);
            var rec = await _db.AiRecommendations.Where(r => r.PredictionId == p.Id).FirstOrDefaultAsync(ct);
            return Ok(new
            {
                prediction = PredictionDto(p),
                aiResult = ParseJson(p.ResultJson),
                recommendation = rec == null ? null : RecommendationDto(rec, eq.Code, eq.Name)
            });
        }
        catch (AiUnavailableException ex) { return AiError(ex); }
    }

    // Analyse the latest reading of every active machine.
    [Authorize(Roles = "Dispecer")]
    [HttpPost("predict-all")]
    public async Task<IActionResult> PredictAll(CancellationToken ct)
    {
        var equipment = await _db.Equipment.Where(e => e.IsActive).OrderBy(e => e.Code).ToListAsync(ct);
        var done = new List<object>();
        var failed = new List<object>();
        foreach (var eq in equipment)
        {
            var reading = await _db.EquipmentReadings.Where(r => r.EquipmentId == eq.Id)
                .OrderByDescending(r => r.Id).FirstOrDefaultAsync(ct);
            if (reading == null) { failed.Add(new { code = eq.Code, error = "No sensor reading" }); continue; }
            try
            {
                var p = await _ai.RunAsync(eq, reading, ct);
                done.Add(new { code = eq.Code, riskPercent = Math.Round(p.FailureProbability * 100, 1), riskLevel = p.RiskLevel });
            }
            catch (AiUnavailableException ex) when (ex.StatusCode == 503)
            {
                return AiError(ex);          // the AI service is down: no point in trying the rest
            }
            catch (AiUnavailableException ex) { failed.Add(new { code = eq.Code, error = ex.Message }); }
        }
        return Ok(new { analysed = done.Count, failed = failed.Count, results = done, errors = failed });
    }

    // ------------------------------------------------------------------ recommendations
    [HttpGet("recommendations")]
    public async Task<IActionResult> Recommendations([FromQuery] string? status)
    {
        var q = _db.AiRecommendations.AsQueryable();
        if (!string.IsNullOrWhiteSpace(status)) q = q.Where(r => r.Status == status);
        var list = await q.OrderBy(r => r.Priority).ThenByDescending(r => r.Id).Take(200).ToListAsync();
        var eq = await _db.Equipment.ToDictionaryAsync(e => e.Id);
        return Ok(list.Select(r => RecommendationDto(r,
            eq.TryGetValue(r.EquipmentId, out var e) ? e.Code : null,
            eq.TryGetValue(r.EquipmentId, out var e2) ? e2.Name : null)));
    }

    [Authorize(Roles = "Dispecer")]
    [HttpPost("recommendations/{id:int}/approve")]
    public async Task<IActionResult> Approve(int id, ApproveRequest? body)
    {
        var rec = await _db.AiRecommendations.FirstOrDefaultAsync(r => r.Id == id);
        if (rec == null) return NotFound(new { message = "Unknown recommendation" });
        if (rec.Status != AiStatus.Pending)
            return Conflict(new { message = $"Recommendation is already {rec.Status}." });

        var comment = Clean(body?.Comment);
        Transition(rec, AiStatus.Approved, "RECOMMENDATION_APPROVED", comment);
        await _db.SaveChangesAsync();
        return Ok(RecommendationDto(rec));
    }

    [Authorize(Roles = "Dispecer")]
    [HttpPost("recommendations/{id:int}/reject")]
    public async Task<IActionResult> Reject(int id, RejectRequest? body)
    {
        var reason = Clean(body?.Reason);
        if (reason == null || reason.Length < 3)
            return BadRequest(new { message = "A reason is required to reject an AI recommendation." });

        var rec = await _db.AiRecommendations.FirstOrDefaultAsync(r => r.Id == id);
        if (rec == null) return NotFound(new { message = "Unknown recommendation" });
        if (rec.Status != AiStatus.Pending)
            return Conflict(new { message = $"Recommendation is already {rec.Status}." });

        Transition(rec, AiStatus.Rejected, "RECOMMENDATION_REJECTED", reason);
        await _db.SaveChangesAsync();
        return Ok(RecommendationDto(rec));
    }

    [Authorize(Roles = "Dispecer")]
    [HttpPost("recommendations/{id:int}/complete")]
    public async Task<IActionResult> Complete(int id, CompleteRequest? body)
    {
        var rec = await _db.AiRecommendations.FirstOrDefaultAsync(r => r.Id == id);
        if (rec == null) return NotFound(new { message = "Unknown recommendation" });
        if (rec.Status != AiStatus.Approved)
            return Conflict(new { message = "Only an approved recommendation can be completed." });

        var notes = Clean(body?.Notes);
        _db.MaintenanceActions.Add(new MaintenanceAction
        {
            RecommendationId = rec.Id, EquipmentId = rec.EquipmentId, PerformedBy = Username,
            CompletedAt = DateTime.UtcNow, Notes = notes
        });
        Transition(rec, AiStatus.Completed, "MAINTENANCE_COMPLETED", notes);
        await _db.SaveChangesAsync();
        return Ok(RecommendationDto(rec));
    }

    private void Transition(AiRecommendation rec, string newStatus, string action, string? details)
    {
        var previous = rec.Status;
        rec.Status = newStatus;
        if (newStatus is AiStatus.Approved or AiStatus.Rejected)
        {
            rec.DecidedBy = Username;
            rec.DecidedAt = DateTime.UtcNow;
            rec.DecisionReason = details;
        }
        _db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
        {
            ActorType = "USER", Actor = Username, Action = action,
            EquipmentId = rec.EquipmentId, PredictionId = rec.PredictionId, RecommendationId = rec.Id,
            PreviousStatus = previous, NewStatus = newStatus, Details = details
        });
    }

    private static string? Clean(string? s)
    {
        s = s?.Trim();
        return string.IsNullOrEmpty(s) ? null : AiMaintenanceService.Trim(s, 500);
    }

    // ------------------------------------------------------------------ audit & ethics
    [Authorize(Roles = "Dispecer")]
    [HttpGet("audit")]
    public async Task<IActionResult> Audit([FromQuery] int? equipmentId, [FromQuery] int take = 100)
    {
        take = Math.Clamp(take, 1, 500);
        var q = _db.MaintenanceAuditLogs.AsQueryable();
        if (equipmentId != null) q = q.Where(l => l.EquipmentId == equipmentId);
        var logs = await q.OrderByDescending(l => l.Id).Take(take).ToListAsync();
        var codes = await _db.Equipment.ToDictionaryAsync(e => e.Id, e => e.Code);
        return Ok(logs.Select(l => new
        {
            l.Id, l.Timestamp, l.ActorType, l.Actor, l.Action,
            l.EquipmentId, equipmentCode = l.EquipmentId != null && codes.TryGetValue(l.EquipmentId.Value, out var c) ? c : null,
            l.PredictionId, l.RecommendationId, l.PreviousStatus, l.NewStatus, l.Details
        }));
    }

    // Transparency / fairness / privacy information for the "AI Audit & Ethics" page.
    [Authorize(Roles = "Dispecer")]
    [HttpGet("ethics")]
    public async Task<IActionResult> Ethics(CancellationToken ct)
    {
        JsonElement? model = null;
        string? modelError = null;
        try { model = await _ai.GetAsync("/model-info", ct); }
        catch (AiUnavailableException ex) { modelError = ex.Message; }

        var approved = await _db.AiRecommendations.CountAsync(r => r.Status == AiStatus.Approved || r.Status == AiStatus.Completed, ct);
        var rejected = await _db.AiRecommendations.CountAsync(r => r.Status == AiStatus.Rejected, ct);
        var versions = await _db.ModelVersions.OrderByDescending(m => m.Id).ToListAsync(ct);

        return Ok(new
        {
            serviceAvailable = model != null,
            serviceError = modelError,
            model,
            modelVersions = versions.Select(v => new { v.Version, v.Algorithm, v.Threshold, v.RegisteredAt, v.IsActive }),
            humanOversight = new
            {
                approved, rejected,
                totalPredictions = await _db.AiPredictions.CountAsync(ct),
                note = "Every recommendation that changes operation needs an explicit human decision; rejections require a reason."
            },
            dataPolicy = new
            {
                purpose = "Maintenance planning of warehouse equipment only. No monitoring of employee performance.",
                modelInputs = "Machine type and 5 sensor values; no personal data.",
                personalDataStored = "Username of the person who decided / completed an action (audit trail).",
                retentionDays = int.TryParse(_config["Ai:RetentionDays"], out var d) && d > 0 ? d : 365,
                afterRetention = "Usernames are replaced by one-way pseudonyms; technical records are kept.",
                access = "Reading: any logged-in user. Running the AI, deciding, audit journal: role Dispecer."
            }
        });
    }

    [HttpGet("health")]
    public async Task<IActionResult> Health(CancellationToken ct)
    {
        try { return Ok(new { available = true, service = await _ai.GetAsync("/health", ct) }); }
        catch (AiUnavailableException ex) { return Ok(new { available = false, message = ex.Message }); }
    }
}
