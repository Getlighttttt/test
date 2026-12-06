"""Investigate the published TPS July 2022 structural hypothesis.
Source of hypotheses: https://www.kaggle.com/code/ymatioun/tps22jul-custom-em
This is an exploratory comparison, not a reproduction of the custom EM.
"""

import argparse
from itertools import combinations
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from joblib import Parallel, delayed
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from preprocessing import GROUP_B, GROUP_D, load_data, split_data

ROOT = Path(__file__).resolve().parents[1]
SEEDS = [42, 123, 456]
POWER = 0.47


def transform(frame, group, method):
    b = frame[GROUP_B].to_numpy(dtype=float)
    d = frame[GROUP_D].to_numpy(dtype=float)
    if method == "power":
        b = np.expm1(POWER * np.log1p(b)) / POWER
    elif method == "log":
        b = np.log1p(b)
    return {"B": b, "D": d, "BD": np.column_stack((b, d))}[group]


def fit_one(fit, val, group, method, k, seed, threads, smoke):
    x, y = transform(fit, group, method), transform(val, group, method)
    model = GaussianMixture(
        n_components=k,
        covariance_type="full",
        n_init=1,
        max_iter=500,
        reg_covar=1e-6,
        random_state=seed,
    )
    with threadpool_limits(limits=threads):
        model.fit(x)
        labels = model.predict(y)
        ix = np.random.default_rng(42).choice(len(y), min(3000, len(y)), replace=False)
        n = len(np.unique(labels[ix]))
        sil = silhouette_score(y[ix], labels[ix]) if 1 < n < len(ix) else np.nan
        row = {
            "group": group,
            "transform": method,
            "k": k,
            "seed": seed,
            "converged": model.converged_,
            "iterations": model.n_iter_,
            "bic": model.bic(x),
            "validation_ll": model.score(y),
            "silhouette": sil,
            "confidence": model.predict_proba(y).max(axis=1).mean(),
            "occupied": len(np.unique(labels)),
        }
    print(
        f"{group}/{method} k={k} seed={seed}: converged={model.converged_}, LL={row['validation_ll']:.4f}",
        flush=True,
    )
    return row, model, labels


