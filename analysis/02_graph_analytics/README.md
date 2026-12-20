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
  from all sources. Betweenness uses all sources in batches. Distance histograms retain
  float64 values without decimal rounding. The notebook selects rank points
  only for display; the CSV retains all distinct distances and counts.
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

### Exact betweenness execution

`betweenness_workers` controls independent source batches using spawn processes.
The checkpoint format and graph fingerprint are unchanged. Results are committed
in source order; completed batches after the last committed prefix may be repeated
after interruption. Each worker holds a graph copy; choose the worker count
according to available RAM. All sources are processed without sampling.


### Restart and memory

The stage builds one graph at a time and writes graph-specific CSV shards to
`data/02_graph_analytics/<connection hash>/<database>/<snapshot>/.cache/`.
The input fingerprint includes source files, calculation parameters, code and
library versions. Completed graphs load their node metrics from disk; operation
checkpoints retain PageRank, clustering, core numbers, communities and removal
trials. The Brandes checkpoint path and fingerprint stay compatible.

Distance batches commit compressed Parquet files. DuckDB groups distinct
float64 distances with a 512 MB memory target, two threads and disk spill.
A completed histogram replaces the batch files. Graphs with identical topology
share hop distributions, clustering and core numbers. Weighted distributions
use a separate fingerprint. A restart repeats at most an unfinished distance
batch or the final aggregation. The final CSV assembly streams the cached
histograms and graph shards. Exact distributions can require substantial disk
space; keep space for both the histograms and the final CSV.

The manifest appears after the final results. An identical complete run returns
without recalculating.

### Node-level distances

`node_distances.csv` contains one row per node, graph, scope and distance type.
`mean_distance`, `median_distance`, `std_distance` (over all nodes), `max_distance`,
`reachable_count`, `reachable_ratio`, and unnormalized `harmonic_centrality`
exclude self-distances and unreachable nodes. Isolates have empty distance
statistics and zero reachability/harmonic centrality. Join by `node_id`, `graph`,
`scope`, and `distance_type`. Use `scope=all` for full-network features.
The source-code cache fingerprint changes with this update; existing Brandes
checkpoints remain reusable, but old histogram-only caches cannot recover node
statistics. Snapshot features must not be used to predict earlier events.

### Feature exports and operation cache

`node_features.csv` joins full-graph metrics with per-node distance statistics and
component/community sizes. `repository_features.csv` combines team structure,
repository centralities and author/developer/union aggregates (mean, median,
max, sample std, coverage and community count). Union membership is deduplicated.
Missing metrics remain missing. Snapshot stars/forks are excluded from this feature
export; the existing analytical tables retain them. These exports are current
snapshot features, explicitly ineligible for historical prediction.

Graph-keyed operations live in `.cache/operations-v1` independently of the stage
output fingerprint. On first use compatible legacy graph-keyed files are imported
from local stage caches (assumes the same dependency versions for legacy distances).
Existing Brandes checkpoints remain unchanged. Removal trials include the actual
removed objects in their cache key. Stage shards and retrospective year summaries
retain their input/code fingerprint. Completed histograms are preserved while
missing individual distance statistics are calculated. Existing histogram-only
batches cannot reconstruct individual statistics. For future changes to operation
semantics, increment the corresponding operation cache version.
