"""Final H03 clustering evaluation and handoff (no classification).
Structured EM adapted from https://www.kaggle.com/code/ymatioun/tps22jul-custom-em.
"""

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.decomposition import PCA
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from hierarchical_em import ACTIVE, MEANS, NOISE, HierarchicalEM, transform
from preprocessing import (
    ALL_FEATURES,
    DATA_PATH,
    GROUP_A,
    GROUP_B,
    GROUP_C,
    GROUP_D,
    split_data,
)

ROOT = Path(__file__).resolve().parents[1]
SEED = 42


def heatmap(data, path, title, columns, rows):
    fig, ax = plt.subplots(figsize=(max(8, len(columns) * 0.42), max(4, len(rows) * 0.3)))
    sns.heatmap(data, xticklabels=columns, yticklabels=rows, cmap="vlag", center=0, ax=ax)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("threads must be positive")
    raw = pd.read_csv(DATA_PATH)
    if raw.id.isna().any() or not raw.id.is_unique:
        raise ValueError("Invalid IDs")
    if not np.isfinite(raw[ALL_FEATURES].to_numpy(float)).all():
        raise ValueError("Nonfinite input")
    train, test = split_data(raw[ALL_FEATURES].copy())
    assert train.index.intersection(test.index).empty and len(train) + len(test) == len(raw)
    out = ROOT / "results" / "final_hierarchical"
    dest = ROOT / "data" / "processed" / "hierarchical"
    models = ROOT / "models"
    for folder in (out, dest, models):
        folder.mkdir(parents=True, exist_ok=True)
    b, d = transform(train)
    metrics = []
    sizes = []
    profiles = []
    associations = []
    agreements = []
    covariances = []
    with threadpool_limits(limits=args.threads):
        model = HierarchicalEM("H03", max_iter=100, tol=1e-6).fit(b, d)
        if not model.converged_:
            raise RuntimeError("H03 did not converge; inspect before exporting labels")
        scaler = StandardScaler().fit(np.column_stack((b, d)))
        pca = PCA(n_components=2).fit(scaler.transform(np.column_stack((b, d))))
        for split, frame in [("train", train), ("test", test)]:
            bx, dx = transform(frame)
            x = np.column_stack((bx, dx))
            common = scaler.transform(x)
            p = model.predict_proba(bx, dx)
            gp = p.reshape(-1, 7, 6).sum(axis=2)
            component = p.argmax(axis=1)
            group = gp.argmax(axis=1)
            confidence = gp.max(axis=1)
            within = group * 6 + p.reshape(-1, 7, 6)[np.arange(len(group)), group].argmax(axis=1)
            if len(np.unique(group)) != 7 or len(np.unique(component)) != 42:
                raise RuntimeError("Empty group/component")
            ix = np.random.default_rng(SEED).choice(
                len(frame), min(3000, len(frame)), replace=False
            )
            row = {
                "split": split,
                "rows": len(frame),
                "iterations": model.n_iter_,
                "converged": model.converged_,
                "mean_log_likelihood": model.score(bx, dx),
                "mean_group_confidence": confidence.mean(),
                "confidence_ge_90": (confidence >= 0.9).mean(),
                "mean_component_confidence": p.max(axis=1).mean(),
                "group_rule_disagreement": (group != component // 6).mean(),
                "groups_present": len(np.unique(group)),
                "components_present": len(np.unique(component)),
                "geometry_sample_size": len(ix),
            }
            for name, space in [("transformed", x), ("common_standardized", common)]:
                row.update(
                    {
                        name + "_silhouette": silhouette_score(space[ix], group[ix]),
                        name + "_davies_bouldin": davies_bouldin_score(space[ix], group[ix]),
                        name + "_calinski_harabasz": calinski_harabasz_score(space[ix], group[ix]),
                    }
                )
            metrics.append(row)
            ids = raw.loc[frame.index, "id"].to_numpy()
            exported = frame.copy()
            exported.insert(0, "id", ids)
            exported["target"] = group
            exported.to_csv(dest / f"{split}_labeled.csv", index=False)
            diagnostic = pd.DataFrame(
                {
                    "id": ids,
                    "group": group,
                    "component_map": component,
                    "component_within_group": within,
                    "group_confidence": confidence,
                }
            )
            for g in range(7):
                diagnostic[f"prob_group_{g}"] = gp[:, g]
            diagnostic.to_csv(out / f"{split}_assignments.csv", index=False)
            for level, labels, count in [
                ("group", group, 7),
                ("component_map", component, 42),
                ("component_within_group", within, 42),
            ]:
                for k, n in enumerate(np.bincount(labels, minlength=count)):
                    sizes.append(
                        {
                            "split": split,
                            "level": level,
                            "cluster": k,
                            "count": int(n),
                            "fraction": n / len(frame),
                        }
                    )
            for g in range(7):
                subset = frame.iloc[np.flatnonzero(group == g)]
                for feature in ALL_FEATURES:
                    v = subset[feature]
                    profiles.append(
                        {
                            "split": split,
                            "group": g,
                            "feature": feature,
                            "mean": v.mean(),
                            "std": v.std(),
                            "median": v.median(),
                            "q1": v.quantile(0.25),
                            "q3": v.quantile(0.75),
                        }
                    )
            values = frame.to_numpy(float)
            mean = values.mean(axis=0)
            total = ((values - mean) ** 2).sum(axis=0)
            between = sum(
                (group == g).sum() * (values[group == g].mean(axis=0) - mean) ** 2 for g in range(7)
            )
            for feature, value in zip(
                ALL_FEATURES,
                np.divide(between, total, out=np.zeros_like(total), where=total > 0),
            ):
                associations.append({"split": split, "feature": feature, "eta_squared": value})
            baseline = ROOT / "results" / "final_clustering" / f"{split}_assignments.csv"
            if baseline.exists():
                previous = pd.read_csv(baseline)
                joined = diagnostic.merge(previous, on="id", validate="one_to_one")
                if len(joined) != len(frame) or len(previous) != len(frame):
                    raise ValueError("Binary baseline IDs differ")
                for name in ["gmm_cluster", "kmeans_cluster"]:
                    agreements.append(
                        {
                            "split": split,
                            "baseline": name,
                            "ari": adjusted_rand_score(joined[name], joined.group),
                        }
                    )
                    tab = pd.crosstab(joined.group, joined[name]).reindex(
                        index=range(7), columns=range(2), fill_value=0
                    )
                    tab.to_csv(out / f"{split}_{name}_contingency.csv")
            else:
                print(f"Warning: {baseline} missing; skipping binary comparison")
            if split == "train":
                points = pca.transform(common[ix])
                fig, ax = plt.subplots(figsize=(8, 6))
                for g in range(7):
                    mask = group[ix] == g
                    ax.scatter(*points[mask].T, s=7, alpha=0.45, label=str(g))
                ax.set(
                    xlabel="PC1",
                    ylabel="PC2",
                    title="H03 groups: standardized transformed B+D",
                )
                ax.legend(title="Group")
                fig.tight_layout()
                fig.savefig(out / "group_pca.png", dpi=160)
                plt.close(fig)
                fig, ax = plt.subplots(figsize=(9, 6))
                sc = ax.scatter(
                    *points.T,
                    c=within[ix],
                    cmap="turbo",
                    s=8,
                    alpha=0.55,
                    vmin=0,
                    vmax=41,
                )
                fig.colorbar(sc, ax=ax, label="Component within predicted group")
                ax.set(xlabel="PC1", ylabel="PC2", title="42 subclusters: PCA projection")
                fig.tight_layout()
                fig.savefig(out / "component_pca.png", dpi=160)
                plt.close(fig)
                fig, ax = plt.subplots(figsize=(7, 4))
                ax.hist(confidence, bins=np.linspace(1 / 7, 1, 45))
                ax.set(
                    xlabel="Maximum group posterior probability",
                    ylabel="Count",
                    title="Training assignment confidence",
                )
                fig.tight_layout()
                fig.savefig(out / "confidence.png", dpi=160)
                plt.close(fig)
                standardized = (frame - frame.mean()) / frame.std(ddof=0).replace(0, 1)
                heatmap(
                    standardized.groupby(group).mean(),
                    out / "group_profiles.png",
                    "Standardized original feature means",
                    ALL_FEATURES,
                    range(7),
                )
        for g in range(7):
            for k in range(g * 6, g * 6 + 6):
                cov = np.zeros((14, 14))
                cov[:7, :7] = model.b_covs_[g]
                active = 7 + ACTIVE[g]
                noise = 7 + NOISE[g]
                cov[np.ix_(active, active)] = model.d_covs_[k]
                cov[np.ix_(noise, noise)] = np.eye(2)
                for i in range(14):
                    for j in range(14):
                        covariances.append(
                            {
                                "group": g,
                                "component": k,
                                "feature_a": (GROUP_B + GROUP_D)[i],
                                "feature_b": (GROUP_B + GROUP_D)[j],
                                "covariance": cov[i, j],
                            }
                        )
                if k % 6 == 0:
                    heatmap(
                        cov,
                        out / f"covariance_group_{g}.png",
                        f"Fitted covariance: group {g}, component {k}",
                        GROUP_B + GROUP_D,
                        GROUP_B + GROUP_D,
                    )
    for name, rows in [
        ("final_metrics", metrics),
        ("cluster_sizes", sizes),
        ("cluster_profiles", profiles),
        ("feature_association", associations),
        ("model_agreement", agreements),
        ("component_covariances", covariances),
    ]:
        if rows:
            pd.DataFrame(rows).to_csv(out / f"{name}.csv", index=False)
    pd.DataFrame(model.history_, columns=["iteration", "log_likelihood", "objective"]).to_csv(
        out / "history.csv", index=False
    )
    size = pd.DataFrame(sizes)
    table = size[size.level == "group"].pivot(index="cluster", columns="split", values="fraction")
    table.plot.bar(figsize=(8, 4))
    plt.ylabel("Fraction")
    plt.title("Final group proportions")
    plt.tight_layout()
    plt.savefig(out / "group_sizes.png", dpi=160)
    plt.close()
    a = pd.DataFrame(associations)
    a = a[a.split == "train"].sort_values("eta_squared")
    fig, ax = plt.subplots(figsize=(7, 8))
    ax.barh(a.feature, a.eta_squared)
    ax.set(xlabel="Eta squared", title="Training feature association with pseudo-labels")
    fig.tight_layout()
    fig.savefig(out / "feature_association.png", dpi=160)
    plt.close(fig)
    joblib.dump(
        {
            "model": model,
            "decision_rule": "sum_component_posteriors",
            "power": 0.47,
            "noise_pairs": NOISE,
            "continuous_means": MEANS,
            "features": GROUP_B + GROUP_D,
        },
        models / "final_hierarchical_h03.joblib",
    )
    meta = {
        "target": "target",
        "target_source": "H03 structured soft EM, 42 components, 7 groups",
        "label_definition": "argmax of summed six component posteriors per group; IDs 0–6 follow published template order",
        "train_rows": len(train),
        "test_rows": len(test),
        "split_seed": SEED,
        "excluded_predictors": ["id", "target"],
        "predictor_sets": {
            "P01": ALL_FEATURES,
            "P02": GROUP_B + GROUP_D,
            "P03": GROUP_B,
            "P04": [f for f in GROUP_B if f != "f_09"],
            "P05": GROUP_D,
            "P06": GROUP_A + GROUP_C,
        },
        "dataset_sha256": hashlib.sha256(DATA_PATH.read_bytes()).hexdigest(),
        "source": "https://www.kaggle.com/code/ymatioun/tps22jul-custom-em",
        "note": "Pseudo-labels, not ground truth. Fixed teacher fitted on full training split. No confidence filtering. Test previously examined for binary clustering; do not tune classifiers on test. P04 excludes f_09 as a legacy ablation, not an established dominant multiclass feature.",
    }
    (dest / "label_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(pd.DataFrame(metrics).to_string(index=False))
    print(table.to_string())
    print("Datasets:", dest)
    print("Diagnostics:", out)


if __name__ == "__main__":
    main()
