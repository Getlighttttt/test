"""Classification experiments on the training split only: attribute relevance, predictor-set
screening and hyperparameter optimization with stratified k-fold cross-validation.
The test split is not read here; final evaluation is in classification_evaluation.py.
"""

import argparse
import json
import sys
import time

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.feature_selection import f_classif, mutual_info_classif
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV, StratifiedKFold, cross_validate

from classification_common import (
    LABELS,
    N_ITER,
    REFERENCE,
    RESULTS,
    ROOT,
    SEED,
    TARGET,
    TUNED,
    build,
    load_split,
    predictor_sets,
    search_space,
)

SCORING = {
    "accuracy": "accuracy",
    "balanced_accuracy": "balanced_accuracy",
    "f1_macro": "f1_macro",
    "roc_auc_ovr": "roc_auc_ovr",
}
GROUPS = {"A": range(0, 7), "B": range(7, 14), "C": range(14, 22), "D": range(22, 29)}


def group_of(feature):
    i = int(feature[2:])
    return next(g for g, r in GROUPS.items() if i in r)


def relevance(train, features, out):
    """Quantitative relevance of every attribute to the target (train split only)."""

    x, y = train[features].to_numpy(float), train[TARGET].to_numpy()
    discrete = np.array([group_of(f) == "B" for f in features])
    mi = mutual_info_classif(x, y, discrete_features=discrete, random_state=SEED)
    f_stat, p_val = f_classif(x, y)
    table = pd.DataFrame(
        {"feature": features, "group": [group_of(f) for f in features],
         "mutual_information": mi, "anova_f": f_stat, "anova_p": p_val}
    ).sort_values("mutual_information", ascending=False)
    table.to_csv(out / "attribute_relevance.csv", index=False)
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.barplot(table, x="mutual_information", y="feature", hue="group", dodge=False, ax=ax)
    ax.set_title("Vzájomná informácia atribútu a cieľa (trénovacia množina)")
    ax.set_xlabel("Mutual information [nat]")
    fig.tight_layout()
    fig.savefig(out / "attribute_relevance.png", dpi=160)
    plt.close(fig)
    corr = train[features].corr(method="spearman")
    pairs = (
        corr.where(np.triu(np.ones(corr.shape, bool), 1)).stack().rename("spearman")
        .reset_index().rename(columns={"level_0": "a", "level_1": "b"})
    )
    pairs.reindex(pairs.spearman.abs().sort_values(ascending=False).index).head(20).to_csv(
        out / "top_attribute_correlations.csv", index=False
    )
    return table


def screening(train, sets, cv, workers, out):
    """Default-parameter models on each predictor set to select the input attributes."""

    rows = []
    y = train[TARGET].to_numpy()
    for name, features in sets.items():
        x = train[features]
        for method in ["tree", "qda", "hgb"]:
            start = time.perf_counter()
            pipe = build(method, features)
            if method == "tree":
                pipe.set_params(model__max_depth=10)
            res = cross_validate(pipe, x, y, cv=cv, scoring=SCORING, n_jobs=workers)
            row = {"predictor_set": name, "n_features": len(features), "method": method,
                   "seconds": time.perf_counter() - start}
            for metric in SCORING:
                row[f"cv_{metric}_mean"] = res[f"test_{metric}"].mean()
                row[f"cv_{metric}_std"] = res[f"test_{metric}"].std()
            rows.append(row)
            print(f"screen {name} {method}: {row['cv_accuracy_mean']:.4f}", flush=True)
    table = pd.DataFrame(rows)
    table.to_csv(out / "predictor_set_screening.csv", index=False)
    pivot = table.pivot(index="predictor_set", columns="method", values="cv_accuracy_mean")
    fig, ax = plt.subplots(figsize=(7, 4))
    sns.heatmap(pivot, annot=True, fmt=".3f", cmap="Blues", ax=ax)
    ax.set_title("Presnosť 5-fold CV podľa množiny prediktorov")
    fig.tight_layout()
    fig.savefig(out / "predictor_set_screening.png", dpi=160)
    plt.close(fig)
    return table


def readable(value):
    if isinstance(value, str):
        return value
    if hasattr(value, "transformers"):
        return "power_b"
    return str(value)


