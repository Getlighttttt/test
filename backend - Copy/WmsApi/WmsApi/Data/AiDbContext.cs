using Microsoft.EntityFrameworkCore;
using WmsApi.Models;

namespace WmsApi.Data;

// Separate context over the SAME operational database (DB1): the AI tables can be added to an
// already existing database by AiBootstrapper (EnsureCreated cannot add tables to an existing DB).
public class AiDbContext : DbContext
{
    public AiDbContext(DbContextOptions<AiDbContext> options) : base(options) { }

    public DbSet<Equipment> Equipment => Set<Equipment>();
    public DbSet<EquipmentReading> EquipmentReadings => Set<EquipmentReading>();
    public DbSet<ModelVersion> ModelVersions => Set<ModelVersion>();
    public DbSet<AiPrediction> AiPredictions => Set<AiPrediction>();
    public DbSet<AiRecommendation> AiRecommendations => Set<AiRecommendation>();
    public DbSet<MaintenanceAction> MaintenanceActions => Set<MaintenanceAction>();
    public DbSet<MaintenanceAuditLog> MaintenanceAuditLogs => Set<MaintenanceAuditLog>();

    protected override void OnModelCreating(ModelBuilder b)
    {
        b.Entity<Equipment>().HasIndex(x => x.Code).IsUnique();
        b.Entity<ModelVersion>().HasIndex(x => x.Version).IsUnique();
        b.Entity<EquipmentReading>().HasIndex(x => new { x.EquipmentId, x.RecordedAt });
        b.Entity<AiPrediction>().HasIndex(x => new { x.EquipmentId, x.PredictedAt });
        b.Entity<AiRecommendation>().HasIndex(x => x.Status);
        b.Entity<AiRecommendation>().HasIndex(x => x.EquipmentId);
        b.Entity<MaintenanceAuditLog>().HasIndex(x => x.Timestamp);
        b.Entity<MaintenanceAuditLog>().HasIndex(x => x.EquipmentId);

        b.Entity<EquipmentReading>().HasOne(x => x.Equipment).WithMany().HasForeignKey(x => x.EquipmentId);
        b.Entity<AiPrediction>().HasOne(x => x.Equipment).WithMany().HasForeignKey(x => x.EquipmentId);
        b.Entity<AiPrediction>().HasOne(x => x.Reading).WithMany().HasForeignKey(x => x.ReadingId);
        b.Entity<AiPrediction>().HasOne(x => x.ModelVersion).WithMany().HasForeignKey(x => x.ModelVersionId);
        b.Entity<AiRecommendation>().HasOne(x => x.Prediction).WithMany().HasForeignKey(x => x.PredictionId);
        b.Entity<MaintenanceAction>().HasOne(x => x.Recommendation).WithMany().HasForeignKey(x => x.RecommendationId);
    }
}
