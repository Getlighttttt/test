from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from preprocessing import CONFIGS, load_data, prepare_data, split_data

ROOT = Path(__file__).resolve().parents[1]

TABLES = ROOT / "results" / "tables"
FIGURES = ROOT / "results" / "figures"

RESULTS_PATH = TABLES / "gmm_results.csv"

RANDOM_STATE = 42

VERSIONS = ["V01", "V05", "V06", "V09", "V10", "V11", "V15", "V16"]

COVARIANCE_TYPES = ["spherical", "diag", "tied", "full"]

MIN_COMPONENTS = 1
MAX_COMPONENTS = 20

FIT_SAMPLE_SIZE = 20000
EVAL_SAMPLE_SIZE = 3000

N_INIT = 2
MAX_ITER = 200
REG_COVAR = 1e-6
TOL = 1e-3

THREADS = 4
CONFIDENCE_THRESHOLD = 0.90

RESUME = True


def run_experiments():

    TABLES.mkdir(parents=True, exist_ok=True)

    X = load_data()

    # Same split as in K-Means experiments
    X_train, X_test = split_data(X)

    X_fit, X_val = train_test_split(X_train, test_size=0.2, random_state=RANDOM_STATE)

    rng = np.random.default_rng(RANDOM_STATE)

    # Same sampling procedure as K-Means
    fit_indices = rng.choice(len(X_fit), size=min(FIT_SAMPLE_SIZE, len(X_fit)), replace=False)

    eval_indices = rng.choice(len(X_val), size=min(EVAL_SAMPLE_SIZE, len(X_val)), replace=False)

    # Resume previously completed experiments
    if RESUME and RESULTS_PATH.exists():
        existing = pd.read_csv(RESULTS_PATH)
        results = existing.to_dict("records")

        completed = {
            (row["version"], row["covariance_type"], int(row["n_components"])) for row in results
        }

    else:
        results = []
        completed = set()

    total = len(VERSIONS) * len(COVARIANCE_TYPES) * (MAX_COMPONENTS - MIN_COMPONENTS + 1)

    current = 0

    print("\n=== GMM EXPERIMENTS ===")
    print(f"Training pool: {len(X_fit)}")
    print(f"Validation pool: {len(X_val)}")
    print(f"Final test set: {len(X_test)}")
    print(f"Fit sample: {len(fit_indices)}")
    print(f"Evaluation sample: {len(eval_indices)}")
    print(f"Total experiments: {total}")
    print(f"Previously completed: {len(completed)}")

    for version in VERSIONS:
        if version not in CONFIGS:
            raise ValueError(f"Unknown version: {version}")

        print(f"\n=== {version} ===")

        train, val, _ = prepare_data(X_fit, X_val, version)

        train_sample = train[fit_indices]
        val_sample = val[eval_indices]

        for covariance in COVARIANCE_TYPES:
            print(f"\nCovariance type: {covariance}")

            for k in range(MIN_COMPONENTS, MAX_COMPONENTS + 1):
                current += 1

                key = (version, covariance, k)

                if key in completed:
                    continue

                model = GaussianMixture(
                    n_components=k,
                    covariance_type=covariance,
                    n_init=N_INIT,
                    max_iter=MAX_ITER,
                    reg_covar=REG_COVAR,
                    tol=TOL,
                    init_params="kmeans",
                    random_state=RANDOM_STATE,
                )

                start = perf_counter()

                try:
                    with threadpool_limits(limits=THREADS):
                        # Fit GMM
                        model.fit(train_sample)

                        labels = model.predict(val_sample)

                        probabilities = model.predict_proba(val_sample)

                        elapsed = perf_counter() - start

                        # Cluster membership confidence
                        confidence = probabilities.max(axis=1)

                        mean_confidence = confidence.mean()

                        confident_percentage = (confidence >= CONFIDENCE_THRESHOLD).mean() * 100

                        # Statistical model evaluation
                        bic = model.bic(train_sample)
                        aic = model.aic(train_sample)

                        train_log_likelihood = model.score(train_sample)

                        val_log_likelihood = model.score(val_sample)

                        # Cluster sizes
                        cluster_sizes = np.bincount(labels, minlength=k)

                        actual_clusters = len(np.unique(labels))

                        # Geometric clustering metrics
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
                        "n_components": k,
                        "covariance_type": covariance,
                        "actual_clusters": actual_clusters,
                        "silhouette": silhouette,
                        "davies_bouldin": davies_bouldin,
                        "calinski_harabasz": calinski_harabasz,
                        "bic": bic,
                        "aic": aic,
                        "train_log_likelihood": train_log_likelihood,
                        "val_log_likelihood": val_log_likelihood,
                        "mean_confidence": mean_confidence,
                        "confident_percentage": confident_percentage,
                        "min_cluster_size": cluster_sizes.min(),
                        "max_cluster_size": cluster_sizes.max(),
                        "converged": model.converged_,
                        "iterations": model.n_iter_,
                        "time_seconds": elapsed,
                        "n_init": N_INIT,
                        "max_iter": MAX_ITER,
                        "reg_covar": REG_COVAR,
                        "random_state": RANDOM_STATE,
                    }

                    results.append(result)
                    completed.add(key)

                    print(
                        f"[{current}/{total}] "
                        f"k={k:2d} | "
                        f"Sil={silhouette:.4f} | "
                        f"BIC={bic:.2f} | "
                        f"LL={val_log_likelihood:.4f} | "
                        f"Conf={mean_confidence:.4f} | "
                        f"Conv={model.converged_} | "
                        f"Time={elapsed:.2f}s",
                        flush=True,
                    )

                    # Save after every experiment
                    temporary_path = RESULTS_PATH.with_suffix(".tmp")

                    pd.DataFrame(results).to_csv(temporary_path, index=False)

                    temporary_path.replace(RESULTS_PATH)

                except (ValueError, np.linalg.LinAlgError) as error:
                    print(f"Experiment failed: {version}, {covariance}, k={k}: {error}")

    return pd.DataFrame(results)


