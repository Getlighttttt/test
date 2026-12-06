"""Refine shortlisted clustering models without using the final test set."""

import argparse
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import combinations
from multiprocessing import freeze_support
from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from preprocessing import CONFIGS, load_data, prepare_data, split_data

ROOT = Path(__file__).resolve().parents[1]
SEEDS = [42, 123, 456, 789, 2026]
EVAL_SIZE = 3000
KMEANS = {"V05": [2, 4, 5, 6], "V09": [2, 4, 5, 6, 7], "V15": [2, 4, 5, 6, 7]}
GMM = [
    ("V15", "tied", [2, 4, 5, 6, 7]),
    ("V15", "spherical", [2]),
    ("V15", "diag", [17]),
    ("V05", "tied", [2]),
    ("V05", "full", [20, 25, 30]),
    ("V06", "full", [16, 19]),
    ("V09", "tied", [2, 5, 6]),
    ("V09", "diag", [20, 25, 30]),
    ("V09", "full", [14, 20]),
    ("V10", "full", [18, 20]),
    ("V16", "full", [17]),
]
# Stress-test regularization only for selected complex GMMs.
REG_CHECKS = [
    ("V15", "diag", 17),
    ("V05", "full", 20),
    ("V09", "diag", 20),
    ("V06", "full", 16),
]


def configurations(regularization=False):
    configs = [("kmeans", v, "none", k, 0.0) for v, ks in KMEANS.items() for k in ks]
    configs += [("gmm", v, c, k, 1e-6) for v, c, ks in GMM for k in ks]
    if regularization:
        configs += [("gmm", v, c, k, r) for v, c, k in REG_CHECKS for r in (1e-4, 1e-3)]
    return configs


def geometry(X, labels):
    if not 2 <= len(np.unique(labels)) < len(labels):
        return [np.nan] * 3
    return [
        silhouette_score(X, labels),
        davies_bouldin_score(X, labels),
        calinski_harabasz_score(X, labels),
    ]


def fit_one(config, seed, train, val, eval_idx, reference, smoke=False):
    algorithm, version, covariance, k, reg = config
    if algorithm == "kmeans":
        model = KMeans(n_clusters=k, n_init=2 if smoke else 10, max_iter=500, random_state=seed)
    else:
        model = GaussianMixture(
            n_components=k,
            covariance_type=covariance,
            reg_covar=reg,
            n_init=1 if smoke else 3,
            max_iter=500,
            tol=1e-3,
            random_state=seed,
        )
    start = perf_counter()
    model.fit(train)
    labels = model.predict(val)
    elapsed = perf_counter() - start
    sizes = np.bincount(labels, minlength=k)
    sil, db, ch = geometry(val[eval_idx], labels[eval_idx])
    # Common evaluation geometry: standardized B+D, same rows for every model.
    ref_sil, ref_db, ref_ch = geometry(reference[eval_idx], labels[eval_idx])
    row = {
        "algorithm": algorithm,
        "version": version,
        "covariance_type": covariance,
        "k": k,
        "reg_covar": reg,
        "seed": seed,
        "n_features": train.shape[1],
        "fit_rows": len(train),
        "val_rows": len(val),
        "geometry_rows": len(eval_idx),
        "silhouette": sil,
        "davies_bouldin": db,
        "calinski_harabasz": ch,
        "common_silhouette": ref_sil,
        "common_db": ref_db,
        "common_ch": ref_ch,
        "actual_clusters": int(np.count_nonzero(sizes)),
        "min_cluster_size": int(sizes.min()),
        "max_cluster_size": int(sizes.max()),
        "min_cluster_fraction": float(sizes.min() / len(val)),
        "iterations": int(model.n_iter_),
        "time_seconds": elapsed,
        "converged": bool(model.converged_) if algorithm == "gmm" else None,
    }
    if algorithm == "gmm":
        confidence = model.predict_proba(val).max(axis=1)
        row.update(
            bic=model.bic(train),
            aic=model.aic(train),
            train_log_likelihood=model.score(train),
            val_log_likelihood=model.score(val),
            mean_confidence=confidence.mean(),
            confident_percentage=100 * (confidence >= 0.9).mean(),
        )
    else:
        row["inertia"] = model.inertia_
    return row, labels


def atomic_csv(df, path):
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    tmp.replace(path)


