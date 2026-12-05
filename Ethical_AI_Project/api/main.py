"""Predictive-maintenance AI service (Python / FastAPI).

Thin HTTP wrapper around participant 2's `ai_module.analyze()`. It only computes:
prediction + SHAP explanation + recommendation + human-oversight block.
It stores NOTHING and decides NOTHING: persistence, approval and the audit log
belong to the ASP.NET backend (accountability stays with the main system).

Run locally:  uvicorn api.main:app --port 8002      (docs: http://localhost:8002/docs)
"""
from __future__ import annotations

import json
import logging
import os
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ai_module import config
from ai_module.fairness import settings as fairness_settings

log = logging.getLogger("ai.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

API_KEY = os.getenv("SERVICE_API_KEY", "dev-ml-key")

_state = {"ready": False, "error": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:                                    # load the model + SHAP explainer once
        from ai_module.service import load_default
        load_default()
        _state["ready"] = True
    except Exception as exc:                # service stays up and reports it in /health
        _state["error"] = str(exc)
        log.exception("Model could not be loaded")
    yield


app = FastAPI(title="WMS AI Maintenance Service", version=config.MODEL_VERSION, lifespan=lifespan)


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    if not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")


class PredictIn(BaseModel):
    """Sensor values of one machine. No personal data is accepted or needed."""
    model_config = ConfigDict(populate_by_name=True)

    machineId: str | None = Field(default=None, max_length=64)
    type: str = Field(pattern="^[LMHlmh]$", description="Machine type L / M / H")
    airTemperatureK: float = Field(ge=250, le=350)
    processTemperatureK: float = Field(ge=250, le=380)
    rotationalSpeedRpm: float = Field(ge=0, le=5000)
    torqueNm: float = Field(ge=0, le=150)
    toolWearMin: float = Field(ge=0, le=500)

    def to_record(self) -> dict:
        return {
            "Type": self.type.upper(),
            "Air temperature [K]": self.airTemperatureK,
            "Process temperature [K]": self.processTemperatureK,
            "Rotational speed [rpm]": self.rotationalSpeedRpm,
            "Torque [Nm]": self.torqueNm,
            "Tool wear [min]": self.toolWearMin,
        }


@app.get("/health")
def health():
    return {"status": "ok" if _state["ready"] else "degraded", "modelReady": _state["ready"],
            "modelVersion": config.MODEL_VERSION, "error": _state["error"]}


@app.post("/predict", dependencies=[Depends(require_key)])
def predict(body: PredictIn):
    if not _state["ready"]:
        raise HTTPException(status_code=503, detail="Model is not loaded")
    from ai_module import analyze
    try:
        return analyze(body.to_record(), body.machineId)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/predict/batch", dependencies=[Depends(require_key)])
def predict_batch(items: list[PredictIn]):
    if not _state["ready"]:
        raise HTTPException(status_code=503, detail="Model is not loaded")
    if not 0 < len(items) <= 200:
        raise HTTPException(status_code=422, detail="Send 1 to 200 machines")
    from ai_module import analyze_batch
    try:
        return analyze_batch([i.to_record() for i in items], [i.machineId for i in items])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/model-info", dependencies=[Depends(require_key)])
def model_info():
    """Transparency + fairness information for the 'AI Audit & Ethics' page."""
    fs = fairness_settings()
    fairness = {}
    try:
        fairness = json.loads(config.FAIRNESS_RESULTS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {
        "modelVersion": config.MODEL_VERSION,
        "algorithm": "Random Forest Classifier (scikit-learn pipeline)",
        "explainability": "SHAP TreeExplainer (contribution of every input in percentage points)",
        "features": config.FEATURES,
        "modelThreshold": config.MODEL_THRESHOLD,
        "safetyStopThreshold": config.SAFETY_STOP_THRESHOLD,
        "riskLevels": [{"from": b, "level": n} for b, n in sorted(config.RISK_LEVELS)],
        "alertThresholds": fs["alertThresholds"],
        "lowRecallTypes": fs["lowRecallTypes"],
        "fairness": fairness,
        "dataset": "AI4I 2020 Predictive Maintenance (UCI, CC BY 4.0) - SYNTHETIC data, 10 000 rows, ~3.4 % failures",
        "limitations": [
            "Trained on a synthetic dataset, not on measurements from this warehouse.",
            "Estimates the failure risk of the CURRENT state; it does not predict the time to failure.",
            "Recall is lower for machine Types M and H; lower alert thresholds and a manual check are used.",
            "Costs and downtimes of actions are illustrative assumptions (AI4I contains no cost data).",
            "Recommendations are advisory; a person approves or rejects every action.",
        ],
        "costAssumptions": {
            "downtimeCostEurPerHour": config.DOWNTIME_COST_PER_HOUR,
            "actions": {k: {"costEur": v["cost"], "downtimeHours": v["downtime_h"], "deadlineHours": v["deadline_h"]}
                        for k, v in config.ACTIONS.items()},
        },
    }
