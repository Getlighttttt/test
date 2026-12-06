"""Final evaluation of the tuned classifiers: refit on the whole training split with the
parameters chosen by cross-validation, then evaluate once on the training and testing splits.
"""

import argparse
import json
import sys
import time

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import binomtest
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score,
    auc,
    balanced_accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.preprocessing import label_binarize
from sklearn.tree import export_text, plot_tree

from classification_common import (
    CLASSES,
    LABELS,
    MODELS,
    RESULTS,
    ROOT,
    SEED,
    TARGET,
    b_transformer,
    build,
    load_split,
    predictor_sets,
)


def specificity(cm):
    """Per-class specificity TN / (TN + FP) of a multiclass confusion matrix (one-vs-rest)."""

    total = cm.sum()
    tp = np.diag(cm)
    fp = cm.sum(axis=0) - tp
    fn = cm.sum(axis=1) - tp
    tn = total - tp - fp - fn
    return tn / (tn + fp)


def metrics(y, pred, proba):
    cm = confusion_matrix(y, pred, labels=CLASSES)
    return {
        "accuracy": accuracy_score(y, pred),
        "balanced_accuracy": balanced_accuracy_score(y, pred),
        "precision_macro": precision_score(y, pred, average="macro", zero_division=0),
        "sensitivity_macro": recall_score(y, pred, average="macro"),
        "specificity_macro": specificity(cm).mean(),
        "f1_macro": f1_score(y, pred, average="macro"),
        "kappa": cohen_kappa_score(y, pred),
        "roc_auc_ovr_macro": roc_auc_score(y, proba, multi_class="ovr", average="macro"),
        "log_loss": log_loss(y, proba, labels=CLASSES),
        "errors_per_10k": (1 - accuracy_score(y, pred)) * 10_000,
    }


def per_class(y, pred, proba):
    cm = confusion_matrix(y, pred, labels=CLASSES)
    yb = label_binarize(y, classes=CLASSES)
    return pd.DataFrame(
        {
            "class": CLASSES,
            "support": cm.sum(axis=1),
            "sensitivity": recall_score(y, pred, average=None, labels=CLASSES),
            "specificity": specificity(cm),
            "precision": precision_score(y, pred, average=None, labels=CLASSES, zero_division=0),
            "f1": f1_score(y, pred, average=None, labels=CLASSES),
            "auc_ovr": [roc_auc_score(yb[:, c], proba[:, c]) for c in CLASSES],
        }
    )


def plot_confusions(cms, out, split):
    n = len(cms)
    cols = 4 if n > 4 else n
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(4.2 * cols, 3.9 * rows))
    for ax, (method, cm) in zip(np.ravel(axes), cms.items(), strict=False):
        norm = cm / cm.sum(axis=1, keepdims=True)
        sns.heatmap(norm, annot=True, fmt=".2f", cmap="Blues", vmin=0, vmax=1, cbar=False,
                    ax=ax, annot_kws={"size": 7})
        ax.set_title(LABELS[method], fontsize=10)
        ax.set_xlabel("Predikovaná trieda")
        ax.set_ylabel("Skutočná trieda (target)")
    for ax in np.ravel(axes)[n:]:
        ax.axis("off")
    fig.suptitle(f"Normované kontingenčné tabuľky ({split}) – podiel z riadku = senzitivita")
    fig.tight_layout()
    fig.savefig(out / f"confusion_matrices_{split}.png", dpi=150)
    plt.close(fig)


def plot_confusion_counts(cm, method, out):
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", ax=ax)
    ax.set_title(f"{LABELS[method]} – kontingenčná tabuľka (test, počty)")
    ax.set_xlabel("Predikovaná trieda")
    ax.set_ylabel("Skutočná trieda (target)")
    fig.tight_layout()
    fig.savefig(out / f"confusion_counts_test_{method}.png", dpi=160)
    plt.close(fig)


def plot_roc(y, probas, best, out):
    yb = label_binarize(y, classes=CLASSES)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    ax = axes[0]
    grid = np.linspace(0, 1, 501)
    for method, proba in probas.items():
        tprs = [np.interp(grid, *roc_curve(yb[:, c], proba[:, c])[:2]) for c in CLASSES]
        mean_tpr = np.mean(tprs, axis=0)
        mean_tpr[0] = 0
        ax.plot(grid, mean_tpr, label=f"{LABELS[method]} (AUC={auc(grid, mean_tpr):.3f})")
    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_title("Makro-priemerná ROC (one-vs-rest), test")
    ax.set_xlabel("1 − špecifickosť (FPR)")
    ax.set_ylabel("Senzitivita (TPR)")
    ax.legend(fontsize=8, loc="lower right")
    ax = axes[1]
    for c in CLASSES:
        fpr, tpr, _ = roc_curve(yb[:, c], probas[best][:, c])
        ax.plot(fpr, tpr, label=f"trieda {c} (AUC={auc(fpr, tpr):.3f})")
    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_title(f"ROC jednotlivých tried – {LABELS[best]}, test")
    ax.set_xlabel("1 − špecifickosť (FPR)")
    ax.set_ylabel("Senzitivita (TPR)")
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(out / "roc_curves_test.png", dpi=160)
    plt.close(fig)


