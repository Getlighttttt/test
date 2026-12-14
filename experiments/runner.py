"""Multi-seed experiment runner.

Runs constructive walk, SA, and ACO under DEFAULT_CONFIG on selected instances.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from experiments.config import DEFAULT_CONFIG, ExperimentConfig
from src.aco import run_aco
from src.instances import load_corridor, load_synthetic, merge_indexes
from src.model import DeparturesIndex, Instance, ValidLegsIndex
from src.sa import run_sa
from src.search_utils import MethodRunResult, MultiRunSummary
from src.walk_budgeted import run_constructive_budgeted


def load_indexes() -> Tuple[ValidLegsIndex, DeparturesIndex]:
    v_c, d_c, l_c, _ = load_corridor(day="D")
    v_s, d_s, l_s, _ = load_synthetic(day="D")
    valid, deps, _ = merge_indexes([(v_c, d_c, l_c), (v_s, d_s, l_s)])
    return valid, deps


def run_one_method(
    method: str,
    instance: Instance,
    departures_from: DeparturesIndex,
    valid_legs: ValidLegsIndex,
    seed: int,
    cfg: ExperimentConfig,
) -> MethodRunResult:
    if method == "constructive_walk":
        return run_constructive_budgeted(
            instance,
            departures_from,
            valid_legs,
            seed=seed,
            eval_budget=cfg.eval_budget,
        )
    if method == "sa":
        return run_sa(
            instance,
            departures_from,
            valid_legs,
            seed=seed,
            eval_budget=cfg.eval_budget,
            t0_temp=cfg.sa_t0,
            alpha=cfg.sa_alpha,
            proposals_per_temp=cfg.sa_proposals_per_temp,
            t_min=cfg.sa_t_min,
        )
    if method == "aco":
        return run_aco(
            instance,
            departures_from,
            valid_legs,
            seed=seed,
            eval_budget=cfg.eval_budget,
            n_ants=cfg.aco_n_ants,
            alpha=cfg.aco_alpha,
            beta=cfg.aco_beta,
            rho=cfg.aco_rho,
            gamma=cfg.aco_gamma,
            tau0=cfg.aco_tau0,
        )
    raise ValueError(f"Unknown method: {method}")


def run_instance(
    instance_id: str,
    instance: Instance,
    departures_from: DeparturesIndex,
    valid_legs: ValidLegsIndex,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
    methods: Sequence[str] | None = None,
) -> List[MultiRunSummary]:
    methods = tuple(methods) if methods is not None else cfg.methods
    summaries: List[MultiRunSummary] = []
    for method in methods:
        runs: List[MethodRunResult] = []
        for seed in cfg.seeds():
            runs.append(
                run_one_method(
                    method, instance, departures_from, valid_legs, seed, cfg
                )
            )
        summaries.append(MultiRunSummary.from_runs(method, instance_id, runs))
    return summaries


def format_summary_table(summaries: Sequence[MultiRunSummary]) -> str:
    header = (
        f"{'method':<20} {'runs':>5} {'feas%':>8} {'best_f':>8} "
        f"{'mean_f':>8} {'std_f':>8} {'time[s]':>8} {'evals':>8}"
    )
    lines = [header, "-" * len(header)]
    for s in summaries:
        best = f"{s.best_f:.1f}" if s.best_f is not None else "—"
        mean = f"{s.mean_f:.1f}" if s.mean_f is not None else "—"
        std = f"{s.std_f:.2f}" if s.std_f is not None else "—"
        lines.append(
            f"{s.method:<20} {s.n_runs:>5} {s.feasibility_rate:>7.1%} "
            f"{best:>8} {mean:>8} {std:>8} {s.mean_time_s:>8.3f} {s.mean_evals:>8.0f}"
        )
    return "\n".join(lines)


def summary_to_dict(s: MultiRunSummary) -> Dict:
    return {
        "method": s.method,
        "instance_id": s.instance_id,
        "n_runs": s.n_runs,
        "feasible_runs": s.feasible_runs,
        "best_f": s.best_f,
        "mean_f": s.mean_f,
        "std_f": s.std_f,
        "feasibility_rate": s.feasibility_rate,
        "mean_time_s": s.mean_time_s,
        "mean_evals": s.mean_evals,
        "per_seed": [
            {
                "seed": r.seed,
                "is_feasible": r.is_feasible,
                "best_f": r.best_f,
                "n_evals": r.n_evals,
                "time_s": r.time_s,
                "n_accepted": r.n_accepted,
                "n_proposed": r.n_proposed,
            }
            for r in s.runs
        ],
    }


def export_json(
    all_summaries: Sequence[MultiRunSummary],
    path: Path,
    cfg: ExperimentConfig = DEFAULT_CONFIG,
) -> None:
    payload = {
        "design_version": cfg.version,
        "eval_budget": cfg.eval_budget,
        "n_runs": cfg.n_runs,
        "seeds": cfg.seeds(),
        "results": [summary_to_dict(s) for s in all_summaries],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def run_all(
    cfg: ExperimentConfig = DEFAULT_CONFIG,
    instance_ids: Sequence[str] | None = None,
) -> List[MultiRunSummary]:
    valid, deps = load_indexes()
    wanted = set(instance_ids) if instance_ids is not None else None
    all_summaries: List[MultiRunSummary] = []
    for instance_id, instance in cfg.instances():
        if wanted is not None and instance_id not in wanted:
            continue
        all_summaries.extend(
            run_instance(instance_id, instance, deps, valid, cfg)
        )
    return all_summaries
