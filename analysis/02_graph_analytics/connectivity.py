"""Summarize repository connectivity and draw PCA after removing outliers."""
import matplotlib.pyplot as plt
import pandas as pd
from figure_export import show_figures
from figure_style import COLORS, apply_style
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

FIELDS = ["authors", "developers", "intersection", "department_count", "coauthor_density"]


def pca_coordinates(frame):
    """Apply the same P99 filter before fitting the imputer, scaler and PCA."""
    values = frame[FIELDS].apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all")
    if len(values) < 3 or values.shape[1] < 2:
        return pd.DataFrame(columns=["PC1", "PC2"]), len(values)
    limit = values.quantile(.99)
    keep = values.le(limit) | values.isna()
    values = values[keep.all(axis=1)]
    if len(values) < 3:
        return pd.DataFrame(columns=["PC1", "PC2"]), len(frame) - len(values)
    scaled = StandardScaler().fit_transform(SimpleImputer(strategy="median").fit_transform(values))
    coordinates = PCA(n_components=2).fit_transform(scaled)
    return pd.DataFrame(coordinates, columns=["PC1", "PC2"], index=values.index), len(frame) - len(values)


def draw(teams):
    apply_style()
    counts = [int(teams[field].gt(0).sum()) for field in ("authors", "developers", "intersection", "department_count")]
    fig, ax = plt.subplots(figsize=(7.5, 3.4), layout="constrained")
    labels = ["Authors", "Developers", "Author/developer overlap", "Departments"]
    shares = [100 * n / len(teams) if len(teams) else 0 for n in counts]
    bars = ax.barh(labels, shares, color=COLORS[0])
    ax.bar_label(bars, labels=[f"{p:.1f}% ({n}/{len(teams)})" for p, n in zip(shares, counts, strict=True)],
                 padding=4)
    ax.set(xlim=(0, 125), xlabel="Repositories with the relation, %", title="Repository connectivity")
    ax.invert_yaxis()
    show_figures()
    plt.close(fig)
    coords, excluded = pca_coordinates(teams)
    if not coords.empty:
        fig, ax = plt.subplots(figsize=(6.5, 4), layout="constrained")
        ax.scatter(coords.PC1, coords.PC2, s=12, color=COLORS[0], alpha=.55)
        ax.set(xlabel="PC1", ylabel="PC2", title=f"Repository structure | n={len(coords)}, excluded={excluded}")
        show_figures()
        plt.close(fig)
