"""Prescriptive decision engine: from a predicted failure probability to ONE
recommended preventive action with cost, time and priority.

Four factors are combined (the assignment requires at least two):
  * RISK     - failure probability from the model -> risk level, safety rule
  * COST     - expected cost of each action vs. the expected cost of a failure
  * TIME     - deadline of the action, limited by the remaining tool life
  * PRIORITY - equipment priority from machine Type (cost of downtime) -> priority 1..5

Decision logic (transparent, can be explained step by step):
  1. p >= 0.70                -> IMMEDIATE_STOP (safety rule, cost is not considered)
  2. otherwise choose the action with the LOWEST EXPECTED COST
        expected cost(a) = action cost + downtime(a) * hourly cost
                           + p * (1 - effectiveness(a)) * cost of an unplanned failure
     with one constraint: p >= alert threshold of the Type (failure predicted) -> never only MONITOR
     (0.40 from participant 1; lower for Types where the model misses more failures - fairness)
  3. the concrete content of the action comes from the diagnosed failure mode
  4. deadline = action deadline, shortened if the tool would reach its wear limit earlier
  5. priority = action base priority, raised by one for high-priority equipment (Type H)"""
from __future__ import annotations

from ai_module import config
from ai_module.fairness import alert_threshold


def risk_level(p: float) -> str:
    for bound, name in config.RISK_LEVELS:
        if p >= bound:
            return name
    return "LOW"


def failure_cost(machine_type: str) -> float:
    rate = config.DOWNTIME_COST_PER_HOUR[machine_type]
    return config.FAILURE_REPAIR_COST + config.FAILURE_DOWNTIME_HOURS * rate


def expected_cost(action: str, p: float, machine_type: str) -> float:
    a = config.ACTIONS[action]
    rate = config.DOWNTIME_COST_PER_HOUR[machine_type]
    return a["cost"] + a["downtime_h"] * rate + p * (1 - a["effectiveness"]) * failure_cost(machine_type)


def decide(p: float, machine_type: str, diagnosis: dict, checks: dict) -> dict:
    level = risk_level(p)
    rate = config.DOWNTIME_COST_PER_HOUR[machine_type]
    costs = {a: round(expected_cost(a, p, machine_type), 2) for a in config.ACTIONS}
    rationale = []

    if p >= config.SAFETY_STOP_THRESHOLD:
        action = "IMMEDIATE_STOP"
        rationale.append(f"Risk {p:.0%} is at or above the safety limit {config.SAFETY_STOP_THRESHOLD:.0%}: "
                         "the machine is stopped regardless of cost.")
    else:
        candidates = ["MONITOR", "INSPECTION", "PLANNED_MAINTENANCE"]
        th = alert_threshold(machine_type)
        if p >= th:
            candidates.remove("MONITOR")
            extra = "" if th == config.MODEL_THRESHOLD else \
                f" (Type {machine_type} uses a lower threshold to compensate the model's lower recall)"
            rationale.append(f"Risk {p:.0%} is at or above the alert threshold {th:.0%}{extra}: "
                             "a failure is predicted, so monitoring alone is not allowed.")
        action = min(candidates, key=lambda a: costs[a])
        rationale.append(f"'{config.ACTIONS[action]['title']}' has the lowest expected cost "
                         f"({costs[action]:.0f} EUR) among the allowed actions.")

    a = config.ACTIONS[action]

    # TIME: deadline, shortened by the remaining tool life
    deadline = a["deadline_h"]
    remaining_h = checks["remainingToolLifeMin"] / 60
    if deadline is not None and diagnosis.get("mode") in ("TOOL_WEAR", "OVERSTRAIN") and remaining_h < deadline:
        deadline = round(max(0.0, remaining_h), 1)
        rationale.append(f"Deadline shortened to {deadline} h: the tool has only "
                         f"{checks['remainingToolLifeMin']} min of operation left before its wear limit.")

    # PRIORITY: 1 = most urgent (same scale as WMS replenishment requests)
    priority = a["base_priority"]
    if machine_type == "H" and action != "MONITOR":
        priority = max(1, priority - 1)
        rationale.append("Priority raised by one level: Type H equipment has the highest downtime cost "
                         f"({rate:.0f} EUR/h).")

    # cost comparison with doing nothing
    without = costs["MONITOR"]
    saving = round(without - costs[action], 2)
    if action != "MONITOR":
        rationale.append(f"Expected cost without action: {without:.0f} EUR; with this action: "
                         f"{costs[action]:.0f} EUR (expected saving {saving:.0f} EUR).")

    description = diagnosis["measure"] if action != "MONITOR" else \
        "No intervention needed. Keep collecting sensor data; the model re-evaluates every new measurement."
    if action == "IMMEDIATE_STOP":
        description = "Stop the machine now. " + diagnosis["measure"]

    return {
        "action": action,
        "title": a["title"],
        "description": description,
        "riskLevel": level,
        "priority": priority,
        "equipmentPriority": config.EQUIPMENT_PRIORITY[machine_type],
        "deadlineHours": deadline,
        "estimatedActionCostEur": a["cost"],
        "estimatedDowntimeHours": a["downtime_h"],
        "expectedCostEur": costs[action],
        "expectedCostWithoutActionEur": without,
        "expectedSavingEur": saving if action != "MONITOR" else 0.0,
        "alternatives": [{"action": k, "title": config.ACTIONS[k]["title"], "expectedCostEur": v}
                         for k, v in sorted(costs.items(), key=lambda kv: kv[1])],
        "rationale": rationale,
    }
