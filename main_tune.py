#!/usr/bin/env python3
"""Phase 3 — tune SA/ACO parameters on KE_BA_morning.

Usage (from repository root):
  python main_tune.py
  python main_tune.py --out experiments/results_tune.json
"""

from __future__ import annotations

import argparse
from pathlib import Path

from experiments.config import DEFAULT_CONFIG
from experiments.tune import tune, write_results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("experiments") / "results_tune.json",
        help="JSON output path",
    )
    args = parser.parse_args()
    cfg = DEFAULT_CONFIG

    print("=" * 72)
    print("Team 14 — Parameter tuning (primary instance only)")
    print(f"design={cfg.version}  eval_budget={cfg.eval_budget}")
    print("=" * 72)

    payload = tune(cfg=cfg)
    write_results(payload, args.out)

    best_sa = payload["sa"]["best"]
    best_aco = payload["aco"]["best"]
    print()
    print("-" * 72)
    print(f"Wrote {args.out}  ({payload['elapsed_s']:.1f}s)")
    if best_sa and best_sa.get("score"):
        p, s = best_sa["params"], best_sa["score"]
        print(
            f"Best SA : T0={p['t0']}, alpha={p['alpha']}, L={p['proposals_per_temp']}  "
            f"mean_f={s['mean_f']:.3f} std={s['std_f']:.3f} best={s['best_f']:.1f}"
        )
    if best_aco and best_aco.get("score"):
        p, s = best_aco["params"], best_aco["score"]
        print(
            f"Best ACO: m={p['n_ants']}, a={p['alpha']}, b={p['beta']}, "
            f"rho={p['rho']}, g={p['gamma']}  "
            f"mean_f={s['mean_f']:.3f} std={s['std_f']:.3f} best={s['best_f']:.1f}"
        )
    base_sa = payload["sa"]["baseline"]
    base_aco = payload["aco"]["baseline"]
    if base_sa:
        print(f"Baseline SA mean_f={base_sa['mean_f']:.3f}")
    if base_aco:
        print(f"Baseline ACO mean_f={base_aco['mean_f']:.3f}")


if __name__ == "__main__":
    main()
