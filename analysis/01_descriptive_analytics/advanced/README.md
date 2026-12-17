# PAUK descriptive analytics: detailed notebooks

Eight notebooks use the 2026-12-17 snapshot of PAUK graph query outputs and a compact, provenance-preserving dataset under `data/01_descriptive_analytics/advanced/`.

Run Jupyter from the repository root or open notebooks in the `analysis/01_descriptive_analytics/advanced/` directory. The notebooks resolve the helper automatically. Dependencies: `pandas`, `numpy`, `matplotlib`, `seaborn>=0.13`, `IPython`, `jupyter`.

Numerical visualizations are presented in 2 x 3 grids: whole sample, ITMO and outside ITMO by full and outlier-filtered values. Outliers follow a 1.5 IQR upper threshold calculated on positive values; zeros remain, missing values are not replaced. Both axes always remain linear.

IMPORTANT: classifying a repository by an ITMO author or developer is a broad graph-derived association. In this dataset, non-ITMO repository and publication groups are very small, and differences must not be generalized. For profiles without traceable ownership and for candidate links or the sole organization, the ITMO classification is unavailable and is not fabricated.

The `sample_data` folder is stored outside source code under `data/` in compliance with AGENTS.md. Raw dumps are not modified.

Figures use Seaborn with inline Retina output (170 DPI base, 250 DPI for saving). All axes are linear.
