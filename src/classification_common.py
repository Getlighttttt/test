"""Shared definitions for the classification part (prediction of the H03 pseudo-label)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "processed" / "hierarchical"
RESULTS = ROOT / "results" / "classification"
MODELS = ROOT / "models"

SEED = 42
TARGET = "target"
CLASSES = list(range(7))
GROUP_B = [f"f_{i:02d}" for i in range(7, 14)]
POWER = 0.47


def load_split(split):
    frame = pd.read_csv(DATA_DIR / f"{split}_labeled.csv")
    if frame.isna().any().any():
        raise ValueError(f"Missing values in {split}")
    if sorted(frame[TARGET].unique()) != CLASSES:
        raise ValueError(f"Unexpected classes in {split}")
    return frame


def predictor_sets():
    meta = json.loads((DATA_DIR / "label_metadata.json").read_text(encoding="utf-8"))
    return meta["predictor_sets"]


def power_b(x):
    """Box-Cox-like power transform of non-negative counts used by the teacher model."""

    return np.expm1(POWER * np.log1p(np.asarray(x, dtype=float))) / POWER


def b_transformer(features):
    """Power transform of group B columns that are present; other columns pass through."""

    b = [i for i, f in enumerate(features) if f in GROUP_B]
    if not b:
        return "passthrough"
    return ColumnTransformer(
        [("power_b", FunctionTransformer(power_b, feature_names_out="one-to-one"), b)],
        remainder="passthrough",
        verbose_feature_names_out=False,
    )


def build(method, features):
    """Pipeline for a method. Steps not needed by a method are 'passthrough'."""

    transform = b_transformer(features)
    scaler = StandardScaler()
    if method == "dummy":
        return Pipeline([("transform", "passthrough"), ("scale", "passthrough"),
                         ("model", DummyClassifier(strategy="prior"))])
    if method == "logreg":
        model = LogisticRegression(max_iter=3000)
    elif method == "qda":
        model, scaler = QuadraticDiscriminantAnalysis(), "passthrough"
    elif method == "tree":
        model, transform, scaler = DecisionTreeClassifier(random_state=SEED), "passthrough", "passthrough"
    elif method == "knn":
        model = KNeighborsClassifier(algorithm="brute")  # KD-tree is ~30x slower in 14 dims
    elif method == "hgb":
        model = HistGradientBoostingClassifier(
            max_iter=1000, early_stopping=True, validation_fraction=0.1,
            n_iter_no_change=20, random_state=SEED,
        )
        transform, scaler = "passthrough", "passthrough"
    elif method == "mlp":
        model = MLPClassifier(
            max_iter=200, early_stopping=True, validation_fraction=0.1,
            n_iter_no_change=15, random_state=SEED,
        )
    else:
        raise ValueError(method)
    return Pipeline([("transform", transform), ("scale", scaler), ("model", model)])


# Searched hyperparameters. The B power transform is a tuned preprocessing option for methods
# that depend on distances or distributions; trees are invariant to monotone transforms.
def search_space(method, features):
    t = b_transformer(features)
    options = [t, "passthrough"] if t != "passthrough" else ["passthrough"]
    spaces = {
        "dummy": {},
        "logreg": {"transform": options, "model__C": [0.01, 0.1, 1.0, 10.0]},
        "qda": {"transform": options, "model__reg_param": [0.0, 0.001, 0.01, 0.05, 0.1, 0.2, 0.3]},
        "tree": {
            "model__criterion": ["gini", "entropy"],
            "model__max_depth": [4, 6, 8, 10, 12, 15, 20, None],
            "model__min_samples_leaf": [1, 5, 20, 50, 100],
        },
        "knn": {
            "transform": options,
            "model__n_neighbors": [5, 15, 25, 51, 101],
            "model__weights": ["uniform", "distance"],
        },
        "hgb": {
            "model__learning_rate": [0.03, 0.06, 0.1, 0.2],
            "model__max_leaf_nodes": [15, 31, 63],
            "model__min_samples_leaf": [20, 50, 100],
            "model__l2_regularization": [0.0, 1.0],
        },
        "mlp": {
            "transform": options,
            "model__hidden_layer_sizes": [(64,), (128, 64), (256, 128), (128, 128, 64)],
            "model__alpha": [1e-4, 1e-3, 1e-2],
            "model__learning_rate_init": [1e-3, 3e-3],
            "model__batch_size": [256],
        },
    }
    return spaces[method]


# Number of sampled configurations; None = exhaustive grid.
N_ITER = {"hgb": 24, "mlp": 24}

LABELS = {
    "dummy": "Majoritný (referencia)",
    "logreg": "Logistická regresia",
    "qda": "QDA",
    "tree": "Rozhodovací strom",
    "knn": "k-NN",
    "hgb": "Gradient boosting (HGB)",
    "mlp": "Neurónová sieť (MLP)",
}
TUNED = ["tree", "knn", "hgb", "mlp"]
REFERENCE = ["dummy", "logreg", "qda"]
