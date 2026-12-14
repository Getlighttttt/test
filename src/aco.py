"""Ant Colony Optimization for static train routing.

Each ant builds a route with the same hard filters as Constructive Walk
(transfer buffer, train change, acyclicity, departure window on first leg),
but chooses among eligible legs with probability

    p_j ∝ τ_(u,v)^α · η_j^β

Visibility η uses wait, in-vehicle time, corridor progress toward z, and a
destination bonus. Soft τ_min is not used — ineligible legs are filtered out.
Pheromone is stored on station pairs (u, v); elitist deposit uses 1/f(x).
"""

from __future__ import annotations

import random
import time
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .baseline import eligible_next, starters_in_window
from .model import DeparturesIndex, EvaluationResult, Instance, Leg, ValidLegsIndex
from .search_utils import EvalCounter, MethodRunResult, corridor_progress

# Pheromone key: (origin_station, destination_station)
Pheromone = Dict[Tuple[str, str], float]


def _edge_key(leg: Leg) -> Tuple[str, str]:
    return (leg.origin, leg.destination)


def _visibility(
    leg: Leg,
    prev_arrival: Optional[int],
    instance: Instance,
    gamma: float,
) -> float:
    """η ∝ (1 + progress + dest_bonus) / (1 + wait + ε·travel + γ·1[v≠z])."""
    wait = 0.0 if prev_arrival is None else float(max(0, leg.departure - prev_arrival))
    travel = float(max(0, leg.arrival - leg.departure))
    prog = corridor_progress(leg.origin, leg.destination, instance.destination)
    dest_bonus = 3.0 if leg.destination == instance.destination else 0.0
    off_target = 0.0 if leg.destination == instance.destination else gamma
    return (1.0 + prog + dest_bonus) / (1.0 + wait + 0.02 * travel + off_target)


def _weight(
    leg: Leg,
    prev_arrival: Optional[int],
    instance: Instance,
    tau: Pheromone,
    *,
    alpha: float,
    beta: float,
    gamma: float,
    tau0: float,
) -> float:
    pher = tau.get(_edge_key(leg), tau0)
    eta = _visibility(leg, prev_arrival, instance, gamma)
    return (pher ** alpha) * (eta ** beta)


def _roulette(options: Sequence[Leg], weights: Sequence[float], rng: random.Random) -> Leg:
    total = sum(weights)
    if total <= 0.0:
        return rng.choice(list(options))
    r = rng.random() * total
    acc = 0.0
    chosen = options[-1]
    for leg, w in zip(options, weights):
        acc += w
        if r <= acc:
            return leg
    return chosen


def _build_ant(
    instance: Instance,
    departures_from: DeparturesIndex,
    rng: random.Random,
    tau: Pheromone,
    *,
    alpha: float,
    beta: float,
    gamma: float,
    tau0: float,
) -> Tuple[List[Leg], str]:
    """Construct one ant path. Does not evaluate (caller budgets)."""
    starters = starters_in_window(instance, departures_from)
    if not starters:
        return [], "no_start"

    weights = [
        _weight(lg, None, instance, tau, alpha=alpha, beta=beta, gamma=gamma, tau0=tau0)
        for lg in starters
    ]
    first = _roulette(starters, weights, rng)
    route: List[Leg] = [first]
    visited: Set[str] = {first.origin, first.destination}

    if first.destination == instance.destination:
        return route, "feasible"

    while len(route) < instance.k_max:
        options = eligible_next(route[-1], visited, instance, departures_from)
        if not options:
            return route, "dead_end"
        prev_a = route[-1].arrival
        wts = [
            _weight(
                lg, prev_a, instance, tau,
                alpha=alpha, beta=beta, gamma=gamma, tau0=tau0,
            )
            for lg in options
        ]
        nxt = _roulette(options, wts, rng)
        route.append(nxt)
        visited.add(nxt.destination)
        if nxt.destination == instance.destination:
            return route, "feasible"

    return route, "k_max"


def _evaporate(tau: Pheromone, rho: float, tau0: float) -> None:
    for key in list(tau.keys()):
        tau[key] = max(tau0 * 0.01, (1.0 - rho) * tau[key])


def _deposit(tau: Pheromone, legs: Sequence[Leg], quality: float, tau0: float) -> None:
    """Elitist deposit Δτ ∝ 1/f on edges of a feasible route."""
    if quality <= 0:
        return
    delta = 1.0 / quality
    for leg in legs:
        key = _edge_key(leg)
        tau[key] = tau.get(key, tau0) + delta


def run_aco(
    instance: Instance,
    departures_from: DeparturesIndex,
    valid_legs: ValidLegsIndex,
    *,
    seed: int = 0,
    eval_budget: int = 5000,
    n_ants: int = 20,
    alpha: float = 1.0,
    beta: float = 2.0,
    rho: float = 0.1,
    gamma: float = 30.0,
    tau0: float = 1.0,
) -> MethodRunResult:
    """One ACO run under a fixed evaluate_candidate budget.

    Defaults match experiments.config.DEFAULT_CONFIG.
    """
    rng = random.Random(seed)
    counter = EvalCounter(budget=eval_budget)
    t_wall = time.perf_counter()
    tau: Pheromone = {}

    best_legs: Optional[List[Leg]] = None
    best_res: Optional[EvaluationResult] = None
    n_proposed = 0
    n_feasible_ants = 0

    while not counter.exhausted():
        iter_best_legs: Optional[List[Leg]] = None
        iter_best_res: Optional[EvaluationResult] = None

        for _ in range(n_ants):
            if counter.exhausted():
                break
            legs, _reason = _build_ant(
                instance,
                departures_from,
                rng,
                tau,
                alpha=alpha,
                beta=beta,
                gamma=gamma,
                tau0=tau0,
            )
            n_proposed += 1
            res = counter.evaluate(legs, instance, valid_legs)
            if not res.is_feasible or res.f is None:
                continue
            n_feasible_ants += 1
            if iter_best_res is None or (
                res.comparison is not None
                and iter_best_res.comparison is not None
                and res.comparison < iter_best_res.comparison
            ):
                iter_best_legs = list(legs)
                iter_best_res = res
            if best_res is None or (
                res.comparison is not None
                and best_res.comparison is not None
                and res.comparison < best_res.comparison
            ):
                best_legs = list(legs)
                best_res = res

        _evaporate(tau, rho, tau0)
        if iter_best_legs is not None and iter_best_res is not None and iter_best_res.f is not None:
            _deposit(tau, iter_best_legs, iter_best_res.f, tau0)
        if best_legs is not None and best_res is not None and best_res.f is not None:
            _deposit(tau, best_legs, best_res.f, tau0)

        if n_proposed == 0:
            break

    if best_res is None or not best_res.is_feasible:
        return MethodRunResult(
            method="aco",
            seed=seed,
            is_feasible=False,
            best_f=None,
            best_legs=None,
            best_result=None,
            n_evals=counter.used,
            time_s=time.perf_counter() - t_wall,
            n_accepted=n_feasible_ants,
            n_proposed=n_proposed,
            notes="no_feasible_ant",
        )

    return MethodRunResult(
        method="aco",
        seed=seed,
        is_feasible=True,
        best_f=best_res.f,
        best_legs=tuple(best_legs) if best_legs else None,
        best_result=best_res,
        n_evals=counter.used,
        time_s=time.perf_counter() - t_wall,
        n_accepted=n_feasible_ants,
        n_proposed=n_proposed,
    )
