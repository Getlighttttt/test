"""Frozen experiment design.

Do not change mid-experiment. If a parameter must change, bump
``DESIGN_VERSION`` and document why in DESIGN.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple

from src.instances import make_midnight_instance, make_tradeoff_instance
from src.model import Instance


DESIGN_VERSION = "2.5-final"
DESIGN_DATE = "2026-12-05"
MILESTONE_DESIGN_VERSION = "1.0-milestone-sa-aco"


@dataclass(frozen=True)
class ExperimentConfig:
    """Immutable protocol shared by baseline, SA, and ACO runners."""

    version: str = DESIGN_VERSION
    date: str = DESIGN_DATE

    methods: Tuple[str, ...] = (
        "constructive_walk",
        "sa",
        "aco",
    )

    n_runs: int = 20
    seed_start: int = 0

    eval_budget: int = 5000
    time_limit_s: float = 0.0

    sa_t0: float = 50.0
    sa_alpha: float = 0.95
    sa_proposals_per_temp: int = 100
    sa_t_min: float = 1e-3

    aco_n_ants: int = 10
    aco_alpha: float = 0.5
    aco_beta: float = 1.0
    aco_rho: float = 0.05
    aco_gamma: float = 30.0
    aco_tau0: float = 1.0

    walk_rollouts_per_run: int = 200

    metrics: Tuple[str, ...] = (
        "best_f",
        "mean_f",
        "std_f",
        "feasibility_rate",
        "mean_time_s",
        "mean_evals",
    )

    def seeds(self) -> List[int]:
        return list(range(self.seed_start, self.seed_start + self.n_runs))

    def primary_instance(self) -> Instance:
        return make_tradeoff_instance(lam=15.0)

    def secondary_instance(self) -> Instance:
        return make_midnight_instance()

    def instances(self) -> Sequence[Tuple[str, Instance]]:
        return (
            ("KE_BA_morning", self.primary_instance()),
            ("ZA_BA_midnight", self.secondary_instance()),
        )


DEFAULT_CONFIG = ExperimentConfig()
