"""Structured Gaussian mixtures adapted from Yuri Matioun's TPS July 2022 approach.
Source: https://www.kaggle.com/code/ymatioun/tps22jul-custom-em
The fixed templates and noise pairs below are from that solution, not learned here.
"""

import numpy as np
from scipy.special import logsumexp

NOISE = np.array([[0, 1], [3, 4], [0, 5], [1, 5], [2, 5], [4, 5], [4, 6]])
ACTIVE = [np.setdiff1d(np.arange(7), p) for p in NOISE]
MEANS = np.array(
    [
        [1, -1, -1, -1, -1],
        [1, -1, 1, 1, -1],
        [-1, -1, 1, 1, 1],
        [1, 1, -1, 1, -1],
        [-1, 1, 1, -1, -1],
        [-1, 1, 1, 1, 1],
        [1, -1, 1, -1, -1],
        [-1, 1, -1, 1, 1],
        [1, 1, -1, 1, -1],
        [-1, -1, 1, -1, -1],
        [1, -1, -1, -1, -1],
        [-1, 1, 1, -1, 1],
        [-1, 1, 1, -1, 1],
        [-1, 1, 1, 1, -1],
        [-1, 1, 1, -1, -1],
        [-1, -1, 1, -1, -1],
        [-1, -1, 1, -1, 1],
        [-1, 1, -1, 1, -1],
        [-1, -1, -1, 1, 1],
        [1, 1, -1, 1, -1],
        [1, -1, 1, 1, -1],
        [1, 1, 1, 1, 1],
        [-1, 1, 1, -1, -1],
        [-1, 1, -1, -1, -1],
        [-1, -1, -1, -1, 1],
        [-1, -1, -1, -1, -1],
        [1, -1, -1, -1, 1],
        [-1, -1, 1, -1, -1],
        [-1, 1, -1, 1, -1],
        [-1, 1, -1, -1, 1],
        [-1, 1, -1, -1, -1],
        [1, 1, 1, 1, 1],
        [-1, -1, 1, 1, -1],
        [1, 1, 1, -1, -1],
        [-1, -1, -1, -1, -1],
        [1, -1, -1, -1, 1],
        [1, 1, 1, -1, 1],
        [1, -1, 1, -1, 1],
        [-1, 1, -1, -1, 1],
        [1, -1, 1, 1, 1],
        [-1, -1, -1, 1, 1],
        [1, 1, 1, -1, -1],
    ],
    dtype=float,
)


def transform(frame):
    b = frame[[f"f_{i:02d}" for i in range(7, 14)]].to_numpy(float)
    d = frame[[f"f_{i:02d}" for i in range(22, 29)]].to_numpy(float)
    return np.expm1(0.47 * np.log1p(b)) / 0.47, d


def log_gaussian(x, mean, cov):
    chol = np.linalg.cholesky(cov)
    inv = np.linalg.solve(chol, np.eye(len(mean)))
    z = (x - mean) @ inv.T
    return -0.5 * (
        np.sum(z * z, axis=1) + 2 * np.log(np.diag(chol)).sum() + len(mean) * np.log(2 * np.pi)
    )


class HierarchicalEM:
    def __init__(self, mode="H02", max_iter=100, tol=1e-6):
        if mode not in ("H01", "H02", "H03"):
            raise ValueError(mode)
        self.mode = mode
        self.max_iter = max_iter
        self.tol = tol

    def _cov(self, cov, integer=False):
        cov = (cov + cov.T) / 2
        if integer and self.mode != "H03":
            cov[np.abs(cov) < 0.01] = 0
        if self.mode != "H01":
            eig, vec = np.linalg.eigh(cov)
            cov = (vec * np.maximum(eig, 1e-5)) @ vec.T
        return cov

    def component_log_joint(self, b, d):
        out = np.empty((len(b), 42))
        for g in range(7):
            base = log_gaussian(b, self.b_means_[g], self.b_covs_[g])
            base += log_gaussian(d[:, NOISE[g]], np.zeros(2), np.eye(2))
            x = d[:, ACTIVE[g]]
            for k in range(g * 6, g * 6 + 6):
                out[:, k] = base + log_gaussian(x, MEANS[k], self.d_covs_[k])
        return out - np.log(42)

    def predict_proba(self, b, d):
        z = self.component_log_joint(b, d)
        return np.exp(z - logsumexp(z, axis=1, keepdims=True))

    def predict(self, b, d):
        return self.component_log_joint(b, d).argmax(axis=1) // 6

    def score(self, b, d):
        return float(logsumexp(self.component_log_joint(b, d), axis=1).mean())

    def fit(self, b, d):
        self.b_means_ = np.full((7, 7), 3.33)
        self.b_covs_ = np.repeat(np.eye(7)[None], 7, axis=0)
        self.d_covs_ = np.repeat(np.eye(5)[None], 42, axis=0)
        self.history_ = []
        self.converged_ = False
        prev = None
        last_labels = None
        for iteration in range(self.max_iter):
            z = self.component_log_joint(b, d)
            labels = z.argmax(axis=1)
            ll = float(logsumexp(z, axis=1).mean())
            objective = ll if self.mode == "H03" else float(z.max(axis=1).mean())
            self.history_.append((iteration, ll, objective))
            if self.mode != "H01" and prev is not None:
                if (self.mode == "H03" and abs(objective - prev) < self.tol) or (
                    self.mode == "H02" and np.array_equal(labels, last_labels)
                ):
                    self.converged_ = True
                    break
            prev, last_labels = objective, labels.copy()
            if self.mode == "H03":
                r = np.exp(z - logsumexp(z, axis=1, keepdims=True))
            else:
                r = np.eye(42)[labels]
            rg = r.reshape(-1, 7, 6).sum(axis=2)
            for g in range(7):
                w = rg[:, g]
                total = w.sum()
                if total < 1e-8:
                    if self.mode == "H01":
                        raise ValueError("Empty group")
                    continue
                mu = w @ b / total
                x = b - mu
                self.b_means_[g] = mu
                self.b_covs_[g] = self._cov((x * w[:, None]).T @ x / total, True)
                for k in range(g * 6, g * 6 + 6):
                    w = r[:, k]
                    total = w.sum()
                    if total < 1e-8:
                        if self.mode == "H01":
                            raise ValueError("Empty component")
                        continue
                    x = d[:, ACTIVE[g]] - MEANS[k]
                    self.d_covs_[k] = self._cov((x * w[:, None]).T @ x / total)
        self.n_iter_ = iteration + 1
        return self

    def predict_group_proba(self, b, d):
        probabilities = self.predict_proba(b, d)
        return probabilities.reshape(-1, 7, 6).sum(axis=2)

    def predict_group(self, b, d):
        return self.predict_group_proba(b, d).argmax(axis=1)
