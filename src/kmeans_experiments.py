from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.cluster import KMeans
from sklearn.metrics import (
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from preprocessing import CONFIGS, load_data, prepare_data, split_data

ROOT = Path(__file__).resolve().parents[1]

TABLES = ROOT / "results" / "tables"
FIGURES = ROOT / "results" / "figures"

RANDOM_STATE = 42

MIN_CLUSTERS = 2
MAX_CLUSTERS = 15

FIT_SAMPLE_SIZE = 20000
EVAL_SAMPLE_SIZE = 3000

N_INIT = 5
MAX_ITER = 300


def run_experiments():

    X = load_data()

    # Keep final test set untouched
    X_train, X_test = split_data(X)

    # Separate validation data
    X_fit, X_val = train_test_split(X_train, test_size=0.2, random_state=RANDOM_STATE)

    rng = np.random.default_rng(RANDOM_STATE)

    fit_indices = rng.choice(len(X_fit), size=min(FIT_SAMPLE_SIZE, len(X_fit)), replace=False)

    eval_indices = rng.choice(len(X_val), size=min(EVAL_SAMPLE_SIZE, len(X_val)), replace=False)

    results = []

    TABLES.mkdir(parents=True, exist_ok=True)

    total = len(CONFIGS) * (MAX_CLUSTERS - MIN_CLUSTERS + 1)

    current = 0

    print("\n=== K-MEANS EXPERIMENTS ===")
    print(f"Training pool: {len(X_fit)}")
    print(f"Validation pool: {len(X_val)}")
    print(f"Final test set: {len(X_test)}")
    print(f"Fit sample: {len(fit_indices)}")
    print(f"Evaluation sample: {len(eval_indices)}")
    print(f"Total experiments: {total}")

    for version in CONFIGS:
        print(f"\n=== {version} ===")

        train, val, _ = prepare_data(X_fit, X_val, version)

        train_sample = train[fit_indices]
        val_sample = val[eval_indices]

        for k in range(MIN_CLUSTERS, MAX_CLUSTERS + 1):
            current += 1

            model = KMeans(
                n_clusters=k,
                init="k-means++",
                n_init=N_INIT,
                max_iter=MAX_ITER,
                random_state=RANDOM_STATE,
            )

            start = perf_counter()

            with threadpool_limits(limits=4):
                model.fit(train_sample)
                labels = model.predict(val_sample)

                elapsed = perf_counter() - start

                cluster_sizes = np.bincount(labels, minlength=k)

                actual_clusters = len(np.unique(labels))

                if 2 <= actual_clusters < len(labels):
                    silhouette = silhouette_score(val_sample, labels)

                    davies_bouldin = davies_bouldin_score(val_sample, labels)

                    calinski_harabasz = calinski_harabasz_score(val_sample, labels)

                else:
                    silhouette = np.nan
                    davies_bouldin = np.nan
                    calinski_harabasz = np.nan

            result = {
                "version": version,
                "n_features": train.shape[1],
                "n_clusters": k,
                "actual_clusters": actual_clusters,
                "silhouette": silhouette,
                "davies_bouldin": davies_bouldin,
                "calinski_harabasz": calinski_harabasz,
                "inertia": model.inertia_,
                "iterations": model.n_iter_,
                "time_seconds": elapsed,
                "min_cluster_size": cluster_sizes.min(),
                "max_cluster_size": cluster_sizes.max(),
            }

            results.append(result)

            print(
                f"[{current}/{total}] "
                f"k={k:2d} | "
                f"Silhouette={silhouette:.4f} | "
                f"DB={davies_bouldin:.4f} | "
                f"CH={calinski_harabasz:.2f} | "
                f"Time={elapsed:.2f}s"
            )

        # Save intermediate results after each version
        pd.DataFrame(results).to_csv(TABLES / "kmeans_results.csv", index=False)

    return pd.DataFrame(results)


def create_summary(results):

    valid = results.dropna(subset=["silhouette"])

    best_indices = valid.groupby("version")["silhouette"].idxmax()

    best_per_version = valid.loc[best_indices].copy()

    best_per_version = best_per_version.sort_values("silhouette", ascending=False)

    best_per_version.to_csv(TABLES / "kmeans_best_per_version.csv", index=False)

    columns = [
        "version",
        "n_features",
        "n_clusters",
        "silhouette",
        "davies_bouldin",
        "calinski_harabasz",
        "time_seconds",
    ]

    print("\n=== BEST RESULT PER VERSION ===")

    print(best_per_version[columns].to_string(index=False))

    print("\n=== TOP 10 CONFIGURATIONS ===")

    print(valid.nlargest(10, "silhouette")[columns].to_string(index=False))

    return best_per_version


def create_visualizations(results, best_per_version):

    FIGURES.mkdir(parents=True, exist_ok=True)

    # 1. Silhouette heatmap
    pivot = results.pivot(index="version", columns="n_clusters", values="silhouette")

    plt.figure(figsize=(16, 9))

    sns.heatmap(pivot, annot=True, fmt=".3f", cmap="viridis")

    plt.title("K-Means: Silhouette Score")

    plt.xlabel("Number of clusters")
    plt.ylabel("Preprocessing version")

    plt.tight_layout()

    plt.savefig(FIGURES / "kmeans_silhouette_heatmap.png", dpi=150)

    plt.close()

    # 2. Best silhouette per dataset version
    plt.figure(figsize=(12, 6))

    sns.barplot(data=best_per_version, x="version", y="silhouette")

    plt.title("Best Silhouette Score per preprocessing version")

    plt.xlabel("Preprocessing version")
    plt.ylabel("Silhouette Score")

    plt.tight_layout()

    plt.savefig(FIGURES / "kmeans_best_versions.png", dpi=150)

    plt.close()

    # 3. Elbow curves
    fig, axes = plt.subplots(4, 4, figsize=(18, 14))

    axes = axes.flatten()

    for i, version in enumerate(CONFIGS):
        subset = results[results["version"] == version]

        axes[i].plot(subset["n_clusters"], subset["inertia"], marker="o", markersize=3)

        axes[i].set_title(version)
        axes[i].set_xlabel("Number of clusters")
        axes[i].set_ylabel("Inertia")
        axes[i].grid(alpha=0.3)

    for i in range(len(CONFIGS), len(axes)):
        axes[i].set_visible(False)

    fig.suptitle("K-Means elbow curves")

    plt.tight_layout()

    plt.savefig(FIGURES / "kmeans_elbow_curves.png", dpi=150)

    plt.close()

    # 4. Silhouette curves
    plt.figure(figsize=(14, 8))

    for version in CONFIGS:
        subset = results[results["version"] == version]

        plt.plot(
            subset["n_clusters"],
            subset["silhouette"],
            marker="o",
            markersize=3,
            label=version,
        )

    plt.title("Silhouette Score for different cluster counts")

    plt.xlabel("Number of clusters")
    plt.ylabel("Silhouette Score")
    plt.legend(ncol=2)
    plt.grid(alpha=0.3)

    plt.tight_layout()

    plt.savefig(FIGURES / "kmeans_silhouette_curves.png", dpi=150)

    plt.close()


def main():

    results = run_experiments()

    best_per_version = create_summary(results)

    create_visualizations(results, best_per_version)

    print("\nK-Means experiments completed.")


if __name__ == "__main__":
    main()