def inspect_d(model, labels, val, out):
    # Match each component to the nearest structural template: two zero means
    # and five signed unit means. Variance/correlation are independent checks.
    means = model.means_
    rows = []
    for i, (mu, cov) in enumerate(zip(means, model.covariances_)):

        def cost(pair):
            target = np.where(mu >= 0, 1.0, -1.0)
            target[list(pair)] = 0
            return np.sum((mu - target) ** 2)

        pair = min(combinations(range(7), 2), key=cost)
        target = np.where(mu >= 0, 1.0, -1.0)
        target[list(pair)] = 0
        corr = cov / np.sqrt(np.outer(np.diag(cov), np.diag(cov)))
        off = [abs(corr[j, l]) for j in pair for l in range(7) if j != l]
        row = {
            "component": i,
            "noise_pair": "+".join(GROUP_D[j] for j in pair),
            "template_rmse": np.sqrt(cost(pair) / 7),
            "noise_variance_error": np.mean(abs(np.diag(cov)[list(pair)] - 1)),
            "max_noise_abs_corr": max(off),
            "weight": model.weights_[i],
            "validation_count": int(np.sum(labels == i)),
        }
        row.update({f"mean_{f}": mu[j] for j, f in enumerate(GROUP_D)})
        row.update({f"template_{f}": target[j] for j, f in enumerate(GROUP_D)})
        rows.append(row)
    table = pd.DataFrame(rows)
    table.to_csv(out / "D_component_structure.csv", index=False)
    groups = (
        table.groupby("noise_pair")
        .agg(
            components=("component", "size"),
            validation_count=("validation_count", "sum"),
            mean_template_rmse=("template_rmse", "mean"),
            mean_noise_variance_error=("noise_variance_error", "mean"),
            max_noise_abs_corr=("max_noise_abs_corr", "max"),
        )
        .reset_index()
    )
    groups.to_csv(out / "D_inferred_groups.csv", index=False)
    inferred = table.set_index("component").loc[labels, "noise_pair"].to_numpy()
    b = transform(val, "B", "power")
    profiles, associations, cross = [], [], []
    for name in sorted(set(inferred)):
        mask = inferred == name
        for f in val.columns:
            a = val.loc[mask, f]
            profiles.append(
                {
                    "group": name,
                    "feature": f,
                    "count": len(a),
                    "mean": a.mean(),
                    "std": a.std(),
                }
            )
        if mask.sum() > 2:
            c = np.corrcoef(np.column_stack((b[mask], val.loc[mask, GROUP_D])), rowvar=False)[
                :7, 7:
            ]
            for i, f in enumerate(GROUP_B):
                for j, g in enumerate(GROUP_D):
                    cross.append(
                        {
                            "group": name,
                            "integer": f,
                            "continuous": g,
                            "correlation": c[i, j],
                        }
                    )
    for f in val.columns:
        a = val[f].to_numpy()
        mu = a.mean()
        total = ((a - mu) ** 2).sum()
        between = sum(
            np.sum(inferred == g) * (a[inferred == g].mean() - mu) ** 2 for g in set(inferred)
        )
        associations.append({"feature": f, "eta_squared": between / total if total else np.nan})
    pd.DataFrame(profiles).to_csv(out / "inferred_group_profiles.csv", index=False)
    pd.DataFrame(cross).to_csv(out / "within_group_B_D_correlations.csv", index=False)
    pd.DataFrame(associations).to_csv(out / "inferred_group_associations.csv", index=False)
    ordered = table.sort_values(["noise_pair", "component"])
    fig, ax = plt.subplots(figsize=(9, max(5, len(table) * 0.22)))
    im = ax.imshow(
        ordered[["mean_" + f for f in GROUP_D]],
        aspect="auto",
        cmap="coolwarm",
        vmin=-1.5,
        vmax=1.5,
    )
    ax.set_xticks(range(7), GROUP_D)
    ax.set_yticks(range(len(table)), ordered.component)
    ax.set_title("D: learned component means, ordered by inferred noise pair")
    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(out / "D_component_means.png", dpi=150)
    plt.close(fig)
    print("\nInferred D groups (not ground truth):\n", groups.to_string(index=False))
    return inferred


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    if min(args.workers, args.threads) < 1:
        p.error("workers and threads must be positive")
    out = ROOT / "results" / ("advanced_analysis_smoke" if args.smoke else "advanced_analysis")
    out.mkdir(parents=True, exist_ok=True)
    train, test = split_data(load_data())
    fit, val = train_test_split(train, test_size=0.2, random_state=42)
    if args.smoke:
        fit = fit.iloc[:2500]
        val = val.iloc[:1000]
    print(f"Fit={len(fit)} Validation={len(val)} Test excluded={len(test)}", flush=True)
    fig, axes = plt.subplots(7, 3, figsize=(12, 15))
    stats = []
    for j, f in enumerate(GROUP_B):
        for i, method in enumerate(["raw", "log", "power"]):
            a = transform(fit, "B", method)[:, j]
            axes[j, i].hist(a, bins=35)
            axes[j, i].set_title(f"{f} {method}")
            s = pd.Series(a)
            stats.append(
                {
                    "feature": f,
                    "transform": method,
                    "skew": s.skew(),
                    "excess_kurtosis": s.kurt(),
                }
            )
    fig.tight_layout()
    fig.savefig(out / "B_transformations.png", dpi=130)
    plt.close(fig)
    pd.DataFrame(stats).to_csv(out / "B_transformation_statistics.csv", index=False)
    configs = (
        [("B", m, k) for m in ["raw", "log", "power"] for k in [2, 7]]
        + [("D", "raw", k) for k in [7, 35, 42, 49]]
        + [("BD", "power", k) for k in [7, 42]]
    )
    if args.smoke:
        configs = [("B", "power", 7), ("D", "raw", 42)]
    jobs = [(*c, s) for c in configs for s in ([42] if args.smoke else SEEDS)]
    results = Parallel(n_jobs=args.workers)(
        delayed(fit_one)(fit, val, *j, args.threads, args.smoke) for j in jobs
    )
    pd.DataFrame([r[0] for r in results]).to_csv(out / "model_runs.csv", index=False)
    stability = []
    best = {}
    for c in configs:
        rr = [r for r in results if (r[0]["group"], r[0]["transform"], r[0]["k"]) == c]
        valid = [r for r in rr if r[0]["converged"]]
        if valid:
            best[c] = max(valid, key=lambda r: r[0]["validation_ll"])
        for a, b in combinations(rr, 2):
            stability.append(
                {
                    "group": c[0],
                    "transform": c[1],
                    "k": c[2],
                    "seed_a": a[0]["seed"],
                    "seed_b": b[0]["seed"],
                    "ari": adjusted_rand_score(a[2], b[2]),
                }
            )
    pd.DataFrame(stability, columns=["group", "transform", "k", "seed_a", "seed_b", "ari"]).to_csv(
        out / "stability.csv", index=False
    )
    pd.DataFrame([r[0] for r in best.values()]).to_csv(
        out / "best_converged_models.csv", index=False
    )
    key = ("D", "raw", 42)
    if key in best:
        _, model, labels = best[key]
        inferred = inspect_d(model, labels, val, out)
        agreement = []
        for c, r in best.items():
            agreement.append(
                {
                    "group": c[0],
                    "transform": c[1],
                    "k": c[2],
                    "ari": adjusted_rand_score(inferred, r[2]),
                }
            )
        pd.DataFrame(agreement).to_csv(out / "agreement_with_D_groups.csv", index=False)
        pd.DataFrame(
            {"row_index": val.index, "D_component": labels, "inferred_group": inferred}
        ).to_csv(out / "validation_structure.csv", index=False)
    else:
        print("No converged D42 model; structural outputs not produced.")
    print("Saved:", out)


if __name__ == "__main__":
    main()
