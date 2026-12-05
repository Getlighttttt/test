"""All business parameters in one place.

Costs, downtimes and effectiveness values are ASSUMPTIONS for the demonstration
(AI4I 2020 contains no cost data). They must be agreed with the team / domain
expert and can be changed here without touching the code."""

from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent      # Ethical_AI_Project/
MODEL_PATH = PROJECT_DIR / "models" / "final_random_forest_model.joblib"
MODEL_VERSION = "rf-ai4i-v1"          # stored with every result (accountability)

# Input features exactly as in the dataset / participant 1's pipeline
FEATURES = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

# ---------------------------------------------------------------- risk levels
# 0.4 = classification threshold chosen by participant 1 (best F1 on the test set)
RISK_LEVELS = [            # (lower bound, name)  checked from the top
    (0.70, "CRITICAL"),
    (0.40, "HIGH"),
    (0.20, "MEDIUM"),
    (0.00, "LOW"),
]
SAFETY_STOP_THRESHOLD = 0.70   # factor RISK: at/above this the machine is always stopped
MODEL_THRESHOLD = 0.40         # at/above this a failure is predicted -> never just "monitor"

# ---------------------------------------------------------------- cost model
# factor PRIORITY: machine Type (product quality variant L/M/H). A stop while producing
# high-quality (H) products is more expensive -> higher priority of the equipment.
DOWNTIME_COST_PER_HOUR = {"L": 150.0, "M": 250.0, "H": 400.0}   # EUR / hour
EQUIPMENT_PRIORITY = {"L": "normal", "M": "elevated", "H": "high"}

# Consequences of an UNPLANNED failure (if nothing is done)
FAILURE_REPAIR_COST = 2500.0       # EUR
FAILURE_DOWNTIME_HOURS = 6.0       # hours

# Preventive actions (factors COST and TIME).
# effectiveness = share of the failure risk removed by the action
ACTIONS = {
    "MONITOR": {
        "title": "Continue operation with monitoring",
        "cost": 0.0, "downtime_h": 0.0, "effectiveness": 0.0, "deadline_h": None,
        "base_priority": 5,
    },
    "INSPECTION": {
        "title": "Targeted inspection during the current shift",
        "cost": 80.0, "downtime_h": 0.25, "effectiveness": 0.50, "deadline_h": 4,
        "base_priority": 3,
    },
    "PLANNED_MAINTENANCE": {
        "title": "Planned maintenance (scheduled service or tool replacement)",
        "cost": 350.0, "downtime_h": 1.0, "effectiveness": 0.85, "deadline_h": 24,
        "base_priority": 2,
    },
    "IMMEDIATE_STOP": {
        "title": "Immediate stop and repair",
        "cost": 500.0, "downtime_h": 2.0, "effectiveness": 0.95, "deadline_h": 0,
        "base_priority": 1,
    },
}

# ---------------------------------------------------------------- AI4I domain knowledge
# Physical failure-mode conditions published by the dataset authors
# (Matzka 2020). Used only to DIAGNOSE the likely cause and choose a concrete
# measure, never to override the model.
TOOL_WEAR_LIMIT_MIN = 240            # TWF happens between 200 and 240 min
TOOL_WEAR_WARNING_MIN = 200
HDF_TEMP_DIFF_K = 8.6                # heat dissipation: dT < 8.6 K and speed < 1380 rpm
HDF_SPEED_RPM = 1380
PWF_POWER_W = (3500, 9000)           # power outside this range -> power failure
OSF_LIMIT = {"L": 11000, "M": 12000, "H": 13000}   # tool wear [min] * torque [Nm]

# ---------------------------------------------------------------- human oversight
BORDERLINE_MARGIN = 0.10             # |p - alert threshold| < 0.1 -> uncertain, human review

# ---------------------------------------------------------------- fairness / bias mitigation
# Both values are produced by the fairness analysis in notebook 02 and saved to
# models/fairness_results.json; the defaults below are used only if that file is missing.
# ALERT_THRESHOLDS: per-Type threshold for "failure predicted" (equal-opportunity
# post-processing: lower threshold for types where the model misses more failures).
ALERT_THRESHOLDS = {"L": 0.40, "M": 0.30, "H": 0.15}
# Types whose out-of-fold recall at 0.4 is clearly below the overall recall
LOW_RECALL_TYPES = {"H": 0.19, "M": 0.48}
FAIRNESS_RESULTS_PATH = PROJECT_DIR / "models" / "fairness_results.json"
