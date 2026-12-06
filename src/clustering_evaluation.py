"""Evaluate shortlisted clustering models without using the final test set."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import combinations
from multiprocessing import freeze_support
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from preprocessing import GROUP_B, load_data, prepare_data, split_data

ROOT = Path(__file__).resolve().parents[1]
SEEDS = [42, 123, 456, 789, 2026]
CANDIDATES = [
    ("KMeans_V15_k2", "kmeans", "V15", 2, None),
    ("KMeans_V05_k2", "kmeans", "V05", 2, None),
    ("KMeans_V09_k5", "kmeans", "V09", 5, None),
    ("GMM_V15_tied_k2", "gmm", "V15", 2, "tied"),
    ("GMM_V05_tied_k2", "gmm", "V05", 2, "tied"),
    ("GMM_V09_tied_k2", "gmm", "V09", 2, "tied"),
    ("GMM_V15_tied_k6", "gmm", "V15", 6, "tied"),
    ("GMM_V09_tied_k6", "gmm", "V09", 6, "tied"),
]


def fit_candidate(candidate, fit, val, subset_seed, threads):
    name, algorithm, version, k, covariance = candidate
    # Fixed model seed isolates the effect of changing the training sample.
    if subset_seed is not None:
        idx = np.random.default_rng(subset_seed).choice(
            len(fit), size=int(0.8 * len(fit)), replace=False
        )
        fit = fit.iloc[idx]
    with threadpool_limits(limits=threads):
        a, b, _ = prepare_data(fit, val, version)
        if algorithm == "kmeans":
            model = KMeans(n_clusters=k, n_init=10, max_iter=500, random_state=42)
        else:
            model = GaussianMixture(
                n_components=k,
                covariance_type=covariance,
                n_init=3,
                max_iter=500,
                reg_covar=1e-6,
                random_state=42,
            )
        model.fit(a)
        labels = model.predict(b)
        confidence = model.predict_proba(b).max(axis=1) if algorithm == "gmm" else None
    return name, subset_seed, labels, confidence, getattr(model, "converged_", None)


def geometry(x, y):
    if not 2 <= len(np.unique(y)) < len(y):
        return [np.nan] * 3
    return [
        silhouette_score(x, y),
        davies_bouldin_score(x, y),
        calinski_harabasz_score(x, y),
    ]


def save_plot(path):
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if min(args.workers, args.threads) < 1:
        parser.error("workers and threads must be positive")
    out = (
        ROOT
        / "results"
        / ("clustering_evaluation_smoke" if args.smoke else "clustering_evaluation")
    )
    out.mkdir(parents=True, exist_ok=True)
    train, test = split_data(load_data())
    fit, val = train_test_split(train, test_size=0.2, random_state=42)
    candidates, seeds = CANDIDATES, SEEDS
    if args.smoke:
        fit, val = fit.iloc[:1500], val.iloc[:500]
        candidates, seeds = [CANDIDATES[0], CANDIDATES[3]], SEEDS[:2]
    rng = np.random.default_rng(42)
    rng.choice(len(fit), min(20000, len(fit)), replace=False)
    idx = rng.choice(len(val), min(3000, len(val)), replace=False)
    common_train, common, _ = prepare_data(fit, val, "V06")
    scaler = StandardScaler().fit(fit)
    standardized = pd.DataFrame(scaler.transform(val), columns=val.columns, index=val.index)
    pca = PCA(n_components=2).fit(common_train)
    projection = pca.transform(common)
    print(
        f"Fit={len(fit)} | Validation={len(val)} | Final test unused={len(test)}",
        flush=True,
    )
    jobs = [(c, s) for c in candidates for s in [None] + seeds]
    results = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fit_candidate, c, fit, val, s, args.threads) for c, s in jobs]
        for i, future in enumerate(as_completed(futures), 1):
            name, seed, labels, confidence, converged = future.result()
            results[name, seed] = labels, confidence, converged
            print(f"[{i}/{len(jobs)}] {name} sample_seed={seed}", flush=True)
    rows, pairs, profiles, importance, sizes, comparisons, assignments = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    baseline = {}
    for name, algorithm, version, k, covariance in candidates:
        labels, confidence, converged = results[name, None]
        # Largest group gets label 0 for reporting; ARI is label invariant.
        order = sorted(range(k), key=lambda c: (-np.sum(labels == c), c))
        mapping = {old: new for new, old in enumerate(order)}
        labels = np.array([mapping[c] for c in labels])
        baseline[name] = labels
        _, transformed, _ = prepare_data(fit, val, version)
        with threadpool_limits(limits=args.threads):
            sil, db, ch = geometry(transformed[idx], labels[idx])
            cs, cd, cc = geometry(common[idx], labels[idx])
        aris, ref_aris = [], []
        for a, b in combinations(seeds, 2):
            score = adjusted_rand_score(results[name, a][0], results[name, b][0])
            aris.append(score)
            pairs.append(
                {
                    "model": name,
                    "comparison": "subsample_pair",
                    "seed_a": a,
                    "seed_b": b,
                    "ari": score,
                }
            )
        for seed in seeds:
            score = adjusted_rand_score(labels, results[name, seed][0])
            ref_aris.append(score)
            pairs.append(
                {
                    "model": name,
                    "comparison": "full_vs_subsample",
                    "seed_a": "full",
                    "seed_b": seed,
                    "ari": score,
                }
            )
        counts = np.bincount(labels, minlength=k)
        rows.append(
            {
                "model": name,
                "algorithm": algorithm,
                "version": version,
                "k": k,
                "covariance": covariance,
                "fit_rows": len(fit),
                "subsample_rows": int(0.8 * len(fit)),
                "validation_rows": len(val),
                "silhouette": sil,
                "davies_bouldin": db,
                "calinski_harabasz": ch,
                "common_silhouette": cs,
                "common_db": cd,
                "common_ch": cc,
                "subsample_ari_mean": np.mean(aris),
                "subsample_ari_min": np.min(aris),
                "full_vs_subsample_ari_mean": np.mean(ref_aris),
                "full_vs_subsample_ari_min": np.min(ref_aris),
                "min_cluster_fraction": counts.min() / len(val),
                "converged": converged,
                "subsample_nonconverged": sum(
                    results[name, s][2] is not None and not results[name, s][2] for s in seeds
                ),
                "mean_confidence": np.mean(confidence) if confidence is not None else np.nan,
                "confident_fraction": np.mean(confidence >= 0.9)
                if confidence is not None
                else np.nan,
            }
        )
        for cluster in range(k):
            mask = labels == cluster
            sizes.append(
                {
                    "model": name,
                    "cluster": cluster,
                    "count": int(mask.sum()),
                    "fraction": mask.mean(),
                }
            )
            if not mask.any():
                continue
            for col in val.columns:
                x = val.loc[mask, col]
                profiles.append(
                    {
                        "model": name,
                        "cluster": cluster,
                        "feature": col,
                        "mean": x.mean(),
                        "std": x.std(),
                        "median": x.median(),
                        "q25": x.quantile(0.25),
                        "q75": x.quantile(0.75),
                        "standardized_mean": standardized.loc[mask, col].mean(),
                    }
                )
        # Eta squared measures association with generated labels, not ground truth.
        for col in val.columns:
            x = val[col].to_numpy(dtype=float)
            total = np.sum((x - x.mean()) ** 2)
            between = sum(
                np.sum(labels == c) * (x[labels == c].mean() - x.mean()) ** 2
                for c in np.unique(labels)
            )
            importance.append(
                {
                    "model": name,
                    "feature": col,
                    "eta_squared": between / total if total else 0.0,
                }
            )
        assignments.extend(
            {
                "model": name,
                "row_index": i,
                "cluster": int(label),
                "confidence": confidence[j] if confidence is not None else np.nan,
            }
            for j, (i, label) in enumerate(zip(val.index, labels))
        )
        plt.figure(figsize=(8, 6))
        sns.scatterplot(
            x=projection[idx, 0],
            y=projection[idx, 1],
            hue=labels[idx].astype(str),
            s=12,
            alpha=0.55,
            linewidth=0,
        )
        plt.xlabel(f"PC1 ({pca.explained_variance_ratio_[0]:.1%})")
        plt.ylabel(f"PC2 ({pca.explained_variance_ratio_[1]:.1%})")
        plt.title(name + " — shared standardized B+D PCA")
        save_plot(out / f"{name}_pca.png")
        plt.figure(figsize=(15, max(3, k * 0.65)))
        sns.heatmap(
            standardized.groupby(labels).mean(),
            center=0,
            cmap="coolwarm",
            annot=True,
            fmt=".1f",
        )
        plt.xlabel("Original attributes")
        plt.ylabel("Cluster")
        plt.title(name + " — standardized cluster means")
        save_plot(out / f"{name}_profiles.png")
        plt.figure(figsize=(7, 4))
        plt.bar(range(k), counts)
        plt.xlabel("Cluster")
        plt.ylabel("Validation observations")
        plt.title(name)
        save_plot(out / f"{name}_sizes.png")
        fig, axes = plt.subplots(2, 4, figsize=(15, 7))
        for ax, col in zip(axes.flat, GROUP_B):
            sns.boxplot(x=labels, y=val[col].to_numpy(), ax=ax, showfliers=False)
            ax.set_title(col)
            ax.set_xlabel("Cluster")
        axes.flat[-1].set_visible(False)
        fig.suptitle(name + " — integer attributes (fliers hidden)")
        save_plot(out / f"{name}_boxplots.png")
        if confidence is not None:
            plt.figure(figsize=(7, 4))
            plt.hist(confidence, bins=40)
            plt.axvline(0.9, linestyle="--")
            plt.xlabel("Maximum posterior probability")
            plt.ylabel("Observations")
            plt.title(name)
            save_plot(out / f"{name}_confidence.png")
    for a, b in combinations(baseline, 2):
        comparisons.append(
            {
                "model_a": a,
                "model_b": b,
                "ari": adjusted_rand_score(baseline[a], baseline[b]),
            }
        )
    summary = pd.DataFrame(rows)
    for filename, records in [
        ("evaluation_summary", rows),
        ("subsample_stability_pairs", pairs),
        ("cluster_profiles", profiles),
        ("feature_association", importance),
        ("cluster_sizes", sizes),
        ("model_agreement", comparisons),
        ("validation_assignments", assignments),
    ]:
        pd.DataFrame(records).to_csv(out / f"{filename}.csv", index=False)
    matrix = pd.DataFrame(
        [[adjusted_rand_score(baseline[a], baseline[b]) for b in baseline] for a in baseline],
        index=baseline,
        columns=baseline,
    )
    plt.figure(figsize=(10, 8))
    sns.heatmap(matrix, annot=True, fmt=".3f", vmin=-1, vmax=1, cmap="viridis")
    plt.title("Agreement between full-fit validation partitions")
    save_plot(out / "model_agreement.png")
    plt.figure(figsize=(10, 6))
    sns.scatterplot(
        data=summary,
        x="subsample_ari_mean",
        y="common_silhouette",
        hue="algorithm",
        s=90,
    )
    for _, r in summary.iterrows():
        plt.annotate(
            r["model"],
            (r["subsample_ari_mean"], r["common_silhouette"]),
            fontsize=7,
            xytext=(4, 4),
            textcoords="offset points",
        )
    plt.title("Subsample stability versus common-space silhouette")
    save_plot(out / "stability_comparison.png")
    print(
        summary[
            [
                "model",
                "silhouette",
                "common_silhouette",
                "subsample_ari_mean",
                "subsample_ari_min",
                "min_cluster_fraction",
            ]
        ].to_string(index=False)
    )
    print(f"Results saved in {out}")


if __name__ == "__main__":
    freeze_support()
    main()
