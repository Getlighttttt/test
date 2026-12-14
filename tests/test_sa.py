#!/usr/bin/env python3
"""Smoke tests for Simulated Annealing."""

from __future__ import annotations

import unittest

from experiments.config import DEFAULT_CONFIG
from src.instances import load_corridor, load_synthetic, merge_indexes
from src.sa import run_sa


class TestSA(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        v_c, d_c, l_c, _ = load_corridor(day="D")
        v_s, d_s, l_s, _ = load_synthetic(day="D")
        cls.valid, cls.deps, _ = merge_indexes([(v_c, d_c, l_c), (v_s, d_s, l_s)])
        cls.cfg = DEFAULT_CONFIG
        cls.inst = cls.cfg.primary_instance()

    def test_sa_finds_known_optimum(self) -> None:
        res = run_sa(
            self.inst,
            self.deps,
            self.valid,
            seed=42,
            eval_budget=self.cfg.eval_budget,
            t0_temp=self.cfg.sa_t0,
            alpha=self.cfg.sa_alpha,
            proposals_per_temp=self.cfg.sa_proposals_per_temp,
            t_min=self.cfg.sa_t_min,
        )
        self.assertTrue(res.is_feasible)
        self.assertIsNotNone(res.best_f)
        self.assertLessEqual(res.best_f, 185.0)
        self.assertLessEqual(res.n_evals, self.cfg.eval_budget)
        self.assertGreater(res.n_evals, 0)

    def test_sa_respects_budget(self) -> None:
        res = run_sa(
            self.inst,
            self.deps,
            self.valid,
            seed=0,
            eval_budget=200,
            t0_temp=self.cfg.sa_t0,
            alpha=self.cfg.sa_alpha,
            proposals_per_temp=50,
            t_min=self.cfg.sa_t_min,
        )
        self.assertLessEqual(res.n_evals, 200)


if __name__ == "__main__":
    unittest.main()
