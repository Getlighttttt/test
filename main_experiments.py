#!/usr/bin/env python3
"""Multi-seed experiments (Walk / SA / ACO).

Usage (from repository root):
  python main_experiments.py
  python main_experiments.py --instances KE_BA_morning
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from experiments.config import DEFAULT_CONFIG
from experiments.runner import export_json, format_summary_table, run_all


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--instances",
        nargs="*",
        default=None,
        help="Instance IDs to run (default: all from config)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("experiments") / "results_latest.json",
        help="JSON export path",
    )
    args = parser.parse_args()
    cfg = DEFAULT_CONFIG

    print("=" * 72)
    print("Team 14 — Experiments")
    print(f"design={cfg.version}  eval_budget={cfg.eval_budget}  "
          f"n_runs={cfg.n_runs}  seeds={cfg.seeds()[0]}..{cfg.seeds()[-1]}")
    print(f"methods={list(cfg.methods)}")
    print("=" * 72)

    t0 = time.perf_counter()
    summaries = run_all(cfg, instance_ids=args.instances)
    elapsed = time.perf_counter() - t0

    # Group print by instance
    by_inst: dict[str, list] = {}
    for s in summaries:
        by_inst.setdefault(s.instance_id, []).append(s)

    for instance_id, rows in by_inst.items():
        print()
        print("-" * 72)
        print(f"Instance: {instance_id}")
        print("-" * 72)
        print(format_summary_table(rows))

    export_json(summaries, args.out, cfg)
    print()
    print(f"JSON written → {args.out}")
    print(f"Total wall time: {elapsed:.2f}s")


if __name__ == "__main__":
    main()
