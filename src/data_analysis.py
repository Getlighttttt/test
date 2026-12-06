from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "raw" / "data.csv"

df = pd.read_csv(DATA_PATH)

# Separate identifier from input features
features = df.drop(columns=["id"], errors="ignore")

# Basic dataset information
print("\n=== DATASET DIMENSIONS ===")
print(f"Number of observations: {len(df)}")
print(f"Number of columns: {df.shape[1]}")
print(f"Number of features: {features.shape[1]}")

print("\n=== FIRST 5 ROWS ===")
print(df.head().to_string())

print("\n=== DATA TYPES ===")
print(features.dtypes)

print("\n=== MISSING VALUES ===")
print(features.isnull().sum())
print(f"Total: {features.isnull().sum().sum()}")

print("\n=== DUPLICATES ===")
print(f"Duplicate observations: {features.duplicated().sum()}")

print("\n=== INFINITE VALUES ===")
print(np.isinf(features.select_dtypes(include="number")).sum())

print("\n=== UNIQUE VALUES ===")
print(features.nunique())

print("\n=== DESCRIPTIVE STATISTICS ===")
print(features.describe().T.to_string())

print("\n=== SKEWNESS ===")
print(features.skew())

print("\n=== KURTOSIS ===")
print(features.kurt())

print("\n=== FEATURE VARIANCE ===")
print(features.var())

import matplotlib.pyplot as plt
import seaborn as sns

FIGURES = ROOT / "results" / "figures"
FIGURES.mkdir(parents=True, exist_ok=True)

features.hist(bins=50, figsize=(20, 16), layout=(6, 5))

plt.suptitle("Feature distributions")
plt.tight_layout()
plt.savefig(FIGURES / "feature_distributions.png", dpi=150)
plt.close()

pearson = features.corr(method="pearson")
spearman = features.corr(method="spearman")

for name, matrix in [("pearson", pearson), ("spearman", spearman)]:
    plt.figure(figsize=(16, 13))

    sns.heatmap(matrix, cmap="coolwarm", center=0, vmin=-1, vmax=1)

    plt.title(f"{name.capitalize()} correlation matrix")
    plt.tight_layout()

    plt.savefig(FIGURES / f"correlation_{name}.png", dpi=150)

    plt.close()

print("\n=== STRONG CORRELATIONS ===")

for i in range(len(pearson.columns)):
    for j in range(i + 1, len(pearson.columns)):
        value = pearson.iloc[i, j]

        if abs(value) >= 0.8:
            print(f"{pearson.columns[i]} - {pearson.columns[j]}: {value:.4f}")

q1 = features.quantile(0.25)
q3 = features.quantile(0.75)

iqr = q3 - q1

lower = q1 - 1.5 * iqr
upper = q3 + 1.5 * iqr

outliers = (features < lower) | (features > upper)

outlier_summary = pd.DataFrame(
    {"outlier_count": outliers.sum(), "outlier_percentage": outliers.mean() * 100}
)

print("\n=== POTENTIAL OUTLIERS ===")
print(outlier_summary)

TABLES = ROOT / "results" / "tables"
TABLES.mkdir(parents=True, exist_ok=True)

statistics = features.describe().T

statistics["missing"] = features.isnull().sum()
statistics["unique"] = features.nunique()
statistics["variance"] = features.var()
statistics["skewness"] = features.skew()
statistics["kurtosis"] = features.kurt()
statistics["outliers"] = outliers.sum()

statistics.to_csv(TABLES / "descriptive_statistics.csv")
pearson.to_csv(TABLES / "pearson_correlation.csv")
spearman.to_csv(TABLES / "spearman_correlation.csv")
outlier_summary.to_csv(TABLES / "outlier_summary.csv")

print("\nData analysis completed.")
