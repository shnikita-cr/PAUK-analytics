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
  describes retrospective authorship. Stage 07 determines feature availability
  from capture dates and event dates.

## Verification

The small-graph tests exercise distinct event counting, fractional weights,
isolates, components, centralities and author/developer overlap. Run them with
`uv run python -m unittest discover -s analysis/02_graph_analytics -p 'test_*.py'`.
The run records degree-sum and PageRank checks for each graph. Inspect coverage
of fields, affiliations and contribution records before interpreting findings.

### Exact betweenness execution

When `network_parameters.json` omits `betweenness_workers`, the run picks one
worker per CPU the machine reports and caps it by the number of source batches.
Set `betweenness_workers` to override the count. Batches use spawn processes;
the checkpoint format and graph fingerprint are unchanged. Results are committed
in source order; completed batches after the last committed prefix may be repeated
after interruption. Each worker holds a graph copy, so lower the count on
machines short on RAM. All sources are processed without sampling.


### Restart and memory

The stage builds one graph at a time and writes graph CSV shards to
`data/02_graph_analytics/<connection hash>/<database>/<snapshot>/.cache/graphs-<hash>/`.
The graph fingerprint includes source files, calculation parameters, graph modules
and library versions. The final output fingerprint also includes table assembly
code. Changes to table assembly leave graph shards intact. Operation checkpoints
retain PageRank, clustering, core numbers, communities and removal trials.
The Brandes checkpoint path and fingerprint stay compatible.

Each distance batch writes a compressed Parquet histogram and a CSV of node statistics before the next batch. DuckDB groups distinct
float64 distances with a 512 MB memory target, two threads and disk spill.
After both final CSVs exist, the script removes batch files. Graphs with identical topology
share hop distributions, clustering and core numbers. Weighted distributions
use a separate fingerprint. A restart skips batches that have both files and reuses completed histograms. The final CSV assembly streams the cached
histograms and graph shards. Exact distributions can require substantial disk
space; keep space for both the histograms and the final CSV.

The manifest appears after the final results. An identical complete run returns
without recalculating.

### Node-level distances

`node_distances.csv` contains one row per node, graph, scope and distance type.
`mean_distance`, `median_distance`, `std_distance` (ddof=0 over reachable targets), `max_distance`,
`reachable_count`, `reachable_ratio`, and unnormalized `harmonic_centrality`
exclude self-distances and unreachable nodes. Isolates have empty distance
statistics and zero reachability/harmonic centrality. Join by `node_id`, `graph`,
`scope`, and `distance_type`. Use `scope=all` for full-network features.
A histogram alone cannot recover statistics for individual nodes.

### Node and team tables

- `node_features.csv`: full-graph metrics, per-node distances and component/community sizes.
- `repository_teams.csv`: counts of authors and developers, overlap, team structure,
  and current stars/forks.
- `team_members.csv`: repository and person IDs with author/developer flags.
- `team_departments.csv`: team size per department and role.
- `entities.csv`: mapping from capture-local node IDs to PAUK entity IDs.

Stage 07 can join these tables and aggregate member metrics by role at dataset
assembly. Stage 02 retains missing values and current capture measurements.

Graph-keyed operations live in `.cache/operations-v1` independently of the output
fingerprint. Existing Brandes checkpoints remain intact. A completed distance
histogram alone cannot restore node statistics; the script calculates missing
node batches and keeps the histogram. Graph shards and retrospective year
summaries use a graph-specific input fingerprint.