def tune(train, features, method, cv, workers, n_iter_scale, out):
    x, y = train[features], train[TARGET].to_numpy()
    pipe = build(method, features)
    space = search_space(method, features)
    n_iter = N_ITER.get(method)
    # k-NN train-fold scores need a full neighbour search over the training folds; skipped to save time
    train_score = method != "knn"
    common = dict(scoring=SCORING, refit="accuracy", cv=cv, n_jobs=workers,
                  return_train_score=train_score, error_score="raise")
    if n_iter:
        search = RandomizedSearchCV(pipe, space, n_iter=max(2, int(n_iter * n_iter_scale)),
                                    random_state=SEED, **common)
    else:
        search = GridSearchCV(pipe, space, **common)
    start = time.perf_counter()
    search.fit(x, y)
    seconds = time.perf_counter() - start
    res = pd.DataFrame(search.cv_results_)
    params = [c for c in res.columns if c.startswith("param_")]
    keep = params + ["mean_fit_time", "mean_score_time"]
    for metric in SCORING:
        keep += [f"mean_test_{metric}", f"std_test_{metric}"]
        keep += [f"mean_train_{metric}"] if train_score else []
    keep.append("rank_test_accuracy")
    res = res[keep].copy()
    for c in params:
        res[c] = res[c].map(readable)
    res.insert(0, "method", method)
    res.sort_values("rank_test_accuracy").to_csv(out / f"tuning_{method}.csv", index=False)
    best = {k: readable(v) if k == "transform" else v for k, v in search.best_params_.items()}
    i = search.best_index_
    summary = {
        "method": method,
        "configurations": len(res),
        "folds": cv.get_n_splits(),
        "search_seconds": seconds,
        "best_params": {k: list(v) if isinstance(v, tuple) else v for k, v in best.items()},
        "cv_accuracy": search.cv_results_["mean_test_accuracy"][i],
        "cv_accuracy_std": search.cv_results_["std_test_accuracy"][i],
        "cv_train_accuracy": search.cv_results_["mean_train_accuracy"][i] if train_score else None,
        "cv_balanced_accuracy": search.cv_results_["mean_test_balanced_accuracy"][i],
        "cv_f1_macro": search.cv_results_["mean_test_f1_macro"][i],
        "cv_roc_auc_ovr": search.cv_results_["mean_test_roc_auc_ovr"][i],
    }
    print(f"tune {method}: {summary['cv_accuracy']:.4f} {best} ({seconds:.0f}s)", flush=True)
    return summary, res


def tree_curve(res, out):
    """Validation curve of the decision tree: train vs CV accuracy per depth (overfitting)."""

    r = res.copy()
    r["depth"] = r["param_model__max_depth"].replace({"None": "bez limitu"})
    r = r.loc[r.groupby("depth")["mean_test_accuracy"].idxmax()]
    order = [str(d) for d in [4, 6, 8, 10, 12, 15, 20]] + ["bez limitu"]
    r["depth"] = pd.Categorical(r["depth"].astype(str), order, ordered=True)
    r = r.sort_values("depth")
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(r["depth"].astype(str), r["mean_train_accuracy"], marker="o", label="trénovacie foldy")
    ax.plot(r["depth"].astype(str), r["mean_test_accuracy"], marker="o", label="validačné foldy")
    ax.set_xlabel("max_depth (najlepší min_samples_leaf a kritérium)")
    ax.set_ylabel("Presnosť")
    ax.set_title("Rozhodovací strom – vplyv hĺbky na presnosť")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "tree_depth_curve.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--predictors", default="P02", help="predictor set used for tuning")
    parser.add_argument("--methods", nargs="+", default=REFERENCE + TUNED)
    parser.add_argument("--skip-screening", action="store_true")
    parser.add_argument("--smoke", action="store_true", help="small subsample, separate outputs")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = RESULTS if not args.smoke else ROOT / "results" / "classification_smoke"
    out = out / "tuning"
    out.mkdir(parents=True, exist_ok=True)
    train = load_split("train")
    folds, scale = args.folds, 1.0
    if args.smoke:
        train = train.sample(5000, random_state=SEED)
        folds, scale = 3, 0.2
    cv = StratifiedKFold(folds, shuffle=True, random_state=SEED)
    sets = predictor_sets()
    features = sets[args.predictors]
    if not args.skip_screening:
        relevance(train, sets["P01"], out)
        screening(train, sets, cv, args.workers, out)
    summary_path = out / "best_params.json"
    for method in args.methods:
        summary, res = tune(train, features, method, cv, args.workers, scale, out)
        summary["predictor_set"] = args.predictors
        # re-read before writing so that parallel runs of different methods do not overwrite each other
        summaries = json.loads(summary_path.read_text()) if summary_path.exists() else {}
        summaries[method] = summary
        summary_path.write_text(json.dumps(summaries, indent=2, ensure_ascii=False))
        if method == "tree":
            tree_curve(res, out)
    summaries = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    table = pd.DataFrame(
        [{"method": m, "label": LABELS[m], **{k: v for k, v in s.items() if k != "best_params"},
          "best_params": json.dumps(s["best_params"])} for m, s in summaries.items()]
    ).sort_values("cv_accuracy", ascending=False)
    table.to_csv(out / "tuning_summary.csv", index=False)
    print(table[["method", "cv_accuracy", "cv_train_accuracy", "search_seconds"]])


if __name__ == "__main__":
    main()
