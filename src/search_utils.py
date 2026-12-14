"""Shared helpers for budgeted metaheuristic / baseline runs."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .instances import CORRIDOR_STATIONS
from .model import EvaluationResult, Instance, Leg, evaluate_candidate

# Station → index along the main corridor (higher = closer to Bratislava).
CORRIDOR_INDEX: Dict[str, int] = {name: i for i, name in enumerate(CORRIDOR_STATIONS)}


def corridor_progress(origin: str, destination: str, target: str) -> float:
    """Non-negative advance toward ``target`` along the corridor, else 0."""
    i_o = CORRIDOR_INDEX.get(origin)
    i_d = CORRIDOR_INDEX.get(destination)
    i_z = CORRIDOR_INDEX.get(target)
    if i_o is None or i_d is None or i_z is None:
        return 1.0 if destination == target else 0.0
    before = abs(i_z - i_o)
    after = abs(i_z - i_d)
    return float(max(0, before - after))


def guided_choice(
    options: Sequence[Leg],
    instance: Instance,
    rng: random.Random,
    *,
    prev_arrival: Optional[int] = None,
    explore: float = 0.15,
) -> Leg:
    """Pick a next leg with soft preference for progress and low wait.

    With probability ``explore`` chooses uniformly (keeps diversity for SA/ACO
    rebuilds). Hard filters must already be applied by the caller.
    """
    if not options:
        raise ValueError("guided_choice requires a non-empty options list")
    if len(options) == 1 or rng.random() < explore:
        return rng.choice(list(options))

    weights: List[float] = []
    for leg in options:
        wait = 0.0 if prev_arrival is None else float(max(0, leg.departure - prev_arrival))
        travel = float(max(0, leg.arrival - leg.departure))
        prog = corridor_progress(leg.origin, leg.destination, instance.destination)
        at_z = 2.0 if leg.destination == instance.destination else 0.0
        # Higher weight = better: progress and arriving at z; lower wait/travel.
        score = (1.0 + prog + at_z) / (1.0 + 0.05 * wait + 0.01 * travel)
        weights.append(max(score, 1e-9))

    total = sum(weights)
    r = rng.random() * total
    acc = 0.0
    chosen = options[-1]
    for leg, w in zip(options, weights):
        acc += w
        if r <= acc:
            return leg
    return chosen


@dataclass
class EvalCounter:
    """Counts evaluate_candidate calls against a fixed budget."""

    budget: int
    used: int = 0

    @property
    def remaining(self) -> int:
        return max(0, self.budget - self.used)

    def exhausted(self) -> bool:
        return self.used >= self.budget

    def evaluate(self, legs, instance, valid_legs, **kwargs) -> EvaluationResult:
        self.used += 1
        return evaluate_candidate(legs, instance, valid_legs, **kwargs)


@dataclass
class MethodRunResult:
    """Outcome of one seeded run of a search method."""

    method: str
    seed: int
    is_feasible: bool
    best_f: Optional[float]
    best_legs: Optional[Tuple[Leg, ...]]
    best_result: Optional[EvaluationResult]
    n_evals: int
    time_s: float
    n_accepted: int = 0
    n_proposed: int = 0
    notes: str = ""


@dataclass
class MultiRunSummary:
    """Aggregated metrics over many seeds."""

    method: str
    instance_id: str
    n_runs: int
    feasible_runs: int
    best_f: Optional[float]
    mean_f: Optional[float]
    std_f: Optional[float]
    feasibility_rate: float
    mean_time_s: float
    mean_evals: float
    runs: List[MethodRunResult] = field(default_factory=list)

    @staticmethod
    def from_runs(
        method: str,
        instance_id: str,
        runs: Sequence[MethodRunResult],
    ) -> "MultiRunSummary":
        import math

        feas = [r for r in runs if r.is_feasible and r.best_f is not None]
        fs = [r.best_f for r in feas if r.best_f is not None]
        mean_f = sum(fs) / len(fs) if fs else None
        if fs and len(fs) > 1 and mean_f is not None:
            var = sum((x - mean_f) ** 2 for x in fs) / (len(fs) - 1)
            std_f = math.sqrt(var)
        else:
            std_f = 0.0 if fs else None
        return MultiRunSummary(
            method=method,
            instance_id=instance_id,
            n_runs=len(runs),
            feasible_runs=len(feas),
            best_f=min(fs) if fs else None,
            mean_f=mean_f,
            std_f=std_f,
            feasibility_rate=len(feas) / len(runs) if runs else 0.0,
            mean_time_s=sum(r.time_s for r in runs) / len(runs) if runs else 0.0,
            mean_evals=sum(r.n_evals for r in runs) / len(runs) if runs else 0.0,
            runs=list(runs),
        )
