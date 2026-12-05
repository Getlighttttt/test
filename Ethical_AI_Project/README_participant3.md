# Participant 3 - Backend & Database (AI Predictive Maintenance)

Integrates participant 2's `ai_module` (Random Forest + SHAP + Decision Engine) into the WMS:
**React (participant 4) -> ASP.NET Core (`/api/ai/*`) -> FastAPI (`ai-maintenance`) -> `ai_module.analyze()`**

The Python service only *computes*. Storing, approving and auditing happens in ASP.NET + PostgreSQL,
so accountability stays in the main system and the AI can never act on its own.

## Run

```bash
docker compose up --build        # new container: ai-maintenance (http://localhost:8002/docs)
```
Log in as `Dispecer`, then `POST /api/ai/predict-all` (button "Run analysis" in the UI) to create the first
predictions. If the AI container is down the WMS keeps working; AI endpoints answer `503 {"message": ...}`.

Local Python test of the service: `cd Ethical_AI_Project && pip install -r requirements-service.txt pytest httpx && python -m pytest -q tests`

## Files

| Part | Files |
|---|---|
| FastAPI wrapper | `api/main.py`, `Dockerfile`, `requirements-service.txt`, `tests/test_service_api.py` |
| Entities / DB | `backend/.../Models/AiModels.cs`, `Data/AiDbContext.cs`, `Data/AiBootstrapper.cs` |
| Logic | `Services/AiMaintenanceService.cs` (HTTP client, persistence, audit, retention job) |
| API | `Controllers/AiMaintenanceController.cs` |
| Wiring | `Program.cs`, `docker-compose.yml` (`AI_SERVICE_URL`, `Ai__ApiKey`, `Ai__RetentionDays`) |

## Database (operational DB1, created automatically and idempotently)

`AiBootstrapper` generates `CREATE TABLE IF NOT EXISTS` from the model, so existing databases get the new tables
without deleting volumes (`EnsureCreated` cannot add tables to an existing database).

| Table | Purpose |
|---|---|
| `Equipment` | machine, category (Conveyor/Motor/Pump/Fan), `MachineType` L/M/H (model input) |
| `EquipmentReadings` | sensor values (air/process temperature, speed, torque, tool wear) |
| `ModelVersions` | registered model versions (e.g. `rf-ai4i-v1`) |
| `AiPredictions` | probability, risk level, threshold, SHAP summary, full AI JSON, model version |
| `AiRecommendations` | action, priority, deadline, cost, downtime, saving, status, who decided and why |
| `MaintenanceActions` | completed maintenance (who, when, notes) |
| `MaintenanceAuditLogs` | append-only journal of AI and human events |

Recommendation status: `PENDING_APPROVAL -> APPROVED -> COMPLETED`, or `REJECTED` (reason mandatory),
`INFORMATIONAL` (no approval needed, e.g. keep monitoring), `SUPERSEDED` (replaced by a newer prediction).
Audit actions: `PREDICTION_CREATED`, `RECOMMENDATION_CREATED`, `RECOMMENDATION_APPROVED`, `RECOMMENDATION_REJECTED`,
`MAINTENANCE_COMPLETED`, `RECOMMENDATION_SUPERSEDED`, `MODEL_VERSION_REGISTERED`, `RETENTION_PSEUDONYMISATION`.

## API (cookie session like the rest of the WMS; JSON in camelCase)

| Method | Endpoint | Role | Purpose |
|---|---|---|---|
| GET | `/api/ai/dashboard` | any | counts, risk distribution, risk overview, recent recommendations |
| GET | `/api/ai/equipment` | any | machines + latest reading + latest prediction |
| GET | `/api/ai/equipment/{id}` | any | detail: `aiResult` (SHAP factors, diagnosis, oversight), recommendation, history |
| POST | `/api/ai/predict` | Dispecer | body `{equipmentId, reading?{airTemperatureK, processTemperatureK, rotationalSpeedRpm, torqueNm, toolWearMin}}`; without `reading` the latest one is used |
| POST | `/api/ai/predict-all` | Dispecer | analyse every active machine |
| GET | `/api/ai/recommendations?status=` | any | list, sorted by priority |
| POST | `/api/ai/recommendations/{id}/approve` | Dispecer | body `{comment?}` |
| POST | `/api/ai/recommendations/{id}/reject` | Dispecer | body `{reason}` (required, >= 3 chars) |
| POST | `/api/ai/recommendations/{id}/complete` | Dispecer | body `{notes?}`, only after approval |
| GET | `/api/ai/audit?equipmentId=&take=` | Dispecer | audit journal (newest first) |
| GET | `/api/ai/ethics` | Dispecer | model info, thresholds, fairness, limitations, oversight stats, data policy |
| GET | `/api/ai/health` | any | is the AI service reachable |

Errors: `400` invalid input, `404` unknown id, `409` wrong status (already decided), `503` AI service unavailable.
`aiResult` is exactly the JSON documented in `README_participant2.md` (`prediction`, `explanation.allFactors`,
`diagnosis`, `recommendation`, `humanOversight`) - participant 4 can render the SHAP chart directly from it.

Python service (not for the browser): `POST /predict`, `POST /predict/batch`, `GET /model-info`, `GET /health`;
all except `/health` need the header `X-API-Key`.

## Privacy / GDPR in the backend

- The model receives machine type + 5 sensor values only; no personal data leaves the WMS.
- Personal data stored: the **username** of the person who approved/rejected/completed (audit trail).
- Storage limitation: after `Ai:RetentionDays` (365) a background job replaces usernames by one-way
  pseudonyms (`user-1a2b3c4d`); the same person keeps the same pseudonym so decision history stays consistent.
- Access: reading for any logged-in user; running the AI, deciding and the audit journal only for `Dispecer`.
- Audit rows are never edited by the application (only the pseudonymisation above).

## Known limitations (state them honestly in the documentation)

- Demo machines and readings are **synthetic** (value ranges of AI4I 2020); there are no real sensors.
- The risk is for the *current state*, not a time-to-failure forecast.
- Only role `Dispecer` can decide; there is no separate technician role (adding one needs a change in `DbSeeder`).
- HTTPS is not configured in docker-compose (terminate TLS in a reverse proxy in production).
- The C# code was written without a compiler available; build it once (`docker compose up --build`) and fix any typo.