def create_summary(results):

    if results.empty:
        raise RuntimeError("No experiment results available.")

    # Only use converged models for model selection
    valid = results[results["converged"] == True].copy()

    if valid.empty:
        raise RuntimeError("No converged GMM models.")

    # Best BIC per dataset version
    best_bic_indices = valid.groupby("version")["bic"].idxmin()

    best_bic = valid.loc[best_bic_indices]

    best_bic.to_csv(TABLES / "gmm_best_bic_per_version.csv", index=False)

    # Best BIC per covariance type and version
    best_covariance_indices = valid.groupby(["version", "covariance_type"])["bic"].idxmin()

    best_covariance = valid.loc[best_covariance_indices]

    best_covariance.to_csv(TABLES / "gmm_best_per_covariance.csv", index=False)

    # Best silhouette per dataset version
    valid_silhouette = valid.dropna(subset=["silhouette"])

    best_silhouette_indices = valid_silhouette.groupby("version")["silhouette"].idxmax()

    best_silhouette = valid_silhouette.loc[best_silhouette_indices].sort_values(
        "silhouette", ascending=False
    )

    best_silhouette.to_csv(TABLES / "gmm_best_silhouette_per_version.csv", index=False)

    columns = [
        "version",
        "covariance_type",
        "n_components",
        "silhouette",
        "bic",
        "val_log_likelihood",
        "mean_confidence",
        "confident_percentage",
    ]

    print("\n=== BEST BIC PER VERSION ===")

    print(best_bic[columns].to_string(index=False))

    print("\n=== BEST SILHOUETTE PER VERSION ===")

    print(best_silhouette[columns].to_string(index=False))

    print("\n=== CONVERGENCE SUMMARY ===")

    print(results.groupby("covariance_type")["converged"].agg(["sum", "count", "mean"]))

    return best_bic, best_silhouette


def create_visualizations(results, best_bic, best_silhouette):

    FIGURES.mkdir(parents=True, exist_ok=True)

    valid = results[results["converged"] == True].copy()

    # 1. BIC curves for each preprocessing version
    fig, axes = plt.subplots(2, 4, figsize=(20, 10))

    axes = axes.flatten()

    for i, version in enumerate(VERSIONS):
        subset = valid[valid["version"] == version]

        for covariance in COVARIANCE_TYPES:
            curve = subset[subset["covariance_type"] == covariance].sort_values("n_components")

            axes[i].plot(
                curve["n_components"],
                curve["bic"],
                marker="o",
                markersize=3,
                label=covariance,
            )

        axes[i].set_title(version)
        axes[i].set_xlabel("Number of components")
        axes[i].set_ylabel("BIC")
        axes[i].grid(alpha=0.3)
        axes[i].legend()

    fig.suptitle("GMM: BIC curves")

    plt.tight_layout()

    plt.savefig(FIGURES / "gmm_bic_curves.png", dpi=150)

    plt.close()

    # 2. Silhouette heatmaps per covariance type
    fig, axes = plt.subplots(2, 2, figsize=(22, 12))

    axes = axes.flatten()

    for i, covariance in enumerate(COVARIANCE_TYPES):
        subset = valid[valid["covariance_type"] == covariance].dropna(subset=["silhouette"])

        if subset.empty:
            axes[i].set_visible(False)
            continue

        pivot = subset.pivot(index="version", columns="n_components", values="silhouette")

        sns.heatmap(pivot, annot=True, fmt=".3f", cmap="viridis", ax=axes[i])

        axes[i].set_title(covariance)

    fig.suptitle("GMM: Silhouette Score")

    plt.tight_layout()

    plt.savefig(FIGURES / "gmm_silhouette_heatmaps.png", dpi=150)

    plt.close()

    # 3. Best silhouette per version
    if not best_silhouette.empty:
        plt.figure(figsize=(12, 6))

        sns.barplot(data=best_silhouette, x="version", y="silhouette")

        plt.title("GMM: Best Silhouette per version")
        plt.tight_layout()

        plt.savefig(FIGURES / "gmm_best_silhouette.png", dpi=150)

        plt.close()

    # 4. Selected number of components according to BIC
    plt.figure(figsize=(12, 6))

    sns.barplot(data=best_bic, x="version", y="n_components", hue="covariance_type")

    plt.title("GMM: Best component count according to BIC")
    plt.ylabel("Number of components")
    plt.tight_layout()

    plt.savefig(FIGURES / "gmm_best_component_counts.png", dpi=150)

    plt.close()

    # 5. Membership confidence for BIC-selected models
    plt.figure(figsize=(12, 6))

    sns.barplot(data=best_bic, x="version", y="mean_confidence", hue="covariance_type")

    plt.ylim(0, 1)

    plt.title("GMM: Mean membership confidence")
    plt.tight_layout()

    plt.savefig(FIGURES / "gmm_membership_confidence.png", dpi=150)

    plt.close()


def main():

    results = run_experiments()

    best_bic, best_silhouette = create_summary(results)

    create_visualizations(results, best_bic, best_silhouette)

    print("\nGMM experiments completed.")


if __name__ == "__main__":
    main()
