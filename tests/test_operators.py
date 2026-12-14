#!/usr/bin/env python3
"""Tests for Phase-2 operator helpers (guided SA rebuild / ACO geography)."""

from __future__ import annotations

import random
import unittest

from experiments.config import DEFAULT_CONFIG
from src.aco import _visibility
from src.instances import load_corridor, load_synthetic, merge_indexes
from src.model import Leg
from src.sa import propose_neighbor, run_sa
from src.search_utils import corridor_progress, guided_choice


class TestCorridorProgress(unittest.TestCase):
    def test_advances_toward_bratislava(self) -> None:
        self.assertGreater(
            corridor_progress("Košice", "Žilina", "Bratislava"),
            corridor_progress("Košice", "Prešov", "Bratislava"),
        )
        self.assertEqual(corridor_progress("Žilina", "Košice", "Bratislava"), 0.0)

    def test_visibility_prefers_progress_and_destination(self) -> None:
        inst = DEFAULT_CONFIG.primary_instance()
        wait_leg = Leg("X", "Žilina", "Trenčín", 700, 740)
        progress_leg = Leg("Y", "Žilina", "Bratislava", 610, 660)
        # Same wait from arrival 605
        eta_wait = _visibility(wait_leg, 605, inst, gamma=30.0)
        eta_dest = _visibility(progress_leg, 605, inst, gamma=30.0)
        self.assertGreater(eta_dest, eta_wait)


class TestGuidedChoice(unittest.TestCase):
    def test_tends_to_pick_destination_leg(self) -> None:
        inst = DEFAULT_CONFIG.primary_instance()
        options = [
            Leg("A", "Žilina", "Trenčín", 610, 640),
            Leg("B", "Žilina", "Bratislava", 610, 660),
        ]
        rng = random.Random(0)
        picks = [
            guided_choice(options, inst, rng, prev_arrival=600, explore=0.0).destination
            for _ in range(40)
        ]
        self.assertGreater(picks.count("Bratislava"), picks.count("Trenčín"))


class TestSANeighborhood(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        v_c, d_c, l_c, _ = load_corridor(day="D")
        v_s, d_s, l_s, _ = load_synthetic(day="D")
        cls.valid, cls.deps, _ = merge_indexes([(v_c, d_c, l_c), (v_s, d_s, l_s)])
        cls.cfg = DEFAULT_CONFIG
        cls.inst = cls.cfg.primary_instance()

    def test_propose_neighbor_often_succeeds(self) -> None:
        res = run_sa(
            self.inst,
            self.deps,
            self.valid,
            seed=1,
            eval_budget=400,
            t0_temp=self.cfg.sa_t0,
            alpha=self.cfg.sa_alpha,
            proposals_per_temp=50,
            t_min=self.cfg.sa_t_min,
        )
        self.assertTrue(res.is_feasible)
        self.assertIsNotNone(res.best_legs)
        rng = random.Random(1)
        hits = 0
        trials = 40
        for _ in range(trials):
            neigh = propose_neighbor(
                list(res.best_legs), self.inst, self.deps, rng  # type: ignore[arg-type]
            )
            if neigh is not None:
                hits += 1
        self.assertGreaterEqual(hits / trials, 0.7)

    def test_midnight_sa_feasible(self) -> None:
        inst = self.cfg.secondary_instance()
        res = run_sa(
            inst,
            self.deps,
            self.valid,
            seed=0,
            eval_budget=1000,
            t0_temp=self.cfg.sa_t0,
            alpha=self.cfg.sa_alpha,
            proposals_per_temp=50,
            t_min=self.cfg.sa_t_min,
        )
        self.assertTrue(res.is_feasible)
        self.assertEqual(res.best_f, 135.0)
        # Most proposals should yield an evaluable neighbor (not None skipped)
        self.assertGreater(res.n_accepted / max(1, res.n_proposed), 0.05)


if __name__ == "__main__":
    unittest.main()
