"""Compare adapted published hard EM, regularized hard EM and soft EM.
Run from the existing OZ project; final test set is excluded.
"""

import argparse
from itertools import combinations
from pathlib import Path
from time import perf_counter

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from joblib import Parallel, delayed
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from hierarchical_em import HierarchicalEM, transform
from preprocessing import load_data, split_data

ROOT = Path(__file__).resolve().parents[1]
MODES = ["H01", "H02", "H03"]


def run_one(mode, seed, b, d, bv, dv, threads, smoke):
    start = perf_counter()
    try:
        ix = (
            np.arange(len(b))
            if seed is None
            else np.random.default_rng(seed).choice(len(b), int(0.8 * len(b)), replace=False)
        )
        with threadpool_limits(limits=threads):
            m = HierarchicalEM(mode, max_iter=3 if smoke else (20 if mode == "H01" else 100)).fit(
                b[ix], d[ix]
            )
            p = m.predict_proba(bv, dv)
            component = p.argmax(axis=1)
            group = component // 6
            gp = p.reshape(-1, 7, 6).sum(axis=2)
            summed = gp.argmax(axis=1)
            sample = np.random.default_rng(42).choice(len(bv), min(3000, len(bv)), replace=False)
            x = np.column_stack((bv, dv))[sample]
            valid = 1 < len(np.unique(group[sample])) < len(sample)
            row = {
                "mode": mode,
                "sample": "full" if seed is None else str(seed),
                "fit_rows": len(ix),
                "status": "ok",
                "iterations": m.n_iter_,
                "converged": m.converged_ if mode != "H01" else None,
                "validation_log_likelihood": m.score(bv, dv),
                "train_log_likelihood": m.score(b[ix], d[ix]),
                "silhouette": silhouette_score(x, group[sample]) if valid else np.nan,
                "davies_bouldin": davies_bouldin_score(x, group[sample]) if valid else np.nan,
                "mean_group_confidence": gp[np.arange(len(group)), group].mean(),
                "mean_component_confidence": p.max(axis=1).mean(),
                "group_rule_disagreement": (group != summed).mean(),
                "groups_present": len(np.unique(group)),
                "components_present": len(np.unique(component)),
                "min_group_fraction": np.bincount(group, minlength=7).min() / len(group),
                "seconds": perf_counter() - start,
            }
        return row, group, component, gp, m.history_
    except (ValueError, np.linalg.LinAlgError, FloatingPointError) as e:
        return (
            {
                "mode": mode,
                "sample": "full" if seed is None else str(seed),
                "status": "failed",
                "error": str(e),
            },
            None,
            None,
            None,
            [],
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if min(args.workers, args.threads) < 1:
        ap.error("workers and threads must be positive")
    train, test = split_data(load_data())
    fit, val = train_test_split(train, test_size=0.2, random_state=42)
    if args.smoke:
        fit, val = fit.iloc[:4000], val.iloc[:1500]
    b, d = transform(fit)
    bv, dv = transform(val)
    seeds = [None, 42] if args.smoke else [None, 42, 123, 456, 789, 2026]
    out = ROOT / "results" / ("hierarchical_em_smoke" if args.smoke else "hierarchical_em")
    out.mkdir(parents=True, exist_ok=True)
    print(
        f"Fit={len(fit)} Validation={len(val)} Test unused={len(test)} Runs={len(seeds) * 3}",
        flush=True,
    )
    results = Parallel(n_jobs=args.workers, verbose=10)(
        delayed(run_one)(mode, seed, b, d, bv, dv, args.threads, args.smoke)
        for mode in MODES
        for seed in seeds
    )
    rows = pd.DataFrame([r[0] for r in results])
    rows.to_csv(out / "runs.csv", index=False)
    pairs = []
    cross = []
    sizes = []
    profiles = []
    histories = []
    assignments = pd.DataFrame({"row_index": val.index})
    for row, g, c, p, h in results:
        for it, ll, obj in h:
            histories.append(
                {
                    "mode": row["mode"],
                    "sample": row["sample"],
                    "iteration": it,
                    "log_likelihood": ll,
                    "objective": obj,
                }
            )
        if g is None or row["sample"] != "full":
            continue
        name = row["mode"]
        assignments[name + "_group"] = g
        assignments[name + "_component"] = c
        assignments[name + "_summed_group"] = p.argmax(axis=1)
        for k in range(42):
            sizes.append(
                {
                    "mode": name,
                    "level": "component",
                    "cluster": k,
                    "count": int((c == k).sum()),
                }
            )
        for k in range(7):
            mask = g == k
            sizes.append({"mode": name, "level": "group", "cluster": k, "count": int(mask.sum())})
            for feature in val.columns:
                v = val.loc[mask, feature]
                profiles.append(
                    {
                        "mode": name,
                        "group": k,
                        "feature": feature,
                        "mean": v.mean(),
                        "std": v.std(),
                    }
                )
    for mode in MODES:
        sub = [
            r
            for r in results
            if r[0]["mode"] == mode and r[0]["sample"] != "full" and r[1] is not None
        ]
        for a, b in combinations(sub, 2):
            pairs.append(
                {
                    "mode": mode,
                    "sample_a": a[0]["sample"],
                    "sample_b": b[0]["sample"],
                    "group_ari": adjusted_rand_score(a[1], b[1]),
                    "component_ari": adjusted_rand_score(a[2], b[2]),
                }
            )
    full = [r for r in results if r[0]["sample"] == "full" and r[1] is not None]
    for a, b in combinations(full, 2):
        cross.append(
            {
                "model_a": a[0]["mode"],
                "model_b": b[0]["mode"],
                "group_ari": adjusted_rand_score(a[1], b[1]),
                "component_ari": adjusted_rand_score(a[2], b[2]),
            }
        )
    for name, items in [
        ("stability_pairs", pairs),
        ("model_agreement", cross),
        ("cluster_sizes", sizes),
        ("cluster_profiles", profiles),
        ("history", histories),
    ]:
        pd.DataFrame(items).to_csv(out / (name + ".csv"), index=False)
    assignments.to_csv(out / "validation_assignments.csv", index=False)
    if pairs:
        summary = (
            pd.DataFrame(pairs)
            .groupby("mode")[["group_ari", "component_ari"]]
            .agg(["mean", "min", "count"])
        )
        summary.to_csv(out / "stability_summary.csv")
        print(summary)
    if histories:
        fig, ax = plt.subplots(figsize=(8, 5))
        for r in full:
            h = np.array(r[4])
            ax.plot(h[:, 0], h[:, 1], label=r[0]["mode"])
        if full:
            ax.legend()
        ax.set(xlabel="Iteration (before update)", ylabel="Mean training log-likelihood")
        fig.tight_layout()
        fig.savefig(out / "convergence.png", dpi=150)
        plt.close(fig)
    if full:
        fig, ax = plt.subplots(figsize=(9, 5))
        x = np.arange(7)
        for i, r in enumerate(full):
            ax.bar(
                x + (i - (len(full) - 1) / 2) * 0.24,
                np.bincount(r[1], minlength=7),
                width=0.24,
                label=r[0]["mode"],
            )
        ax.set(xlabel="Group", ylabel="Validation observations", xticks=x)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / "group_sizes.png", dpi=150)
        plt.close(fig)
    print(rows.to_string(index=False))
    print("Results:", out)


if __name__ == "__main__":
    main()
