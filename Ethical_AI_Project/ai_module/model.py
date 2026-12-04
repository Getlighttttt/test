"""Loading participant 1's model and computing SHAP explanations.

The saved artifact is {"model": Pipeline(preprocessor, RandomForest), "threshold": 0.4}.
SHAP's TreeExplainer works on the Random Forest itself, so the input is first
transformed by the pipeline's preprocessor (one-hot Type + scaled numbers).
For a Random Forest the SHAP values are in probability units: base value +
sum of SHAP values = predicted failure probability. One-hot columns of Type
are summed back into one 'Type' contribution, so users see the 6 original inputs."""
from __future__ import annotations

import threading
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from ai_module import config


class FailureModel:
    def __init__(self, path: str | Path = config.MODEL_PATH):
        artifact = joblib.load(path)
        self.pipeline = artifact["model"]
        self.threshold = float(artifact.get("threshold", config.MODEL_THRESHOLD))
        self.preprocessor = self.pipeline.named_steps["preprocessor"]
        self.classifier = self.pipeline.named_steps["classifier"]
        self.explainer = shap.TreeExplainer(self.classifier)
        self.base_value = float(np.ravel(self.explainer.expected_value)[1])
        self._transformed_names = list(self.preprocessor.get_feature_names_out())
        self._lock = threading.Lock()

    # ------------------------------------------------------------ helpers
    @staticmethod
    def to_frame(records: list[dict] | pd.DataFrame) -> pd.DataFrame:
        df = records.copy() if isinstance(records, pd.DataFrame) else pd.DataFrame(records)
        missing = [f for f in config.FEATURES if f not in df.columns]
        if missing:
            raise ValueError(f"Missing input features: {missing}")
        df = df[config.FEATURES].copy()
        df["Type"] = df["Type"].astype(str).str.upper().str.strip()
        bad = set(df["Type"]) - {"L", "M", "H"}
        if bad:
            raise ValueError(f"Unknown machine Type {bad}; allowed L, M, H")
        return df

    def _original_name(self, transformed: str) -> str:
        # 'numerical__Torque [Nm]' -> 'Torque [Nm]';  'categorical__Type_L' -> 'Type'
        name = transformed.split("__", 1)[1]
        return "Type" if name.startswith("Type_") else name

    # ------------------------------------------------------------ API
    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        with self._lock:
            return self.pipeline.predict_proba(X)[:, 1]

    def shap_values(self, X: pd.DataFrame) -> pd.DataFrame:
        """SHAP values of the failure class, one column per ORIGINAL feature."""
        with self._lock:
            Z = self.preprocessor.transform(X)
            sv = np.asarray(self.explainer.shap_values(Z))
        sv = sv[..., 1] if sv.ndim == 3 else sv          # (n, features) for class 1
        out = pd.DataFrame(0.0, index=X.index, columns=config.FEATURES)
        for j, tname in enumerate(self._transformed_names):
            out[self._original_name(tname)] += sv[:, j]
        return out
