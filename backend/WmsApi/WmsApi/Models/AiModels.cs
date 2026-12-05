namespace WmsApi.Models;

// Entities of the AI Predictive Maintenance module (stored in the operational database DB1,
// managed by AiDbContext so that existing databases get the new tables without being recreated).

public static class AiStatus
{
    public const string Pending = "PENDING_APPROVAL";     // waiting for a human decision
    public const string Informational = "INFORMATIONAL";   // no approval needed (e.g. keep monitoring)
    public const string Approved = "APPROVED";
    public const string Rejected = "REJECTED";
    public const string Completed = "COMPLETED";
    public const string Superseded = "SUPERSEDED";         // replaced by a newer prediction
}

public static class AiRisk
{
    public static int Rank(string level) => level switch
    {
        "CRITICAL" => 4, "HIGH" => 3, "MEDIUM" => 2, _ => 1
    };
}

public class Equipment
{
    public int Id { get; set; }
    public string Code { get; set; } = "";          // e.g. CONV-001
    public string Name { get; set; } = "";
    public string Category { get; set; } = "";      // Conveyor / Motor / Pump / Fan
    public string MachineType { get; set; } = "L";  // L / M / H - input of the ML model
    public bool IsActive { get; set; } = true;
}

public class EquipmentReading
{
    public int Id { get; set; }
    public int EquipmentId { get; set; }
    public Equipment? Equipment { get; set; }
    public DateTime RecordedAt { get; set; } = DateTime.UtcNow;
    public double AirTemperatureK { get; set; }
    public double ProcessTemperatureK { get; set; }
    public double RotationalSpeedRpm { get; set; }
    public double TorqueNm { get; set; }
    public double ToolWearMin { get; set; }
    public string Source { get; set; } = "SEED";    // SEED / MANUAL / SENSOR
}

public class ModelVersion
{
    public int Id { get; set; }
    public string Version { get; set; } = "";       // e.g. rf-ai4i-v1
    public string Algorithm { get; set; } = "";
    public double Threshold { get; set; }
    public DateTime RegisteredAt { get; set; } = DateTime.UtcNow;
    public bool IsActive { get; set; } = true;
}

public class AiPrediction
{
    public int Id { get; set; }
    public int EquipmentId { get; set; }
    public Equipment? Equipment { get; set; }
    public int ReadingId { get; set; }
    public EquipmentReading? Reading { get; set; }
    public int ModelVersionId { get; set; }
    public ModelVersion? ModelVersion { get; set; }
    public double FailureProbability { get; set; }   // 0..1
    public string RiskLevel { get; set; } = "LOW";   // LOW / MEDIUM / HIGH / CRITICAL
    public double AlertThreshold { get; set; }
    public bool PredictedFailure { get; set; }
    public string Summary { get; set; } = "";        // SHAP explanation in words
    public string ResultJson { get; set; } = "{}";   // full AI response (explanation, diagnosis, oversight)
    public DateTime PredictedAt { get; set; } = DateTime.UtcNow;
}

public class AiRecommendation
{
    public int Id { get; set; }
    public int PredictionId { get; set; }
    public AiPrediction? Prediction { get; set; }
    public int EquipmentId { get; set; }
    public string ActionType { get; set; } = "";     // MONITOR / INSPECTION / PLANNED_MAINTENANCE / IMMEDIATE_STOP
    public string Title { get; set; } = "";
    public string Description { get; set; } = "";
    public int Priority { get; set; }                // 1 (most urgent) .. 5
    public double? DeadlineHours { get; set; }
    public double EstimatedCostEur { get; set; }
    public double EstimatedDowntimeHours { get; set; }
    public double ExpectedSavingEur { get; set; }
    public bool RequiresApproval { get; set; }
    public string OversightNotes { get; set; } = ""; // why a human must look at it
    public string Status { get; set; } = AiStatus.Pending;
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
    public string? DecidedBy { get; set; }           // username (pseudonymised after the retention period)
    public DateTime? DecidedAt { get; set; }
    public string? DecisionReason { get; set; }
}

public class MaintenanceAction
{
    public int Id { get; set; }
    public int RecommendationId { get; set; }
    public AiRecommendation? Recommendation { get; set; }
    public int EquipmentId { get; set; }
    public string PerformedBy { get; set; } = "";
    public DateTime CompletedAt { get; set; } = DateTime.UtcNow;
    public string? Notes { get; set; }
}

// Append-only journal: rows are never updated by the application (except pseudonymisation
// of the username after the retention period).
public class MaintenanceAuditLog
{
    public long Id { get; set; }
    public DateTime Timestamp { get; set; } = DateTime.UtcNow;
    public string ActorType { get; set; } = "SYSTEM"; // AI / USER / SYSTEM
    public string Actor { get; set; } = "";           // "AI:rf-ai4i-v1" or username
    public string Action { get; set; } = "";          // PREDICTION_CREATED, RECOMMENDATION_APPROVED, ...
    public int? EquipmentId { get; set; }
    public int? PredictionId { get; set; }
    public int? RecommendationId { get; set; }
    public string? PreviousStatus { get; set; }
    public string? NewStatus { get; set; }
    public string? Details { get; set; }
}
