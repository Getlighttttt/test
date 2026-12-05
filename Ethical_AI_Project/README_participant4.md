# Participant 4 – Frontend, Ethical AI and Documentation

## Responsibilities

Integrate the predictive and prescriptive maintenance module into the existing React/Vite WMS, visualize model results and explanations, provide human oversight controls, present ethical design measures and verify frontend/backend integration. The model, SHAP/decision engine and original maintenance API were developed by the other participants.

## Frontend files

Paths are relative to `frontend/src/`.

| File | Purpose |
| --- | --- |
| `pages/maintenance/MaintenanceDashboard.jsx` | Equipment statistics, risk distribution, batch analysis |
| `pages/maintenance/EquipmentAnalysis.jsx` | Sensor input, prediction, SHAP, diagnosis, recommendations and history |
| `pages/maintenance/MaintenanceRecommendations.jsx` | Recommendation filtering and human decisions |
| `pages/maintenance/AiEthics.jsx` | Model transparency, fairness, oversight, governance and paginated audit |
| `pages/maintenance/Maintenance.css` | Maintenance styling |
| `components/maintenance/ShapChart.jsx` | Feature contributions |
| `components/maintenance/FairnessChart.jsx` | Before/after recall, precision and false alarm rates |
| `services/maintenanceApi.js` | API integration |
| `services/maintenanceFormatters.js` | Fractional deadline formatting |
| `pages/MaterialShortage.jsx`, `MaterialShortage.css` | Restored original shortage monitoring, alerts, requests and audit |
| `pages/Dashboard.jsx`, `Dashboard.css` | Integrated warehouse and AI summaries |
| `components/Layout.jsx`, `Layout.css`, `App.jsx` | Navigation, responsive layout and protected routes |
| `pages/Privacy.jsx`, `Privacy.css` | Privacy information and optional feedback |

No new frontend framework is required. The browser uses the existing ASP.NET cookie session and API helper, not the Python API keys.

## Ethical design implementation

- Transparency: display sensor values, risk, model version, SHAP contributions, rationale, alternative actions and limitations. SHAP explains model behavior, not causation.
- Fairness: present group-specific thresholds and before/after metrics from participant 2. Recall gap decreased from 46.06 to 7.63 percentage points (83.43% relative reduction). Missed failures decreased 142 to 123; false alarms increased 32 to 65. The technical groups L/M/H are not demographic categories. Results are experimental.
- Accountability: dispatcher approval/rejection/completion, required rejection reason, persisted status transitions and audit visualization. AI recommendations do not directly control equipment.
- Privacy: hide decision usernames and reasons from Skladnik while allowing permitted technical reads. Present the maintenance retention policy and its limitations.
- Consent: voluntary 1–5 usability rating, explicit consent to the current feedback notice, stored user ID, rating, policy version and timestamp. Withdrawal deletes the active feedback record. Declining does not block normal WMS access. No employee tracking or free-text feedback is added.

## Additional integration fixes

| Backend file (under `backend/WmsApi/WmsApi/`) | Change |
| --- | --- |
| `Models/AiModels.cs`, `Services/AiMaintenanceService.cs`, `Data/AiBootstrapper.cs` | Preserve fractional deadline values; migrate existing integer column and restore values from stored prediction JSON |
| `Data/MasterDataBootstrapper.cs` | Initialize missing shortage audit table and optional feedback table without deleting existing data |
| `Controllers/MlController.cs` | Restrict repeated decisions, validate reasons, avoid reuse of rejected requests, protect in-progress requests, improve DB1 audit consistency and forecast status logging |
| `Controllers/AiMaintenanceController.cs` | Restrict decision identities and reasons in recommendation DTOs |
| `Controllers/PrivacyController.cs` | Authenticated GET/PUT/DELETE `/api/privacy/feedback`; explicit consent validation and per-user access |

## Manual verification

| Test | Result |
| --- | --- |
| Dispatcher GET endpoints | 11/11 expected HTTP 200 |
| Warehouse worker GET endpoints | 11/11 expected HTTP 200 or 403 |
| Forbidden worker POST actions | 7/7 HTTP 403 |
| Guest GET endpoints | 11/11 HTTP 401 |
| Worker recommendation privacy filtering | Decision usernames and reasons null, including rejected/completed items |
| Maintenance decisions | Approval, rejection and completion demonstrated; audit records persisted |
| Fractional deadlines | DB column verified as double precision; 15 historical values matched |
| Shortage audit | Missing table repaired; forecast and acknowledgement events displayed |
| Retention | Configuration 365 days; zero expired rows in all three maintenance tables; no matching errors found |
| Optional feedback | Installation/completion reported by participant 4; detailed acceptance test outputs not supplied |

Total authorization checks: 40/40. These are manual endpoint checks, not a comprehensive security audit. Actual retention processing of expired records, simultaneous decisions and full feedback isolation/withdrawal testing still need recorded evidence.

## Run and demonstrate

From repository root:

```bash
docker compose up -d --build
```

Open http://localhost:8080 and log in as Dispecer. Open Maintenance Overview and run analysis; select a machine in Equipment Analysis, review the SHAP chart and action alternatives. Review a pending recommendation and approve or reject it; complete only an approved demo recommendation. Open AI Ethics & Audit to show fairness trade-offs and decision history. Show the Material Shortage page separately and the Privacy & Data Protection page for both roles. Log in as Skladnik to demonstrate role restrictions. Use demo data only.

## Deliverable

The three-page [Ethical Design Specification](Ethical_Design_Specification.pdf) describes the team system, evidence and limitations. Its Word source is included. No claim of full GDPR compliance or industrial model validity is made.
