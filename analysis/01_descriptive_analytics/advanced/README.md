# PAUK descriptive analytics: visual notebooks

Run notebooks in filename order, from the repository root or this folder. Each
notebook contains its calculated output, including figures. The reproducible
source tables are stored under `data/01_descriptive_analytics/advanced/`.

The notebooks use the graph's saved snapshot and do not call live services.
`visuals.py` contains shared plotting and grouping rules.

## Interpretation

- Repository owner grouping is based on the saved organization catalog in
  `RepositoryOwnership.itmo_sources` and owner type. Unknown ownership remains
  explicit; it is not assigned to external organizations.
- Publications use the presence of a PAUK author marked `Person.is_itmo`.
- People use `Person.is_itmo` directly. Departments use the presence of such a
  person through `BELONGS_TO`. Profiles use links to catalog-owned repositories.
- Link candidates have no membership relation in these source tables.
- The sole Organization row identifies ITMO University; this extract holds no
  other organizations to compare against.
- `MENTIONS_LINK` metrics include all relevance states unless labeled otherwise.
- PAUK publication counts come from `AUTHORED`; OpenAlex works counts describe
  the wider author record in OpenAlex.
- All counts and summary statistics use the complete selection. When a view
  is restricted to P95 or P99, the excluded tail is shown separately. No
  logarithmic axes are used. Discrete medians appear in the legend without
  covering bar labels.

## Validation

The notebooks were executed and saved with embedded PNG outputs. The input
CSV files have not been edited. The `analysis/pipeline/` scripts are untouched.
