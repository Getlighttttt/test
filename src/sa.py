"""Simulated Annealing for static train routing.

Neighborhoods (hard feasibility only — soft τ_min is not used):
  1. first-departure shift — new starter in [t0, t0+H], guided rebuild
  2. subpath reroute — keep prefix ℓ_1..ℓ_i, guided rebuild to z
  3. fresh walk fallback — only after failed neighborhood attempts

Operator mix adapts to recent success rates to cut dead proposals.
"""

from __future__ import annotations

import math
import random
import time
from typing import List, Optional, Sequence, Tuple

from .baseline import (
    constructive_walk,
    eligible_next,
    starters_in_window,
)
from .model import DeparturesIndex, EvaluationResult, Instance, Leg, ValidLegsIndex
from .search_utils import EvalCounter, MethodRunResult, guided_choice


def _clone(legs: Sequence[Leg]) -> List[Leg]:
    return list(legs)


def _guided_continue(
    prefix: Sequence[Leg],
    instance: Instance,
    departures_from: DeparturesIndex,
    rng: random.Random,
) -> Tuple[List[Leg], str]:
    """Like constructive_continue but biased toward corridor progress."""
    if not prefix:
        return [], "empty_prefix"

    route: List[Leg] = list(prefix)
    visited = {route[0].origin}
    for leg in route:
        visited.add(leg.destination)

    if route[-1].destination == instance.destination:
        return route, "feasible"

    while len(route) < instance.k_max:
        options = eligible_next(route[-1], visited, instance, departures_from)
        if not options:
            return route, "dead_end"
        nxt = guided_choice(
            options,
            instance,
            rng,
            prev_arrival=route[-1].arrival,
            explore=0.20,
        )
        route.append(nxt)
        visited.add(nxt.destination)
        if nxt.destination == instance.destination:
            return route, "feasible"

    return route, "k_max"


def _find_feasible_start(
    instance: Instance,
    departures_from: DeparturesIndex,
    valid_legs: ValidLegsIndex,
    rng: random.Random,
    counter: EvalCounter,
    *,
    max_tries: int = 200,
) -> Tuple[Optional[List[Leg]], Optional[EvaluationResult]]:
    """Retry constructive walks until a feasible route or budget/tries end."""
    best_legs: Optional[List[Leg]] = None
    best_res: Optional[EvaluationResult] = None
    for _ in range(max_tries):
        if counter.exhausted():
            break
        legs, raw, _reason = constructive_walk(
            instance, departures_from, valid_legs, rng
        )
        counter.used += 1
        res = raw
        if res.is_feasible:
            return legs, res
        if best_res is None or (
            res.comparison is not None
            and best_res.comparison is not None
            and res.comparison < best_res.comparison
        ):
            best_legs, best_res = legs, res
    return best_legs, best_res


def _neighbor_first_departure_shift(
    current: Sequence[Leg],
    instance: Instance,
    departures_from: DeparturesIndex,
    rng: random.Random,
) -> Optional[List[Leg]]:
    starters = starters_in_window(instance, departures_from)
    if not starters:
        return None
    cur_first = current[0] if current else None
    choices = [s for s in starters if s != cur_first] or list(starters)
    first = guided_choice(choices, instance, rng, prev_arrival=None, explore=0.25)
    route, reason = _guided_continue([first], instance, departures_from, rng)
    if reason != "feasible":
        return None
    return route


def _neighbor_subpath_reroute(
    current: Sequence[Leg],
    instance: Instance,
    departures_from: DeparturesIndex,
    rng: random.Random,
) -> Optional[List[Leg]]:
    if not current:
        return None
    i = rng.randrange(0, len(current))
    prefix = list(current[: i + 1])
    if prefix[-1].destination == instance.destination:
        if i == 0:
            return _neighbor_first_departure_shift(
                current, instance, departures_from, rng
            )
        prefix = list(current[:i])
        if not prefix:
            return _neighbor_first_departure_shift(
                current, instance, departures_from, rng
            )
    route, reason = _guided_continue(prefix, instance, departures_from, rng)
    if reason != "feasible":
        return None
    return route


def _neighbor_fresh_walk(
    instance: Instance,
    departures_from: DeparturesIndex,
    rng: random.Random,
) -> Optional[List[Leg]]:
    starters = starters_in_window(instance, departures_from)
    if not starters:
        return None
    first = guided_choice(starters, instance, rng, prev_arrival=None, explore=0.30)
    route, reason = _guided_continue([first], instance, departures_from, rng)
    return route if reason == "feasible" else None


