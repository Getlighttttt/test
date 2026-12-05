# In-Plant WMS

Warehouse management demo for receiving and storing pallets, supplying production lines (L1/L2), tracking consumption, predicting material shortages and supporting predictive and prescriptive equipment maintenance. The maintenance extension demonstrates ethical AI through explainability, fairness, human oversight and privacy-aware data handling.

## Run

Requires Docker with Docker Compose. From the repository root:

```bash
docker compose up -d --build
docker compose ps
```

- WMS frontend and API: http://localhost:8080
- ASP.NET API documentation: http://localhost:8080/swagger
- Material shortage service: http://localhost:8001/health and http://localhost:8001/docs
- Maintenance AI service: http://localhost:8002/health and http://localhost:8002/docs

Use the existing seeded demo accounts for Dispecer and Skladnik. The frontend is served by ASP.NET Core; a separate Vite server is not required for Docker deployment.

```bash
docker compose logs -f app
docker compose up -d --build --no-deps app  # rebuild after frontend/backend changes
docker compose down                       # stop, preserve data
```

Do not use `docker compose down -v` unless you intend to delete database volumes.

## Architecture

| Service | Purpose |
| --- | --- |
| `app` | ASP.NET Core 8 API and React/Vite frontend (8080) |
| `db1` | PostgreSQL 16, `wms_operational` (host 5433) |
| `db2` | PostgreSQL 16, `wms_analytics` (host 5434) |
| `ml-service` | Python FastAPI material shortage prediction (host 8001) |
| `ai-maintenance` | Python FastAPI maintenance prediction, SHAP and decision engine (host 8002) |

React calls the ASP.NET API using cookie authentication. ASP.NET communicates with the Python services inside Docker using API keys. DB1 stores operational state, alerts, maintenance predictions, recommendations and audit records. DB2 stores movement and consumption history and shortage prediction history. DB2 movement logs refer to pallets by code rather than a cross-database foreign key.

## Warehouse operations

1. Receiving: Skladnik receives pallets against supplier orders; Dispecer approves deviations.
2. Storage and quarantine: accepted pallets are stored in free locations; problematic pallets can be quarantined and moved to rework or claim areas.
3. Replenishment: Dispecer requests materials for L1 or L2; Skladnik supplies an entire matching pallet, tracked as `ON_LINE` with a line name.
4. Consumption: Skladnik selects an on-line pallet, date, arrival time and duration. Confirmation marks the pallet `CONSUMED` and records movement and consumption history.
5. Monitoring: Dispecer monitors stock, line inventory, requests, deviations and quarantine.

The backend seeds sample users, products, locations, five supplier orders and 2,000 synthetic consumption records (1,000 per production line). L1 uses MAT-001 and MAT-002; L2 uses MAT-002 and MAT-003. Consumption logs include product, line, quantity, start/end timestamps, recorded date, source and optional pallet code. Initialization avoids duplicating seed data.

## Material shortage AI

The original ML service estimates material shortage risk for production line/material pairs. The simulator runs every 30 seconds in the development configuration; automatic physical refill is disabled. Critical alerts can automatically create or update replenishment requests. The dispatcher can run a forecast, review risks, acknowledge or reject alerts, inspect requests and review the separate shortage audit journal. Acknowledgement does not create another supply request. Rejecting an alert may reject an associated NEW request. Future predictions can generate new alerts.

Frontend: `/dashboard/material-shortage`. API: `/api/ml/*`. Audit: `AiAuditLogs`.

## Predictive and prescriptive maintenance

The maintenance extension uses the UCI AI4I 2020 synthetic dataset (10,000 observations, 339 failures). The selected Random Forest model `rf-ai4i-v1` estimates current-condition failure risk using product type, two temperatures, speed, torque and tool wear. SHAP explains the model output. A decision engine evaluates monitoring, inspection, planned maintenance and immediate-stop recommendations using risk, cost, downtime and priority. Costs and downtime are illustrative; the AI does not execute physical actions.

| Dispatcher page | Purpose |
| --- | --- |
| `/dashboard` | Inventory and both AI summaries |
| `/dashboard/maintenance` | Equipment risk overview and batch analysis |
| `/dashboard/maintenance/equipment` | Sensor input, individual prediction, SHAP, diagnosis and history |
| `/dashboard/maintenance/recommendations` | Review, approve, reject and complete recommendations |
| `/dashboard/maintenance/ethics` | Model transparency, fairness metrics, data policy and audit |
| `/dashboard/privacy` | Privacy information and voluntary feedback |

Maintenance API: `/api/ai/*`. DB1 tables: `Equipment`, `EquipmentReadings`, `ModelVersions`, `AiPredictions`, `AiRecommendations`, `MaintenanceActions`, `MaintenanceAuditLogs`. The demo includes 11 synthetic equipment units. Decisions requiring intervention need explicit dispatcher approval; rejection requires a reason. New predictions can supersede pending recommendations.

## Ethical AI and security

- Transparency: model versions, limitations, SHAP and recommendation rationale.
- Fairness: alert thresholds L=0.40, M=0.30 and H=0.15 reduced the experimental recall gap from 46.06 to 7.63 percentage points, with increased false alarms. These are technical product groups, not demographic categories.
- Accountability: human decisions and audit records; distinct maintenance and shortage workflows.
- Privacy: technical maintenance model inputs, role-based access, restricted decision identities/comments, and scheduled pseudonymisation of maintenance usernames after 365 days.
- Privacy page for both roles (`/dashboard/privacy`, `/tsd/privacy`): optional usability rating with explicit consent and withdrawal/deletion. The optional record is stored separately from operational data.

Manual authorization verification: 11 dispatcher GET checks, 11 worker GET checks, 7 forbidden worker action checks and 11 guest GET checks matched expected HTTP responses (40/40). Worker decision identity/reason filtering was also verified. Retention configuration was checked; no expired maintenance records were present, so actual pseudonymisation of expired records was not demonstrated.

## Limitations

Academic prototype, not a production-ready industrial or GDPR-certified system. Maintenance inputs are synthetic; failure scores are not calibrated real-world probabilities or time-to-failure forecasts. Threshold tuning lacks independent validation. The maintenance retention job does not cover shortage audit identities or free-text comments. Production deployment requires validated models, HTTPS, protected secrets, restricted database ports, appropriate lawful bases, privacy notices and rights procedures. Concurrent decision handling needs further testing.

## Team documentation

- [Participant 2: Explainability, decision engine and fairness](Ethical_AI_Project/README_participant2.md)
- [Participant 3: Backend and database](Ethical_AI_Project/README_participant3.md)
- [Participant 4: Frontend, ethical AI and testing](Ethical_AI_Project/README_participant4.md)
- [Ethical Design Specification (PDF)](Ethical_AI_Project/Ethical_Design_Specification.pdf)
- Dataset preparation and model comparison notebooks and model artifacts are in `Ethical_AI_Project/`.
