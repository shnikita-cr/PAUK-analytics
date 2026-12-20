# Stage 02: graph analytics

Use the local capture selected by the repository .env. The stage uses the existing
exporter and never connects to a server during calculations.

```sh
uv run python export_data.py --source neo4j --stage 02_graph_analytics
uv run python analysis/02_graph_analytics/run.py
```

If the capture already contains both common All JSONL exports, run.py can use
them directly. Do not mix files from different captures. Run the seven numbered
notebooks after run.py. Each first cell contains its execution command. Stage 01's
13_department_topics notebook uses the existing stage 01 exports independently.

Results go to data/02_graph_analytics/<connection hash>/<database>/<snapshot>/.
The manifest records input capture and algorithm parameters. The entities table
maps capture-local element IDs to PAUK entity IDs. Join metrics to entities by
node_id within that capture; take entity_id and labels for cross-stage joins.

## Definitions

- Count distinct common publications, repositories or people, according to the
  graph. Keep isolated nodes and exclude self-loops from metrics. The typed
  relationship export retains direction, properties and relationship IDs.
- Department collaboration uses PRODUCED_BY. An alternative uses current
  BELONGS_TO; that relation may reflect later membership. Organization links
  depend on resolvable Department.organization_id values.
- Person grouping uses is_itmo. Repository grouping uses the stage 01 owner
  rule (organization catalog and unique owner login classification). A False
  flag alone does not identify a specific external employer.
- Fractional coauthorship assigns 1/(n-1) to each pair in a publication with n
  authors. The initial consortium cutoff is an analysis parameter, checked
  against alternative cutoffs and the full graph.
- Weighted distance is 1/weight. Distance tables count reachable ordered pairs
  from all sources. Betweenness uses all sources in batches. Distance histograms
  retain the existing eight-decimal rounding convention.
- Louvain uses weighted edges. The baseline uses resolution 1 and the configured
  seed; alternative runs report modularity, ARI and NMI. Targeted removals and
  random removals use equal counts.
- Team roles use IMPLEMENTS with AUTHORED and CONTRIBUTED_TO. MENTIONS_LINK
  does not establish authorship of the software. GitHub login matching only
  measures observed identity coverage.
- Publication fields retain source labels. A publication can count in several
  fields or departments. Fractional topic shares sum to 100% over tagged works. Columns ending in _pct use the 0-100 scale.
  Topic similarity uses cosine similarity of those shares.
- Current capture metrics carry time_basis=snapshot. The publication-year table
  describes retrospective authorship only; it does not qualify for historical
  prediction. Historical graph features need captures at the actual cutoff or
  explicit availability dates.

## Verification

The small-graph tests exercise distinct event counting, fractional weights,
isolates, components, centralities and author/developer overlap. Run them with
`uv run python -m unittest discover -s analysis/02_graph_analytics -p 'test_*.py'`.
The run records degree-sum and PageRank checks for each graph. Inspect coverage
of fields, affiliations and contribution records before interpreting findings.