class _OperatorBandit:
    """Track neighborhood success and sample the stronger operator more often."""

    def __init__(self) -> None:
        # (successes, trials) — Laplace-smoothed
        self.stats = {
            "first_shift": [1, 2],
            "subpath": [1, 2],
        }

    def sample(self, rng: random.Random) -> str:
        rates = {
            name: (s + 1) / (t + 2)
            for name, (s, t) in self.stats.items()
        }
        total = sum(rates.values())
        r = rng.random() * total
        acc = 0.0
        chosen = "subpath"
        for name, rate in rates.items():
            acc += rate
            if r <= acc:
                return name
        return chosen

    def update(self, name: str, success: bool) -> None:
        self.stats[name][1] += 1
        if success:
            self.stats[name][0] += 1


def propose_neighbor(
    current: Sequence[Leg],
    instance: Instance,
    departures_from: DeparturesIndex,
    rng: random.Random,
    bandit: Optional[_OperatorBandit] = None,
    *,
    max_attempts: int = 6,
) -> Optional[List[Leg]]:
    """Try preferred neighborhoods several times before a fresh-walk fallback."""
    bandit = bandit or _OperatorBandit()
    for _ in range(max_attempts):
        op = bandit.sample(rng)
        if op == "first_shift":
            neigh = _neighbor_first_departure_shift(
                current, instance, departures_from, rng
            )
        else:
            neigh = _neighbor_subpath_reroute(
                current, instance, departures_from, rng
            )
        bandit.update(op, neigh is not None)
        if neigh is not None:
            return neigh
    return _neighbor_fresh_walk(instance, departures_from, rng)


def run_sa(
    instance: Instance,
    departures_from: DeparturesIndex,
    valid_legs: ValidLegsIndex,
    *,
    seed: int = 0,
    eval_budget: int = 5000,
    t0_temp: float = 50.0,
    alpha: float = 0.95,
    proposals_per_temp: int = 100,
    t_min: float = 1e-3,
) -> MethodRunResult:
    """One SA run under a fixed evaluate_candidate budget.

    Defaults match experiments.config.DEFAULT_CONFIG.
    """
    rng = random.Random(seed)
    counter = EvalCounter(budget=eval_budget)
    t_wall = time.perf_counter()
    bandit = _OperatorBandit()

    start_legs, start_res = _find_feasible_start(
        instance, departures_from, valid_legs, rng, counter
    )

    if start_legs is None or start_res is None or not start_res.is_feasible:
        return MethodRunResult(
            method="sa",
            seed=seed,
            is_feasible=False,
            best_f=None,
            best_legs=None,
            best_result=None,
            n_evals=counter.used,
            time_s=time.perf_counter() - t_wall,
            notes="no_feasible_start",
        )

    current_legs = _clone(start_legs)
    current_res = start_res
    best_legs = _clone(start_legs)
    best_res = start_res

    temperature = t0_temp
    n_accepted = 0
    n_proposed = 0

    while not counter.exhausted():
        for _ in range(proposals_per_temp):
            if counter.exhausted():
                break
            neighbor = propose_neighbor(
                current_legs, instance, departures_from, rng, bandit
            )
            n_proposed += 1
            if neighbor is None:
                continue

            neigh_res = counter.evaluate(neighbor, instance, valid_legs)
            if not neigh_res.is_feasible or neigh_res.f is None or current_res.f is None:
                continue

            delta = neigh_res.f - current_res.f
            if temperature > t_min:
                accept = delta <= 0 or rng.random() < math.exp(
                    -delta / max(temperature, 1e-12)
                )
            else:
                accept = delta <= 0
            if accept:
                n_accepted += 1
                current_legs = neighbor
                current_res = neigh_res
                if (
                    best_res.comparison is not None
                    and neigh_res.comparison is not None
                    and neigh_res.comparison < best_res.comparison
                ):
                    best_legs = _clone(neighbor)
                    best_res = neigh_res

        if temperature > t_min:
            temperature = max(t_min, temperature * alpha)

    return MethodRunResult(
        method="sa",
        seed=seed,
        is_feasible=best_res.is_feasible,
        best_f=best_res.f,
        best_legs=tuple(best_legs),
        best_result=best_res,
        n_evals=counter.used,
        time_s=time.perf_counter() - t_wall,
        n_accepted=n_accepted,
        n_proposed=n_proposed,
    )
