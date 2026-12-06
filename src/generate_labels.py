"""Fit final descriptive models and export a fixed pseudo-labeled split."""

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from threadpoolctl import threadpool_limits

from preprocessing import (
    ALL_FEATURES,
    DATA_PATH,
    GROUP_A,
    GROUP_B,
    GROUP_C,
    GROUP_D,
    prepare_data,
    split_data,
)

ROOT = Path(__file__).resolve().parents[1]
SEED = 42
VERSION = "V15"
TARGET = "target"
FEATURE_SETS = {
    "P01": ALL_FEATURES,
    "P02": GROUP_B + GROUP_D,
    "P03": GROUP_B,
    "P04": [f for f in GROUP_B if f != "f_09"],
    "P05": GROUP_D,
    "P06": GROUP_A + GROUP_C,
}


def canonical_mapping(model, algorithm):
    """Class 1 is the cluster with the higher training centroid/mean of f_09."""
    centers = model.means_ if algorithm == "gmm" else model.cluster_centers_
    order = np.argsort(centers[:, GROUP_B.index("f_09")])
    return {int(raw): int(label) for label, raw in enumerate(order)}


def assign(model, x, mapping):
    raw = model.predict(x)
    return np.array([mapping[int(label)] for label in raw], dtype=int)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("threads must be positive")
    raw = pd.read_csv(DATA_PATH)
    if raw["id"].isna().any() or not raw["id"].is_unique:
        raise ValueError("Expected unique, nonmissing original IDs.")
    x = raw[ALL_FEATURES].copy()
    if not np.isfinite(x.to_numpy(dtype=float)).all():
        raise ValueError("Nonfinite input features.")
    train, test = split_data(x)
    assert len(train) + len(test) == len(x)
    assert train.index.intersection(test.index).empty
    a, b, prep = prepare_data(train, test, VERSION)
    if prep["columns"] != GROUP_B or prep["scaler"] is not None or prep["pca"] is not None:
        raise ValueError("Expected V15 to contain only unscaled group B.")

    models = {
        "kmeans": KMeans(n_clusters=2, n_init=10, max_iter=500, random_state=SEED),
        "gmm": GaussianMixture(
            n_components=2,
            covariance_type="tied",
            n_init=3,
            max_iter=500,
            reg_covar=1e-6,
            random_state=SEED,
        ),
    }
    out = ROOT / "results" / "final_clustering"
    data_out = ROOT / "data" / "processed"
    model_out = ROOT / "models"
    for directory in (out, data_out, model_out):
        directory.mkdir(parents=True, exist_ok=True)
    assignments, confidence, metrics, sizes, profiles = {}, {}, [], [], []
    # Fit only on training observations. Test metrics never drive selection.
    with threadpool_limits(limits=args.threads):
        for name, model in models.items():
            model.fit(a)
            if name == "gmm" and not model.converged_:
                raise RuntimeError("Final GMM did not converge.")
            mapping = canonical_mapping(model, name)
            joblib.dump(
                {
                    "model": model,
                    "preprocessing": prep,
                    "version": VERSION,
                    "label_mapping": mapping,
                    "features": GROUP_B,
                    "sklearn_version": sklearn.__version__,
                },
                model_out / f"final_{name}.joblib",
            )
            for split, matrix, frame in [("train", a, train), ("test", b, test)]:
                labels = assign(model, matrix, mapping)
                if len(np.unique(labels)) != 2:
                    raise RuntimeError(f"{name} has fewer than two clusters in {split}.")
                assignments[name, split] = labels
                # Identical deterministic evaluation sample for both models.
                idx = np.random.default_rng(SEED).choice(
                    len(matrix), min(3000, len(matrix)), replace=False
                )
                row = {
                    "model": name,
                    "split": split,
                    "rows": len(matrix),
                    "geometry_sample_size": len(idx),
                    "silhouette": silhouette_score(matrix[idx], labels[idx]),
                    "davies_bouldin": davies_bouldin_score(matrix[idx], labels[idx]),
                    "calinski_harabasz": calinski_harabasz_score(matrix[idx], labels[idx]),
                    "iterations": model.n_iter_,
                }
                if name == "gmm":
                    probabilities = model.predict_proba(matrix)
                    confidence[split] = probabilities.max(axis=1)
                    row.update(
                        mean_confidence=float(confidence[split].mean()),
                        confidence_ge_90=float((confidence[split] >= 0.9).mean()),
                        mean_log_likelihood=model.score(matrix),
                        converged=bool(model.converged_),
                    )
                    if split == "train":
                        row.update(bic=model.bic(matrix), aic=model.aic(matrix))
                metrics.append(row)
                for label in (0, 1):
                    mask = labels == label
                    sizes.append(
                        {
                            "model": name,
                            "split": split,
                            "cluster": label,
                            "count": int(mask.sum()),
                            "fraction": float(mask.mean()),
                        }
                    )
                    group = frame.iloc[np.flatnonzero(mask)]
                    for feature in ALL_FEATURES:
                        profiles.append(
                            {
                                "model": name,
                                "split": split,
                                "cluster": label,
                                "feature": feature,
                                "mean": group[feature].mean(),
                                "std": group[feature].std(),
                                "median": group[feature].median(),
                            }
                        )

    for split, frame in [("train", train), ("test", test)]:
        ids = raw.loc[frame.index, "id"].to_numpy()
        labels = assignments["gmm", split]
        exported = frame.copy()
        exported.insert(0, "id", ids)
        exported[TARGET] = labels
        exported.to_csv(data_out / f"{split}_labeled.csv", index=False)
        # Diagnostic columns kept OUT of classifier inputs to prevent target leakage.
        pd.DataFrame(
            {
                "id": ids,
                "gmm_cluster": labels,
                "gmm_confidence": confidence[split],
                "kmeans_cluster": assignments["kmeans", split],
            }
        ).to_csv(out / f"{split}_assignments.csv", index=False)

    pd.DataFrame(metrics).to_csv(out / "final_metrics.csv", index=False)
    size_table = pd.DataFrame(sizes)
    size_table.to_csv(out / "cluster_sizes.csv", index=False)
    pd.DataFrame(profiles).to_csv(out / "cluster_profiles.csv", index=False)
    pd.DataFrame(
        [
            {
                "split": split,
                "ari": adjusted_rand_score(assignments["kmeans", split], assignments["gmm", split]),
            }
            for split in ("train", "test")
        ]
    ).to_csv(out / "model_agreement.csv", index=False)
    metadata = {
        "target": TARGET,
        "target_source": "GMM V15 tied, 2 components",
        "label_definition": "1 = component with higher fitted f_09 mean; 0 = other component",
        "train_rows": len(train),
        "test_rows": len(test),
        "split_seed": SEED,
        "excluded_predictors": [
            "id",
            TARGET,
            "gmm_confidence",
            "gmm_cluster",
            "kmeans_cluster",
        ],
        "predictor_sets": FEATURE_SETS,
        "sklearn_version": sklearn.__version__,
        "dataset_sha256": hashlib.sha256(DATA_PATH.read_bytes()).hexdigest(),
        "note": "Pseudo-labels, not observed ground truth. No confidence filtering.",
    }
    (data_out / "label_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Train: {len(train)} | Test: {len(test)} | Target: {TARGET}")
    print(size_table.to_string(index=False))
    print("\nFinal clustering metrics:")
    print(pd.DataFrame(metrics).to_string(index=False))
    print(f"\nLabeled datasets: {data_out}\nModels: {model_out}\nDiagnostics: {out}")


if __name__ == "__main__":
    main()
