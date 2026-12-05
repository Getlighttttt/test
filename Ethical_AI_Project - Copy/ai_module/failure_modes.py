"""Engineering diagnosis of the most likely failure cause.

AI4I 2020 documents the physical conditions behind each failure mode
(tool wear, heat dissipation, power, overstrain). We use them together with
the SHAP drivers to turn "risk is high" into a CONCRETE preventive measure
(replace the tool, check cooling, adjust speed/load ...). The diagnosis never
changes the predicted risk - the model stays the only source of the risk value."""
from __future__ import annotations

import math

from ai_module import config

MODES = {
    "TOOL_WEAR": {
        "name": "Tool wear failure",
        "measure": "Replace the cutting tool (tool wear is close to its end of life).",
    },
    "HEAT_DISSIPATION": {
        "name": "Heat dissipation failure",
        "measure": "Check the cooling system; the air/process temperature difference is too small at low speed.",
    },
    "POWER": {
        "name": "Power failure",
        "measure": "Adjust rotational speed or torque so that the power returns to the nominal range (3.5-9 kW).",
    },
    "OVERSTRAIN": {
        "name": "Overstrain failure",
        "measure": "Reduce the load (torque) or replace the worn tool to lower the strain on the machine.",
    },
}

GENERAL_MEASURE = "Perform a general inspection of the machine and its sensors."

# which SHAP driver points to which failure mode (used when no physical rule fires)
DRIVER_TO_MODE = {
    "Tool wear [min]": "TOOL_WEAR",
    "Torque [Nm]": "OVERSTRAIN",
    "Rotational speed [rpm]": "POWER",
    "Air temperature [K]": "HEAT_DISSIPATION",
    "Process temperature [K]": "HEAT_DISSIPATION",
}


def physical_checks(r: dict) -> dict:
    """Values of the physical indicators and which failure-mode conditions are met."""
    temp_diff = r["Process temperature [K]"] - r["Air temperature [K]"]
    power_w = r["Torque [Nm]"] * r["Rotational speed [rpm]"] * 2 * math.pi / 60
    strain = r["Tool wear [min]"] * r["Torque [Nm]"]
    osf_limit = config.OSF_LIMIT[r["Type"]]
    triggered = []
    if r["Tool wear [min]"] >= config.TOOL_WEAR_WARNING_MIN:
        triggered.append("TOOL_WEAR")
    if temp_diff < config.HDF_TEMP_DIFF_K and r["Rotational speed [rpm]"] < config.HDF_SPEED_RPM:
        triggered.append("HEAT_DISSIPATION")
    if not (config.PWF_POWER_W[0] <= power_w <= config.PWF_POWER_W[1]):
        triggered.append("POWER")
    if strain > osf_limit:
        triggered.append("OVERSTRAIN")
    return {
        "temperatureDifferenceK": round(temp_diff, 2),
        "powerW": round(power_w, 0),
        "strainMinNm": round(strain, 0),
        "strainLimitMinNm": osf_limit,
        "remainingToolLifeMin": max(0, config.TOOL_WEAR_LIMIT_MIN - int(r["Tool wear [min]"])),
        "triggeredModes": triggered,
    }


def diagnose(checks: dict, top_driver: str | None) -> dict:
    """Most likely failure mode: a physical rule that fired, preferring the one that
    matches the strongest SHAP driver; otherwise the mode suggested by the driver."""
    triggered = checks["triggeredModes"]
    driver_mode = DRIVER_TO_MODE.get(top_driver or "")
    if triggered:
        mode = driver_mode if driver_mode in triggered else triggered[0]
        basis = "physical condition met" + (" and confirmed by SHAP" if mode == driver_mode else "")
    elif driver_mode:
        mode, basis = driver_mode, "suggested by the strongest SHAP factor"
    else:
        return {"mode": None, "name": "Not identified", "measure": GENERAL_MEASURE, "basis": "no clear cause"}
    return {"mode": mode, "name": MODES[mode]["name"], "measure": MODES[mode]["measure"], "basis": basis}
