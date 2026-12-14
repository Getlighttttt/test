"""Parameter search for SA and ACO under a fixed evaluate_candidate budget.

Tunes on the primary instance only. Secondary instance is held out.
"""

from __future__ import annotations

import itertools
import json
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from experiments.config import DEFAULT_CONFIG, ExperimentConfig
from experiments.runner import load_indexes
from src.aco import run_aco
from src.model import DeparturesIndex, Instance, ValidLegsIndex
from src.sa import run_sa
from src.search_utils import MethodRunResult


@dataclass(frozen=True)
class SAParams:
    t0: float
    alpha: float
    proposals_per_temp: int
    t_min: float = 1e-3

    def label(self) -> str:
        return f"T0={self.t0:g},a={self.alpha:g},L={self.proposals_per_temp}"


@dataclass(frozen=True)
class ACOParams:
    n_ants: int
    alpha: float
    beta: float
    rho: float
    gamma: float
    tau0: float = 1.0

    def label(self) -> str:
        return (
            f"m={self.n_ants},a={self.alpha:g},b={self.beta:g},"
            f"r={self.rho:g},g={self.gamma:g}"
        )


@dataclass
class TuneScore:
    mean_f: float
    std_f: float
    best_f: float
    feasibility_rate: float
    mean_time_s: float
    n_runs: int

    def key(self) -> Tuple[float, float, float, float]:
        # Lower mean_f, then lower std, then lower best, then higher feas
        return (self.mean_f, self.std_f, self.best_f, -self.feasibility_rate)


def _aggregate(runs: Sequence[MethodRunResult]) -> Optional[TuneScore]:
    feas = [r for r in runs if r.is_feasible and r.best_f is not None]
    if not feas:
        return None
    fs = [float(r.best_f) for r in feas if r.best_f is not None]
    mean_f = sum(fs) / len(fs)
    if len(fs) > 1:
        var = sum((x - mean_f) ** 2 for x in fs) / (len(fs) - 1)
        std_f = math.sqrt(var)
    else:
        std_f = 0.0
    return TuneScore(
        mean_f=mean_f,
        std_f=std_f,
        best_f=min(fs),
        feasibility_rate=len(feas) / len(runs),
        mean_time_s=sum(r.time_s for r in runs) / len(runs),
        n_runs=len(runs),
    )


def sa_grid() -> List[SAParams]:
    defaults = SAParams(
        t0=DEFAULT_CONFIG.sa_t0,
        alpha=DEFAULT_CONFIG.sa_alpha,
        proposals_per_temp=DEFAULT_CONFIG.sa_proposals_per_temp,
        t_min=DEFAULT_CONFIG.sa_t_min,
    )
    grid = [
        SAParams(t0=t0, alpha=a, proposals_per_temp=L, t_min=defaults.t_min)
        for t0, a, L in itertools.product(
            (20.0, 50.0, 100.0),
            (0.90, 0.95, 0.99),
            (50, 100, 200),
        )
    ]
    # Ensure defaults are first / present
    out = [defaults]
    for p in grid:
        if p != defaults:
            out.append(p)
    return out


def aco_grid() -> List[ACOParams]:
    defaults = ACOParams(
        n_ants=DEFAULT_CONFIG.aco_n_ants,
        alpha=DEFAULT_CONFIG.aco_alpha,
        beta=DEFAULT_CONFIG.aco_beta,
        rho=DEFAULT_CONFIG.aco_rho,
        gamma=DEFAULT_CONFIG.aco_gamma,
        tau0=DEFAULT_CONFIG.aco_tau0,
    )
    grid = [
        ACOParams(n_ants=m, alpha=a, beta=b, rho=r, gamma=g, tau0=defaults.tau0)
        for m, a, b, r, g in itertools.product(
            (10, 20, 40),
            (0.5, 1.0),
            (1.0, 2.0, 3.0),
            (0.05, 0.1, 0.2),
            (30.0,),
        )
    ]
    out = [defaults]
    for p in grid:
        if p != defaults:
            out.append(p)
    return out


def eval_sa(
    params: SAParams,
    instance: Instance,
    deps: DeparturesIndex,
    valid: ValidLegsIndex,
    seeds: Sequence[int],
    eval_budget: int,
) -> Optional[TuneScore]:
    runs = [
        run_sa(
            instance,
            deps,
            valid,
            seed=seed,
            eval_budget=eval_budget,
            t0_temp=params.t0,
            alpha=params.alpha,
            proposals_per_temp=params.proposals_per_temp,
            t_min=params.t_min,
        )
        for seed in seeds
    ]
    return _aggregate(runs)


def eval_aco(
    params: ACOParams,
    instance: Instance,
    deps: DeparturesIndex,
    valid: ValidLegsIndex,
    seeds: Sequence[int],
    eval_budget: int,
) -> Optional[TuneScore]:
    runs = [
        run_aco(
            instance,
            deps,
            valid,
            seed=seed,
            eval_budget=eval_budget,
            n_ants=params.n_ants,
            alpha=params.alpha,
            beta=params.beta,
            rho=params.rho,
            gamma=params.gamma,
            tau0=params.tau0,
        )
        for seed in seeds
    ]
    return _aggregate(runs)


