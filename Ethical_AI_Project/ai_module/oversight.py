"""Human oversight: when the AI only PROPOSES and a person has to decide.

The model never acts on its own. Every recommendation that causes downtime or
cost must be approved (or rejected with a reason) by the dispatcher / maintenance
lead. Additional review flags are raised when the model is uncertain, when it is
known to be less reliable for the machine type, or when engineering checks
disagree with a low model risk."""
from __future__ import annotations

from ai_module import config
from ai_module.fairness import alert_threshold, low_recall

# hard physical limits (not the tool-wear warning zone, which is only a reminder)
HARD_LIMIT_MODES = {"HEAT_DISSIPATION", "POWER", "OVERSTRAIN"}


def review(p: float, machine_type: str, action: str, checks: dict) -> dict:
    reasons = []
    requires = action in ("IMMEDIATE_STOP", "PLANNED_MAINTENANCE")
    if requires:
        reasons.append("The action causes downtime and cost: a responsible person must approve or reject it.")
    if action == "INSPECTION":
        reasons.append("Inspection task is proposed; the dispatcher may reject it with a reason.")

    flags = []
    th = alert_threshold(machine_type)
    if abs(p - th) < config.BORDERLINE_MARGIN:
        flags.append("BORDERLINE_RISK")
        reasons.append(f"Risk {p:.0%} is close to the alert threshold {th:.0%}: the prediction is uncertain.")
        requires = True
    recall = low_recall(machine_type)
    if recall is not None and p >= 0.05:
        flags.append("LOWER_MODEL_RELIABILITY_FOR_TYPE")
        reasons.append(f"In validation the model detected only {recall:.0%} of failures of Type {machine_type} "
                       "machines (at the standard threshold 40%); a lower alert threshold is used and "
                       "a manual check is recommended.")
    hard = [m for m in checks["triggeredModes"] if m in HARD_LIMIT_MODES]
    if hard and p < th:
        flags.append("ENGINEERING_CHECK_DISAGREES")
        reasons.append(f"Physical limit exceeded ({', '.join(hard)}) although the model risk is low: "
                       "a person must verify the machine.")
        requires = True

    return {
        "requiresApproval": requires,
        "status": "PENDING_APPROVAL" if requires else "INFORMATIONAL",
        "allowedDecisions": ["APPROVE", "REJECT"] if requires else [],
        "flags": flags,
        "reasons": reasons,
        "note": "AI recommendations are advisory. The final decision and its responsibility stay with a person.",
    }
