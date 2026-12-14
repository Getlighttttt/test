#!/usr/bin/env python3
"""Smoke tests for Ant Colony Optimization."""

from __future__ import annotations

import unittest

from experiments.config import DEFAULT_CONFIG
from src.aco import run_aco
from src.instances import load_corridor, load_synthetic, merge_indexes


class TestACO(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        v_c, d_c, l_c, _ = load_corridor(day="D")
        v_s, d_s, l_s, _ = load_synthetic(day="D")
        cls.valid, cls.deps, _ = merge_indexes([(v_c, d_c, l_c), (v_s, d_s, l_s)])
        cls.cfg = DEFAULT_CONFIG
        cls.inst = cls.cfg.primary_instance()

    def test_aco_finds_known_optimum(self) -> None:
        res = run_aco(
            self.inst,
            self.deps,
            self.valid,
            seed=42,
            eval_budget=self.cfg.eval_budget,
            n_ants=self.cfg.aco_n_ants,
            alpha=self.cfg.aco_alpha,
            beta=self.cfg.aco_beta,
            rho=self.cfg.aco_rho,
            gamma=self.cfg.aco_gamma,
            tau0=self.cfg.aco_tau0,
        )
        self.assertTrue(res.is_feasible)
        self.assertIsNotNone(res.best_f)
        self.assertLessEqual(res.best_f, 185.0)
        self.assertLessEqual(res.n_evals, self.cfg.eval_budget)
        self.assertGreater(res.n_evals, 0)
        # Feasibility among ants should be far above Blind Random (~0%)
        self.assertGreater(res.n_accepted / max(1, res.n_proposed), 0.05)

    def test_aco_respects_budget(self) -> None:
        res = run_aco(
            self.inst,
            self.deps,
            self.valid,
            seed=0,
            eval_budget=200,
            n_ants=10,
            alpha=self.cfg.aco_alpha,
            beta=self.cfg.aco_beta,
            rho=self.cfg.aco_rho,
            gamma=self.cfg.aco_gamma,
            tau0=self.cfg.aco_tau0,
        )
        self.assertLessEqual(res.n_evals, 200)


if __name__ == "__main__":
    unittest.main()