def plot_train_test(summary, out):
    data = summary.melt(id_vars=["method", "split"], value_vars=["accuracy"], value_name="value")
    data["model"] = data["method"].map(LABELS)
    order = summary[summary.split == "test"].sort_values("accuracy").method.map(LABELS)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    sns.barplot(data, y="model", x="value", hue="split", order=order, ax=ax)
    for container in ax.containers:
        ax.bar_label(container, fmt="%.3f", fontsize=7, padding=2)
    ax.set_xlim(0, 1.08)
    ax.set_xlabel("Presnosť")
    ax.set_ylabel("")
    ax.set_title("Presnosť na trénovacej a testovacej množine")
    fig.tight_layout()
    fig.savefig(out / "train_test_accuracy.png", dpi=160)
    plt.close(fig)


def mcnemar(y, a, b):
    """Exact McNemar test on discordant pairs of two classifiers."""

    only_a = int(((a == y) & (b != y)).sum())
    only_b = int(((a != y) & (b == y)).sum())
    p = binomtest(only_a, only_a + only_b, 0.5).pvalue if only_a + only_b else 1.0
    return only_a, only_b, p


def bootstrap_ci(y, pred, n=1000):
    rng = np.random.default_rng(SEED)
    correct = (y == pred).astype(float)
    stats = [correct[rng.integers(0, len(y), len(y))].mean() for _ in range(n)]
    return np.percentile(stats, [2.5, 97.5])


