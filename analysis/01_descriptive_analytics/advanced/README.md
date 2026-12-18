# Descriptive analytics

Run the notebooks from the repository root or this directory. The saved outputs
use the provided graph snapshot and do not access a live server. The compact CSV
tables are under `data/01_descriptive_analytics/advanced/`. The detailed report
also reads `data/graph-queries/pauk/` and the query definitions and helper in
`analysis/notebooks/data-exploration/`.

`visuals.py` contains the shared charts and repository grouping. Repository
owners are identified through `OwnerLinks`; an owner is classified as ITMO
when its organization is in `analysis/itmo_github_orgs.json` or its login has an
unambiguous match to a person with `Person.is_itmo=True`. A matched person with
`is_itmo=False` has a separate group; all other cases remain unknown.

Publication groups describe whether a linked author has `is_itmo=True`.
Department groups describe whether a linked person has `is_itmo=True`. A missing
match does not establish that the object belongs to another organization.
Person groups use `Person.is_itmo`. GitHub profile groups use owner links to the
same classified repositories. Link candidates lack sufficient information for
classification. Organization records are identified by name in this snapshot.

Counts are computed from the complete available data. Some figures add a view
limited at a specified percentile; its title states the threshold and excluded
count. Axes remain linear. The detailed field report distinguishes required,
optional and unspecified fields according to the stored schema.

## Extended descriptive reports

- 09: pairwise Spearman correlations and scatterplots.
- 10: concentration, Lorenz curves, empirical distributions, and boxplots.
- 11: publication-year distributions of implementations and mentions.
- 12: scientific links, author and developer roles, and GitHub measures.

The extensions read the same compact tables and the saved AUTHORED query.
IMPLEMENTS and CONTRIBUTED_TO pairs are taken from the corresponding joined
tables; their totals match RepositoryMatrix. The owner groups reuse visuals.py.
The overview reports distinct endpoints only where their identifiers are available.
All plots use linear axes. Percentile limits are defined per measure; the full
range is retained. Run the notebooks using the project's Jupyter environment.
