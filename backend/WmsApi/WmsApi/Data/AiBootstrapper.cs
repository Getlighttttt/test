using System.Text.RegularExpressions;
using Microsoft.EntityFrameworkCore;
using WmsApi.Models;

namespace WmsApi.Data;

public static class AiBootstrapper
{
    // Creates the AI tables if they do not exist yet (idempotent), then seeds demo equipment.
    public static async Task EnsureAsync(AiDbContext db, ILogger logger)
    {
        // The script is generated from the model itself, so the columns always match the entities.
        var script = db.Database.GenerateCreateScript();
        script = Regex.Replace(script, @"CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ");
        script = Regex.Replace(script, @"CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ");
        script = Regex.Replace(script, @"CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ");
        await db.Database.ExecuteSqlRawAsync(script);

        
        await db.Database.ExecuteSqlRawAsync(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                    AND table_name = 'AiRecommendations'
                    AND column_name = 'DeadlineHours'
                    AND data_type = 'integer'
                ) THEN
                    ALTER TABLE "AiRecommendations"
                    ALTER COLUMN "DeadlineHours"
                    TYPE double precision
                    USING "DeadlineHours"::double precision;

                    UPDATE "AiRecommendations" AS r
                    SET "DeadlineHours" =
                        (
                            p."ResultJson"::jsonb
                            -> 'recommendation'
                            ->> 'deadlineHours'
                        )::double precision
                    FROM "AiPredictions" AS p
                    WHERE r."PredictionId" = p."Id"
                    AND jsonb_typeof(
                        p."ResultJson"::jsonb
                        -> 'recommendation'
                        -> 'deadlineHours'
                    ) = 'number';
                END IF;
            END $$;
            """
        );

        logger.LogInformation(
            "AI maintenance deadline schema verified."
        );



        if (await db.Equipment.AnyAsync()) return;

        // (code, name, category, type, air K, process K, rpm, torque Nm, tool wear min)
        // Demo readings in the value ranges of the AI4I dataset; a few machines are deliberately stressed.
        var seed = new (string, string, string, string, double, double, double, double, double)[]
        {
            ("CONV-001", "Conveyor 001 - inbound",  "Conveyor", "L", 298.4, 308.9, 1560, 41.2,  35),
            ("CONV-002", "Conveyor 002 - outbound", "Conveyor", "M", 299.1, 309.6, 1490, 43.0, 120),
            ("CONV-003", "Conveyor 003 - sorting",  "Conveyor", "H", 300.2, 310.8, 1425, 46.5, 210),
            ("MOT-001",  "Motor 001 - lift drive",  "Motor",    "L", 299.0, 309.8, 1700, 38.0,  90),
            ("MOT-002",  "Motor 002 - main drive",  "Motor",    "M", 301.5, 311.9, 1380, 62.0, 198),
            ("MOT-003",  "Motor 003 - shuttle",     "Motor",    "H", 297.8, 308.4, 1550, 40.5,  60),
            ("PUMP-001", "Pump 001 - cooling",      "Pump",     "L", 300.8, 309.1, 1350, 55.0, 225),
            ("PUMP-002", "Pump 002 - hydraulics",   "Pump",     "M", 298.2, 308.6, 1600, 39.0,  15),
            ("FAN-001",  "Fan 001 - hall A",        "Fan",      "L", 302.0, 311.4, 1900, 28.5,  80),
            ("FAN-002",  "Fan 002 - hall B",        "Fan",      "H", 299.5, 310.0, 1250, 66.8, 235),
            ("FAN-003",  "Fan 003 - loading dock",  "Fan",      "M", 300.0, 310.5, 1510, 42.0, 150),
        };

        foreach (var s in seed)
        {
            var eq = new Equipment { Code = s.Item1, Name = s.Item2, Category = s.Item3, MachineType = s.Item4 };
            db.Equipment.Add(eq);
            db.EquipmentReadings.Add(new EquipmentReading
            {
                Equipment = eq, AirTemperatureK = s.Item5, ProcessTemperatureK = s.Item6,
                RotationalSpeedRpm = s.Item7, TorqueNm = s.Item8, ToolWearMin = s.Item9, Source = "SEED"
            });
        }
        db.MaintenanceAuditLogs.Add(new MaintenanceAuditLog
        {
            ActorType = "SYSTEM", Actor = "system", Action = "AI_MODULE_INITIALISED",
            Details = $"{seed.Length} demo machines created (synthetic readings)."
        });
        await db.SaveChangesAsync();
        logger.LogInformation("AI module: created tables and seeded {Count} demo machines.", seed.Length);
    }
}