def worker(config, seed, train, val, eval_idx, reference, smoke, threads):
    with threadpool_limits(limits=threads):
        return fit_one(config, seed, train, val, eval_idx, reference, smoke)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--smoke", action="store_true", help="Small integration test, separate output"
    )
    parser.add_argument(
        "--regularization",
        action="store_true",
        help="Include eight additional GMM configurations",
    )
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or args.threads < 1:
        parser.error("workers and threads must be positive")
    print(
        f"Workers: {args.workers} | Threads per worker: {args.threads} | Logical CPUs: {os.cpu_count()}",
        flush=True,
    )
    suffix = "_smoke" if args.smoke else "_reg" if args.regularization else ""
    out = ROOT / "results" / ("refinement" + suffix)
    out.mkdir(parents=True, exist_ok=True)
    checkpoints = out / "checkpoints"
    checkpoints.mkdir(exist_ok=True)
    X = load_data()
    X_train, X_test = split_data(X)
    X_fit, X_val = train_test_split(X_train, test_size=0.2, random_state=42)
    rng = np.random.default_rng(42)
    # Consume the same RNG draw as screening to reproduce its validation sample.
    rng.choice(len(X_fit), size=min(20000, len(X_fit)), replace=False)
    eval_idx = rng.choice(len(X_val), size=min(EVAL_SIZE, len(X_val)), replace=False)
    configs = configurations(args.regularization)
    seeds = SEEDS
    if args.smoke:
        configs = [("kmeans", "V15", "none", 2, 0.0), ("gmm", "V15", "tied", 2, 1e-6)]
        seeds = SEEDS[:2]
        X_fit = X_fit.iloc[:1000]
        X_val = X_val.iloc[:500]
        eval_idx = np.arange(len(X_val))
    _, reference, _ = prepare_data(X_fit, X_val, "V06")
    # Include dataset contents, split, settings and script in checkpoint identity.
    h = hashlib.sha256(b"refinement_parallel_v1")
    h.update(Path(__file__).read_bytes())
    h.update(Path(__file__).with_name("preprocessing.py").read_bytes())
    h.update(pd.util.hash_pandas_object(X, index=True).values.tobytes())
    h.update(
        json.dumps(
            [configs, seeds, len(X_fit), len(X_val), eval_idx.tolist(), CONFIGS],
            sort_keys=True,
        ).encode()
    )
    signature = h.hexdigest()[:16]
    rows, summaries, pairs = [], [], []
    print(f"Fit: {len(X_fit)} | Validation: {len(X_val)} | Final test unused: {len(X_test)}")
    print(
        f"Configurations: {len(configs)} | Runs: {len(configs) * len(seeds)}",
        flush=True,
    )
    current = 0
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = {}
        records = {}
        for config in configs:
            algorithm, version, covariance, k, reg = config
            train, val, _ = prepare_data(X_fit, X_val, version)
            name = f"{algorithm}_{version}_{covariance}_{k}_{reg:g}"
            for seed in seeds:
                path = checkpoints / f"{signature}_{name}_{seed}.npz"
                if path.exists():
                    with np.load(path, allow_pickle=False) as saved:
                        records[(name, seed)] = (
                            json.loads(saved["metrics"].item()),
                            saved["labels"],
                        )
                else:
                    future = executor.submit(
                        worker,
                        config,
                        seed,
                        train,
                        val,
                        eval_idx,
                        reference,
                        args.smoke,
                        args.threads,
                    )
                    futures[future] = (name, seed, path)
        current = len(records)
        print(f"Resuming {current} completed runs", flush=True)
        for future in as_completed(futures):
            name, seed, path = futures[future]
            row, labels = future.result()
            tmp = path.with_suffix(".tmp")
            with tmp.open("wb") as f:
                np.savez_compressed(f, metrics=json.dumps(row, default=float), labels=labels)
            tmp.replace(path)
            records[(name, seed)] = (row, labels)
            current += 1
            print(
                f"[{current}/{len(configs) * len(seeds)}] {name} seed={seed} "
                f"sil={row['silhouette']:.4f} time={row['time_seconds']:.2f}s",
                flush=True,
            )
            atomic_csv(
                pd.DataFrame([r for r, _ in records.values()]),
                out / "refinement_runs.csv",
            )
    for config in configs:
        algorithm, version, covariance, k, reg = config
        name = f"{algorithm}_{version}_{covariance}_{k}_{reg:g}"
        local_rows, predictions = [], {}
        for seed in seeds:
            row, labels = records[(name, seed)]
            rows.append(row)
            local_rows.append(row)
            predictions[seed] = labels
        aris = []
        for a, b in combinations(seeds, 2):
            ari = adjusted_rand_score(predictions[a], predictions[b])
            aris.append(ari)
            pairs.append({"configuration": name, "seed_a": a, "seed_b": b, "ari": ari})
        df = pd.DataFrame(local_rows)
        summary = {
            "configuration": name,
            "algorithm": algorithm,
            "version": version,
            "covariance_type": covariance,
            "k": k,
            "reg_covar": reg,
            "runs": len(df),
            "ari_mean": np.mean(aris),
            "ari_min": np.min(aris),
            "ari_std": np.std(aris),
            "minimum_cluster_fraction": df.min_cluster_fraction.min(),
            "all_clusters_present": bool((df.actual_clusters == k).all()),
        }
        summary["convergence_rate"] = df.converged.mean() if algorithm == "gmm" else np.nan
        for metric in [
            "silhouette",
            "davies_bouldin",
            "calinski_harabasz",
            "common_silhouette",
            "common_db",
            "common_ch",
            "bic",
            "aic",
            "val_log_likelihood",
            "mean_confidence",
            "confident_percentage",
            "inertia",
            "time_seconds",
        ]:
            if metric in df:
                summary[metric + "_mean"] = df[metric].mean()
                summary[metric + "_std"] = df[metric].std(ddof=0)
        summaries.append(summary)
        atomic_csv(pd.DataFrame(summaries), out / "refinement_summary.csv")
        atomic_csv(pd.DataFrame(pairs), out / "refinement_stability_pairs.csv")
    atomic_csv(pd.DataFrame(rows), out / "refinement_runs.csv")
    summary = pd.DataFrame(summaries)
    print(
        summary[
            [
                "configuration",
                "silhouette_mean",
                "common_silhouette_mean",
                "ari_mean",
                "ari_min",
            ]
        ].to_string(index=False)
    )
    fig, ax = plt.subplots(figsize=(10, 7))
    for algorithm, group in summary.groupby("algorithm"):
        ax.scatter(group.ari_mean, group.silhouette_mean, label=algorithm, alpha=0.8)
    ax.set(
        xlabel="Mean pairwise ARI",
        ylabel="Mean silhouette (model feature space)",
        title="Clustering refinement: stability and separation",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "refinement_stability.png", dpi=150)
    plt.close(fig)
    print(f"Results saved in {out}")


if __name__ == "__main__":
    freeze_support()
    main()
