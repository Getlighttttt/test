from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import RobustScaler, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "raw" / "data.csv"

RANDOM_STATE = 42
TEST_SIZE = 0.2


# Feature groups identified during EDA
GROUP_A = [f"f_{i:02d}" for i in range(7)]
GROUP_B = [f"f_{i:02d}" for i in range(7, 14)]
GROUP_C = [f"f_{i:02d}" for i in range(14, 22)]
GROUP_D = [f"f_{i:02d}" for i in range(22, 29)]


ALL_FEATURES = GROUP_A + GROUP_B + GROUP_C + GROUP_D


# Available feature subsets
FEATURE_SETS = {
    "all": ALL_FEATURES,
    "bd": GROUP_B + GROUP_D,
    "b": GROUP_B,
    "d": GROUP_D,
    "ac": GROUP_A + GROUP_C,
}


# Experimental configurations
CONFIGS = {
    "V01": {"features": "all", "scaling": None},
    "V02": {"features": "all", "scaling": "standard"},
    "V03": {"features": "all", "scaling": "robust"},
    "V04": {"features": "all", "scaling": "standard", "log": True},
    "V05": {"features": "bd", "scaling": None},
    "V06": {"features": "bd", "scaling": "standard"},
    "V07": {"features": "bd", "scaling": "robust"},
    "V08": {"features": "bd", "scaling": "standard", "log": True},
    "V09": {"features": "b", "scaling": "standard"},
    "V10": {"features": "d", "scaling": "standard"},
    "V11": {"features": "ac", "scaling": "standard"},
    "V12": {"features": "bd", "scaling": "standard", "engineering": True},
    "V13": {"features": "bd", "scaling": "standard", "pca": 0.95},
    "V14": {"features": "all", "scaling": "standard", "pca": 0.95},
    "V15": {"features": "b", "scaling": None},
    "V16": {"features": "d", "scaling": None},
}


def load_data():
    """Load the original dataset without the ID attribute."""

    df = pd.read_csv(DATA_PATH)

    X = df[ALL_FEATURES].copy()

    return X


def split_data(X):
    """Create reproducible training and testing subsets."""

    return train_test_split(X, test_size=TEST_SIZE, random_state=RANDOM_STATE, shuffle=True)


def add_features(X):
    """Derive new statistical attributes."""

    X = X.copy()

    if all(col in X.columns for col in GROUP_B):
        discrete = X[GROUP_B]

        X["discrete_sum"] = discrete.sum(axis=1)
        X["discrete_std"] = discrete.std(axis=1)

        X["discrete_range"] = discrete.max(axis=1) - discrete.min(axis=1)

    if all(col in X.columns for col in GROUP_D):
        continuous = X[GROUP_D]

        X["continuous_mean"] = continuous.mean(axis=1)
        X["continuous_std"] = continuous.std(axis=1)

    return X


def log_transform(X):
    """Apply log1p to non-negative integer attributes."""

    X = X.copy()

    columns = [col for col in GROUP_B if col in X.columns]

    X[columns] = np.log1p(X[columns].astype(float))

    return X


def prepare_data(X_train, X_test, version):
    """Prepare a dataset according to the selected configuration."""

    if version not in CONFIGS:
        raise ValueError(f"Unknown configuration: {version}")

    config = CONFIGS[version]

    # 1. Feature selection
    columns = FEATURE_SETS[config["features"]]

    train = X_train[columns].copy()
    test = X_test[columns].copy()

    # 2. Feature engineering
    if config.get("engineering", False):
        train = add_features(train)
        test = add_features(test)

    # 3. Logarithmic transformation
    if config.get("log", False):
        train = log_transform(train)
        test = log_transform(test)

    # Store information about the transformations
    preprocessing = {
        "config": config,
        "columns": train.columns.tolist(),
        "scaler": None,
        "pca": None,
    }

    # 4. Scaling
    scaler = None

    if config["scaling"] == "standard":
        scaler = StandardScaler()

    elif config["scaling"] == "robust":
        scaler = RobustScaler()

    if scaler is not None:
        train = scaler.fit_transform(train)
        test = scaler.transform(test)

        preprocessing["scaler"] = scaler

    else:
        train = train.to_numpy(dtype=float)
        test = test.to_numpy(dtype=float)

    # 5. PCA
    if config.get("pca") is not None:
        pca = PCA(n_components=config["pca"], svd_solver="full")

        train = pca.fit_transform(train)
        test = pca.transform(test)

        preprocessing["pca"] = pca

    return train, test, preprocessing


def main():

    X = load_data()

    X_train, X_test = split_data(X)

    print("\n=== ORIGINAL DATASET ===")
    print(f"Full dataset: {X.shape}")
    print(f"Training dataset: {X_train.shape}")
    print(f"Testing dataset: {X_test.shape}")

    results = []

    for version, config in CONFIGS.items():
        train, test, preprocessing = prepare_data(X_train, X_test, version)

        pca = preprocessing["pca"]

        explained_variance = pca.explained_variance_ratio_.sum() if pca is not None else None

        results.append(
            {
                "version": version,
                "feature_set": config["features"],
                "scaling": config["scaling"] or "none",
                "log": config.get("log", False),
                "engineering": config.get("engineering", False),
                "pca": config.get("pca", False),
                "train_rows": train.shape[0],
                "test_rows": test.shape[0],
                "output_features": train.shape[1],
                "explained_variance": explained_variance,
            }
        )

        print(f"{version}: train={train.shape}, test={test.shape}")

    # Save preprocessing summary
    output = ROOT / "results" / "tables"
    output.mkdir(parents=True, exist_ok=True)

    summary = pd.DataFrame(results)

    summary.to_csv(output / "preprocessing_summary.csv", index=False)

    print("\n=== PREPROCESSING SUMMARY ===")
    print(summary.to_string(index=False))

    print("\nPreprocessing completed.")


if __name__ == "__main__":
    main()
