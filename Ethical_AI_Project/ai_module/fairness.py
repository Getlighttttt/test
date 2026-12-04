"""Fairness settings used at prediction time (computed in notebook 02).

The notebook evaluates the model per machine Type with 5-fold cross-validation
(out-of-fold predictions on all 10 000 rows) and stores:
  * alertThresholds  - per-Type thresholds that equalise recall (bias mitigation)
  * lowRecallTypes   - Types that get a human-review flag
If the file does not exist, the defaults from config.py are used."""
from __future__ import annotations

import json
from functools import lru_cache

from ai_module import config


@lru_cache(maxsize=1)
def settings() -> dict:
    data = {}
    try:
        data = json.loads(config.FAIRNESS_RESULTS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {
        "alertThresholds": data.get("alertThresholds", config.ALERT_THRESHOLDS),
        "lowRecallTypes": data.get("lowRecallTypes", config.LOW_RECALL_TYPES),
    }


def alert_threshold(machine_type: str) -> float:
    return float(settings()["alertThresholds"].get(machine_type, config.MODEL_THRESHOLD))


def low_recall(machine_type: str) -> float | None:
    v = settings()["lowRecallTypes"].get(machine_type)
    return None if v is None else float(v)