def _rank(
    rows: Iterable[Tuple[Any, Optional[TuneScore]]],
) -> List[Tuple[Any, TuneScore]]:
    scored = [(p, s) for p, s in rows if s is not None]
    scored.sort(key=lambda x: x[1].key())
    return scored


def tune(
    *,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
    tune_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    confirm_seeds: Sequence[int] = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    sa_candidates: Optional[Sequence[SAParams]] = None,
    aco_candidates: Optional[Sequence[ACOParams]] = None,
    top_k: int = 3,
) -> Dict[str, Any]:
    """Grid-search SA/ACO on the primary instance; confirm top configs."""
    valid, deps = load_indexes()
    instance = cfg.primary_instance()
    budget = cfg.eval_budget
    sa_candidates = list(sa_candidates) if sa_candidates is not None else sa_grid()
    aco_candidates = list(aco_candidates) if aco_candidates is not None else aco_grid()

    t0 = time.perf_counter()
    sa_screen: List[Tuple[SAParams, Optional[TuneScore]]] = []
    for i, params in enumerate(sa_candidates, 1):
        score = eval_sa(params, instance, deps, valid, tune_seeds, budget)
        sa_screen.append((params, score))
        mean = f"{score.mean_f:.2f}" if score else "—"
        print(f"[SA {i}/{len(sa_candidates)}] {params.label()}  mean_f={mean}")

    aco_screen: List[Tuple[ACOParams, Optional[TuneScore]]] = []
    for i, params in enumerate(aco_candidates, 1):
        score = eval_aco(params, instance, deps, valid, tune_seeds, budget)
        aco_screen.append((params, score))
        mean = f"{score.mean_f:.2f}" if score else "—"
        print(f"[ACO {i}/{len(aco_candidates)}] {params.label()}  mean_f={mean}")

    sa_ranked = _rank(sa_screen)
    aco_ranked = _rank(aco_screen)

    sa_confirm: List[Dict[str, Any]] = []
    for params, _ in sa_ranked[:top_k]:
        score = eval_sa(params, instance, deps, valid, confirm_seeds, budget)
        sa_confirm.append(
            {
                "params": asdict(params),
                "screen_seeds": list(tune_seeds),
                "confirm_seeds": list(confirm_seeds),
                "score": asdict(score) if score else None,
            }
        )
        print(f"[SA confirm] {params.label()}  "
              f"mean_f={score.mean_f if score else None}")

    aco_confirm: List[Dict[str, Any]] = []
    for params, _ in aco_ranked[:top_k]:
        score = eval_aco(params, instance, deps, valid, confirm_seeds, budget)
        aco_confirm.append(
            {
                "params": asdict(params),
                "screen_seeds": list(tune_seeds),
                "confirm_seeds": list(confirm_seeds),
                "score": asdict(score) if score else None,
            }
        )
        print(f"[ACO confirm] {params.label()}  "
              f"mean_f={score.mean_f if score else None}")

    def _best_confirm(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        ok = [r for r in rows if r.get("score")]
        if not ok:
            return None
        ok.sort(
            key=lambda r: (
                r["score"]["mean_f"],
                r["score"]["std_f"],
                r["score"]["best_f"],
                -r["score"]["feasibility_rate"],
            )
        )
        return ok[0]

    best_sa = _best_confirm(sa_confirm)
    best_aco = _best_confirm(aco_confirm)

    # Baseline (current defaults) on confirm seeds for before/after
    baseline_sa = eval_sa(
        SAParams(
            t0=DEFAULT_CONFIG.sa_t0,
            alpha=DEFAULT_CONFIG.sa_alpha,
            proposals_per_temp=DEFAULT_CONFIG.sa_proposals_per_temp,
            t_min=DEFAULT_CONFIG.sa_t_min,
        ),
        instance,
        deps,
        valid,
        confirm_seeds,
        budget,
    )
    baseline_aco = eval_aco(
        ACOParams(
            n_ants=DEFAULT_CONFIG.aco_n_ants,
            alpha=DEFAULT_CONFIG.aco_alpha,
            beta=DEFAULT_CONFIG.aco_beta,
            rho=DEFAULT_CONFIG.aco_rho,
            gamma=DEFAULT_CONFIG.aco_gamma,
            tau0=DEFAULT_CONFIG.aco_tau0,
        ),
        instance,
        deps,
        valid,
        confirm_seeds,
        budget,
    )

    return {
        "design_version_before": cfg.version,
        "instance_id": "KE_BA_morning",
        "eval_budget": budget,
        "tune_seeds": list(tune_seeds),
        "confirm_seeds": list(confirm_seeds),
        "elapsed_s": time.perf_counter() - t0,
        "sa": {
            "n_screened": len(sa_candidates),
            "baseline": asdict(baseline_sa) if baseline_sa else None,
            "confirm": sa_confirm,
            "best": best_sa,
        },
        "aco": {
            "n_screened": len(aco_candidates),
            "baseline": asdict(baseline_aco) if baseline_aco else None,
            "confirm": aco_confirm,
            "best": best_aco,
        },
    }


def write_results(payload: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
