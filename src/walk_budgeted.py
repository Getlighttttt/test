"""Constructive walk under the same evaluate_candidate budget as SA/ACO."""

from __future__ import annotations

import random
import time
from typing import List, Optional

from .baseline import constructive_walk
from .model import DeparturesIndex, EvaluationResult, Instance, Leg, ValidLegsIndex
from .search_utils import EvalCounter, MethodRunResult


def run_constructive_budgeted(
    instance: Instance,
    departures_from: DeparturesIndex,
    valid_legs: ValidLegsIndex,
    *,
    seed: int = 0,
    eval_budget: int = 5000,
) -> MethodRunResult:
    """Repeat constructive walks until the eval budget is exhausted.

    Each walk already calls evaluate_candidate once; we count that toward the budget.
    """
    rng = random.Random(seed)
    counter = EvalCounter(budget=eval_budget)
    t_wall = time.perf_counter()

    best_legs: Optional[List[Leg]] = None
    best_res: Optional[EvaluationResult] = None
    n_feasible = 0
    n_proposed = 0

    while not counter.exhausted():
        legs, raw, _reason = constructive_walk(
            instance, departures_from, valid_legs, rng
        )
        # constructive_walk already evaluated; charge one eval
        counter.used += 1
        n_proposed += 1
        res = raw
        if res.is_feasible and res.f is not None:
            n_feasible += 1
            if best_res is None or (
                res.comparison is not None
                and best_res.comparison is not None
                and res.comparison < best_res.comparison
            ):
                best_legs = list(legs)
                best_res = res

    if best_res is None or not best_res.is_feasible:
        return MethodRunResult(
            method="constructive_walk",
            seed=seed,
            is_feasible=False,
            best_f=None,
            best_legs=None,
            best_result=None,
            n_evals=counter.used,
            time_s=time.perf_counter() - t_wall,
            n_accepted=n_feasible,
            n_proposed=n_proposed,
            notes="no_feasible_walk",
        )

    return MethodRunResult(
        method="constructive_walk",
        seed=seed,
        is_feasible=True,
        best_f=best_res.f,
        best_legs=tuple(best_legs) if best_legs else None,
        best_result=best_res,
        n_evals=counter.used,
        time_s=time.perf_counter() - t_wall,
        n_accepted=n_feasible,
        n_proposed=n_proposed,
    )
