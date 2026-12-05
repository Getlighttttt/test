"""AI module of participant 2: explainability (SHAP), prescriptive decision engine
and human-oversight rules on top of the Random Forest model of participant 1.

Main entry point:  from ai_module import analyze
"""


def analyze(record: dict, machine_id: str | None = None) -> dict:
    from ai_module.service import analyze as _analyze
    return _analyze(record, machine_id)


def analyze_batch(records, machine_ids=None) -> list[dict]:
    from ai_module.service import analyze_batch as _analyze_batch
    return _analyze_batch(records, machine_ids)


__all__ = ["analyze", "analyze_batch"]