def teacher_confidence(test):
    """Group posterior confidence of the H03 teacher for each test row (if the model exists)."""

    path = MODELS / "final_hierarchical_h03.joblib"
    if not path.exists():
        return None
    sys.path.insert(0, str(ROOT / "src"))
    from hierarchical_em import transform

    model = joblib.load(path)["model"]
    b, d = transform(test)
    proba = model.predict_group_proba(b, d)
    if not np.array_equal(proba.argmax(axis=1), test[TARGET].to_numpy()):
        print("warning: teacher predictions differ from exported target")
    return proba.max(axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    base = RESULTS if not args.smoke else ROOT / "results" / "classification_smoke"
    out = base / "evaluation"
    out.mkdir(parents=True, exist_ok=True)
    chosen = json.loads((base / "tuning" / "best_params.json").read_text(encoding="utf-8"))
    sets = predictor_sets()
    train, test = load_split("train"), load_split("test")
    if args.smoke:
        train, test = train.sample(5000, random_state=SEED), test.sample(2000, random_state=SEED)
    ytr, yte = train[TARGET].to_numpy(), test[TARGET].to_numpy()

    rows, per_class_rows, params_rows = [], [], []
    cms, probas, preds, fitted = {}, {}, {}, {}
    for method, info in chosen.items():
        features = sets[info["predictor_set"]]
        pipe = build(method, features)
        params = dict(info["best_params"])
        if params.get("transform") == "power_b":
            params["transform"] = b_transformer(features)
        if "model__hidden_layer_sizes" in params:
            params["model__hidden_layer_sizes"] = tuple(params["model__hidden_layer_sizes"])
        pipe.set_params(**params)
        start = time.perf_counter()
        pipe.fit(train[features], ytr)
        fit_seconds = time.perf_counter() - start
        fitted[method] = (pipe, features)
        params_rows.append({"method": method, "model": LABELS[method],
                            "predictor_set": info["predictor_set"],
                            "parameters": json.dumps(info["best_params"], ensure_ascii=False),
                            "cv_accuracy": info["cv_accuracy"],
                            "cv_accuracy_std": info["cv_accuracy_std"]})
        for split, frame, y in [("train", train, ytr), ("test", test, yte)]:
            start = time.perf_counter()
            proba = pipe.predict_proba(frame[features])
            predict_seconds = time.perf_counter() - start
            pred = np.asarray(CLASSES)[proba.argmax(axis=1)]
            row = {"method": method, "model": LABELS[method], "split": split,
                   **metrics(y, pred, proba), "fit_seconds": fit_seconds,
                   "predict_seconds": predict_seconds}
            if split == "test":
                lo, hi = bootstrap_ci(y, pred)
                row.update({"accuracy_ci_low": lo, "accuracy_ci_high": hi})
                cms[method] = confusion_matrix(y, pred, labels=CLASSES)
                probas[method], preds[method] = proba, pred
            rows.append(row)
            pc = per_class(y, pred, proba)
            pc.insert(0, "split", split)
            pc.insert(0, "method", method)
            per_class_rows.append(pc)
            cm = confusion_matrix(y, pred, labels=CLASSES)
            pd.DataFrame(cm, index=[f"true_{c}" for c in CLASSES],
                         columns=[f"pred_{c}" for c in CLASSES]).to_csv(
                out / f"confusion_{split}_{method}.csv")
        print(f"{method}: test acc {rows[-1]['accuracy']:.4f}, train acc {rows[-2]['accuracy']:.4f}",
              flush=True)

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "metrics_summary.csv", index=False)
    pd.concat(per_class_rows).to_csv(out / "per_class_metrics.csv", index=False)
    params_table = pd.DataFrame(params_rows)
    test_rows = summary[summary.split == "test"].set_index("method")
    train_rows = summary[summary.split == "train"].set_index("method")
    params_table["train_accuracy"] = params_table.method.map(train_rows.accuracy)
    params_table["test_accuracy"] = params_table.method.map(test_rows.accuracy)
    params_table["test_auc"] = params_table.method.map(test_rows.roc_auc_ovr_macro)
    params_table.sort_values("test_accuracy", ascending=False).to_csv(
        out / "model_overview.csv", index=False)

    ranking = test_rows.sort_values("accuracy", ascending=False).index.tolist()
    # The test split only reports; the selection rule is the CV accuracy from the tuning stage.
    best = max(chosen, key=lambda m: chosen[m]["cv_accuracy"])
    plot_confusions(cms, out, "test")
    plot_confusion_counts(cms[best], best, out)
    plot_roc(yte, probas, best, out)
    plot_train_test(summary, out)

    comparisons = []
    for other in ranking:
        if other == best:
            continue
        a, b, p = mcnemar(yte, preds[best], preds[other])
        comparisons.append({"model_a": best, "model_b": other, "only_a_correct": a,
                            "only_b_correct": b, "mcnemar_p": p})
    pd.DataFrame(comparisons).to_csv(out / "mcnemar_vs_best.csv", index=False)

    pipe, features = fitted[best]
    sample = test.sample(min(5000, len(test)), random_state=SEED)
    imp = permutation_importance(pipe, sample[features], sample[TARGET], scoring="accuracy",
                                 n_repeats=5, random_state=SEED, n_jobs=args.workers)
    importance = pd.DataFrame({"feature": features, "importance_mean": imp.importances_mean,
                               "importance_std": imp.importances_std}).sort_values(
        "importance_mean", ascending=False)
    importance.to_csv(out / f"permutation_importance_{best}.csv", index=False)
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(importance.feature[::-1], importance.importance_mean[::-1],
            xerr=importance.importance_std[::-1])
    ax.set_xlabel("Pokles presnosti po permutácii atribútu")
    ax.set_title(f"Permutačná dôležitosť – {LABELS[best]} (test)")
    fig.tight_layout()
    fig.savefig(out / f"permutation_importance_{best}.png", dpi=160)
    plt.close(fig)

    if "tree" in fitted:
        tree_pipe, tree_features = fitted["tree"]
        tree = tree_pipe.named_steps["model"]
        (out / "tree_rules_top.txt").write_text(
            export_text(tree, feature_names=tree_features, max_depth=4), encoding="utf-8")
        fig, ax = plt.subplots(figsize=(22, 9))
        plot_tree(tree, feature_names=tree_features, class_names=[str(c) for c in CLASSES],
                  max_depth=3, filled=True, impurity=False, proportion=True, fontsize=7, ax=ax)
        ax.set_title("Rozhodovací strom – prvé tri úrovne")
        fig.tight_layout()
        fig.savefig(out / "tree_top_levels.png", dpi=140)
        plt.close(fig)
        pd.DataFrame({"feature": tree_features, "gini_importance": tree.feature_importances_}) \
            .sort_values("gini_importance", ascending=False) \
            .to_csv(out / "tree_feature_importance.csv", index=False)

    confidence = teacher_confidence(test)
    if confidence is not None:
        bins = pd.cut(confidence, [0, 0.5, 0.7, 0.9, 0.99, 1.0], include_lowest=True)
        frame = pd.DataFrame({"teacher_confidence": bins})
        for method in ranking:
            frame[method] = preds[method] == yte
        by_conf = frame.groupby("teacher_confidence", observed=True).agg(
            rows=(best, "size"), **{m: (m, "mean") for m in ranking})
        by_conf.to_csv(out / "accuracy_by_teacher_confidence.csv")
        fig, ax = plt.subplots(figsize=(8, 4.5))
        for method in [m for m in ranking if m != "dummy"]:
            ax.plot(by_conf.index.astype(str), by_conf[method], marker="o", label=LABELS[method])
        ax.set_xlabel("Istota učiteľského modelu H03 (max. skupinová posteriorná pravdepodobnosť)")
        ax.set_ylabel("Presnosť (test)")
        ax.set_title("Presnosť klasifikátorov podľa istoty pseudooznačenia")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / "accuracy_by_teacher_confidence.png", dpi=160)
        plt.close(fig)

    if not args.smoke:
        for method in {best, "tree"} & set(fitted):
            joblib.dump({"pipeline": fitted[method][0], "features": fitted[method][1],
                         "parameters": chosen[method]["best_params"]},
                        MODELS / f"classification_{method}.joblib", compress=3)
    cols = ["model", "split", "accuracy", "sensitivity_macro", "specificity_macro", "f1_macro",
            "roc_auc_ovr_macro"]
    print(summary[cols].to_string(index=False))
    print("best by CV:", best)


if __name__ == "__main__":
    main()
