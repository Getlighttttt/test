"""One call that does everything participant 3 needs:

    from ai_module import analyze
    result = analyze({"Type": "L", "Air temperature [K]": 298.9, ...}, machine_id="M-07")

returns a JSON-serialisable dict: prediction + SHAP explanation + recommendation
+ human-oversight block. See README_participant2.md for the full contract."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

import pandas as pd

from ai_module import config
from ai_module.decision_engine import decide, risk_level
from ai_module.fairness import alert_threshold
from ai_module.failure_modes import diagnose, physical_checks
from ai_module.model import FailureModel
from ai_module.oversight import review

_model: FailureModel | None = None

UNITS = {"Air temperature [K]": "K", "Process temperature [K]": "K", "Rotational speed [rpm]": "rpm",
         "Torque [Nm]": "Nm", "Tool wear [min]": "min", "Type": ""}


def load_default() -> FailureModel:
    global _model
    if _model is None:
        _model = FailureModel(config.MODEL_PATH)
    return _model


def _factor_text(feature: str, value, shap_value: float) -> str:
    direction = "increases" if shap_value > 0 else "decreases"
    shown = value if feature == "Type" else f"{value} {UNITS[feature]}".strip()
    return f"{feature} = {shown} {direction} the failure risk by {abs(shap_value) * 100:.1f} percentage points."


def _explanation(record: dict, shap_row: pd.Series, base: float, p: float, top_n: int = 3) -> dict:
    order = shap_row.abs().sort_values(ascending=False).index
    factors = [{
        "feature": f,
        "value": record[f],
        "shapValue": round(float(shap_row[f]), 4),
        "contributionPercentPoints": round(float(shap_row[f]) * 100, 1),
        "direction": "increases" if shap_row[f] > 0 else "decreases",
        "text": _factor_text(f, record[f], float(shap_row[f])),
    } for f in order]
    top = [x for x in factors if x["direction"] == "increases"][:top_n] or factors[:top_n]
    summary = (f"The model starts from an average output of {base:.0%} and the sensor values move it to {p:.0%}. "
               + " ".join(x["text"] for x in top))
    return {"baseValue": round(base, 4), "topFactors": top, "allFactors": factors, "summary": summary}


def analyze_batch(records: list[dict] | pd.DataFrame, machine_ids: list | None = None) -> list[dict]:
    model = load_default()
    X = model.to_frame(records)
    probs = model.predict_proba(X)
    shap_df = model.shap_values(X)
    now = datetime.now(timezone.utc).isoformat()
    results = []
    for i, (idx, row) in enumerate(X.iterrows()):
        rec = {k: (v.item() if hasattr(v, "item") else v) for k, v in row.to_dict().items()}
        p = float(probs[i])
        expl = _explanation(rec, shap_df.loc[idx], model.base_value, p)
        top_driver = expl["topFactors"][0]["feature"] if expl["topFactors"][0]["direction"] == "increases" else None
        checks = physical_checks(rec)
        diag = diagnose(checks, top_driver)
        rec_action = decide(p, rec["Type"], diag, checks)
        results.append({
            "machineId": machine_ids[i] if machine_ids else None,
            "timestamp": now,
            "modelVersion": config.MODEL_VERSION,
            "input": rec,
            "prediction": {
                "failureProbability": round(p, 4),
                "riskPercent": round(p * 100, 1),
                "riskLevel": risk_level(p),
                "predictedFailure": p >= alert_threshold(rec["Type"]),
                "alertThreshold": alert_threshold(rec["Type"]),
                "modelThreshold": model.threshold,
            },
            "explanation": expl,
            "diagnosis": {**diag, "indicators": checks},
            "recommendation": rec_action,
            "humanOversight": review(p, rec["Type"], rec_action["action"], checks),
        })
    return results


def analyze(record: dict, machine_id: str | None = None) -> dict:
    return analyze_batch([record], [machine_id] if machine_id else None)[0]


if __name__ == "__main__":     # python -m ai_module.service  -> demo on three dataset rows
    df = pd.read_csv(config.PROJECT_DIR / "data" / "ai4i2020.csv")
    sample = df.iloc[[0, 77, 50]]
    out = analyze_batch(sample, [f"UDI-{u}" for u in sample["UDI"]])
    json.dump([{k: v for k, v in r.items() if k != "explanation"} | {"explanation": r["explanation"]["summary"]}
               for r in out], sys.stdout, indent=2, ensure_ascii=False, default=str)
