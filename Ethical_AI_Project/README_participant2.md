# Participant 2 – Explainability, Decision Engine, Fairness, Human Oversight

Builds on participant 1's model (`models/final_random_forest_model.joblib`: Random Forest pipeline, threshold 0.4).

| File | What it is |
|---|---|
| `02_explainability_decision_engine.ipynb` | SHAP (global + local), decision engine, fairness analysis, human oversight, summary for the documentation |
| `ai_module/` | Python package used by the backend (participant 3) |
| `models/fairness_results.json` | per-Type alert thresholds and low-recall Types, produced by notebook 02 |
| `tests/test_ai_module.py` | 9 automated tests |
| `requirements-ai.txt` | dependencies (scikit-learn **1.7.2** = version that saved the model) |

## Run

```bash
pip install -r requirements-ai.txt
python -m ai_module.service        # demo on three rows of the dataset
python -m pytest -q tests          # 9 tests
jupyter notebook 02_explainability_decision_engine.ipynb
```
All commands are run from the `Ethical_AI_Project` folder.

## Usage (participant 3)

```python
from ai_module import analyze, analyze_batch

result = analyze({
    "Type": "L",
    "Air temperature [K]": 298.9,
    "Process temperature [K]": 310.2,
    "Rotational speed [rpm]": 2737,
    "Torque [Nm]": 8.8,
    "Tool wear [min]": 142,
}, machine_id="UDI-1392")
```

The model is loaded once and kept in memory. Invalid input (unknown Type, missing feature) raises `ValueError` → return HTTP 422.

A FastAPI endpoint can be as small as:

```python
from fastapi import FastAPI, HTTPException
from ai_module import analyze

app = FastAPI()

@app.post("/api/maintenance/analyze")
def analyze_machine(payload: dict, machine_id: str | None = None):
    try:
        return analyze(payload, machine_id)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
```

## JSON contract (output of `analyze`)

| Field | Meaning | Who uses it |
|---|---|---|
| `machineId`, `timestamp`, `modelVersion`, `input` | traceability – store with every result | 3 (DB, audit log) |
| `prediction.failureProbability`, `riskPercent` | failure probability 0–1 / 0–100 | 4 (dashboard) |
| `prediction.riskLevel` | `LOW` < 20 % ≤ `MEDIUM` < 40 % ≤ `HIGH` < 70 % ≤ `CRITICAL` | 4 (colour) |
| `prediction.predictedFailure`, `alertThreshold` | failure predicted with the Type's alert threshold (L 0.40, M 0.30, H 0.15) | 3, 4 |
| `explanation.summary` | one-paragraph explanation in plain language | 4 |
| `explanation.topFactors[]` | `feature`, `value`, `shapValue`, `contributionPercentPoints`, `direction`, `text` | 4 (SHAP chart) |
| `explanation.allFactors[]` | the same for all 6 inputs | 4 |
| `diagnosis` | likely failure cause (`mode`, `name`, `measure`, `basis`) + physical `indicators` | 4 |
| `recommendation.action` | `MONITOR` / `INSPECTION` / `PLANNED_MAINTENANCE` / `IMMEDIATE_STOP` | 3, 4 |
| `recommendation.title`, `description` | what to do, concretely | 4 |
| `recommendation.priority` | 1 (most urgent) … 5 | 3, 4 |
| `recommendation.deadlineHours` | do it within N hours (`null` for MONITOR) | 4 |
| `recommendation.estimatedActionCostEur`, `estimatedDowntimeHours` | cost and downtime of the action | 4 |
| `recommendation.expectedCostEur`, `expectedCostWithoutActionEur`, `expectedSavingEur` | expected-cost comparison | 4 |
| `recommendation.alternatives[]` | all four actions with their expected cost | 4 |
| `recommendation.rationale[]` | why this action (sentences) | 4, documentation |
| `humanOversight.requiresApproval` | `true` → show Approve / Reject | 3, 4 |
| `humanOversight.status` | `PENDING_APPROVAL` or `INFORMATIONAL` | 3 |
| `humanOversight.flags[]` | `BORDERLINE_RISK`, `LOWER_MODEL_RELIABILITY_FOR_TYPE`, `ENGINEERING_CHECK_DISAGREES` | 4 |
| `humanOversight.reasons[]` | text for the user | 4 |

Approve / Reject itself (who decided, when, rejection reason) is stored by participant 3 in the audit log.

## Decision logic (short)

1. Risk ≥ 70 % → `IMMEDIATE_STOP` (safety rule).
2. Otherwise the action with the lowest **expected cost** = action cost + downtime × hourly cost + p × (1 − effectiveness) × failure cost; if a failure is predicted, `MONITOR` is not allowed.
3. Concrete measure from the diagnosed failure cause (AI4I physical conditions + strongest SHAP factor).
4. Deadline shortened by the remaining tool life; priority +1 for Type H.

Factors: **risk, cost, time, priority**. All numbers are in `ai_module/config.py`.

## Assumptions to agree with the team
- Costs and downtimes in `config.py` are illustrative (AI4I has no costs).
- `Type` (L/M/H = product quality variant) is used as equipment priority via downtime cost (150 / 250 / 400 EUR/h).
- Per-Type alert thresholds come from the fairness analysis (5-fold CV); re-run notebook 02 after retraining the model.
