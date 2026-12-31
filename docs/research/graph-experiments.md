# Historical graph experiments

The main question is whether coauthor structure improves prediction after accounting
for GitHub activity, publication history and scientific fields. The primary contrast
is GH+S+TOPIC+G versus GH+S+TOPIC. G versus GH measures the standalone difference.
Neither contrast establishes a causal effect.

## Data and time

Stage 07 creates one repository row per feature year and predicts an event in the
next calendar year. It uses publication years to reconstruct coauthor edges and
repository authors through the end of the feature year. The current graph links
and author identities may differ from what an observer knew at that date.
GitHub histories cover surviving records and can omit deleted activity.

The graph includes authors of all publications in the local export. Each paper
contributes 1/(number of authors - 1) to each coauthor edge. PageRank, clustering
and Louvain use these weights. Betweenness uses inverse fractional weights as
distances. Mean hops uses unweighted paths and excludes the source and unreachable nodes; reachable share reports
coverage of the graph. Stage 07 computes exact betweenness and distances.
Annual graph metrics use a content hash and algorithm version for caching.
The stage 02 snapshot can supply metrics when its full fractional graph matches
the annual graph, including all nodes and weights, and the NetworkX version and
Louvain parameters match. Otherwise stage 07 computes the annual metrics.
Stage 02 Brandes checkpoints resume exact annual betweenness calculations
after interruption. Stage 02 uses unweighted clustering, as does stage 07.

G aggregates author metrics by mean, median, maximum and standard deviation.
It also includes team density and community diversity. A includes author count,
publication counts and publication span. Current affiliations lack historical
dates and do not enter the temporal experiment.

TOPIC uses Publication.fields. Each tagged paper contributes equal weight split
across its fields. Shares sum to one across tagged papers. Coverage uses all
linked papers as the denominator. The AI share matches only explicit field names
in AI_FIELDS; broad Computer Science labels do not identify AI. TOPIC also
contains profiles of the linked departments and authors. These profiles use
unique publications through the feature year. Department links come from
the stage 01 PRODUCED_BY export. Without that export the department profile
has no coverage. T uses titles
available through the feature year. TF-IDF vocabulary and scaling use training
rows only.

## Evaluation

Logistic regression, random forest and histogram gradient boosting use identical
year folds and target rows. Missing numeric values use training medians and missing
indicators. The latest training year selects the F1 threshold when both inner
splits contain both classes; otherwise the threshold is 0.5. AP is the primary
ranking metric. Precision and recall at K require at least K test rows. Ties
follow the stable repository order. Compare scores against prevalence and the
historical rank baselines on the same folds.

Stage 08 pairs predictions by repository, target and year. Its bootstrap resamples
repositories across all years and reports the mean of yearly AP differences.
Intervals condition on the fitted models and do not include training uncertainty.
Low positive counts or few valid bootstrap draws make intervals unstable.
Topic summaries group test rows by their dominant field, breaking ties by name.
Small groups can give misleading AP differences.

## GraphSAGE

Install the optional GPU extra with `uv sync --extra gnn`. It pins the CUDA 12.8
build of PyTorch, so a recent NVIDIA driver is required; without a GPU the code
falls back to the processor. Run the stages with
`uv run --extra gnn python analysis/run_stage.py 07 08 09 --observed-through YYYY-MM-DD`.
Without the extra, stage 07 writes a status file and removes stale GNN scores.
The two-layer GraphSAGE model aggregates weighted neighbor means, pools author
representations by repository, and trains separately for each target and seed.
The G variant uses structural node inputs; other variants add author, publication
and GitHub inputs. Each training year uses its own graph. The default is 10 epochs
and seeds 42, 43 and 44. PAUK_GNN_EPOCHS controls epochs. Exact annual graph
metrics, full graph training and repeated temporal fits can require substantial
CPU time and disk space.

## Related work

The citation experiment uses publication years and next-calendar-year citations,
with citation, author and GH feature sets. This is an adaptation of GitScholar,
whose horizon and time resolution differ. Citation coverage must reach the end
of the target year. The current corpus is not GitScholar.

The software metric experiment requires local year-end code measurements in
`data/source/code_metrics/repository_year.csv`. Columns are repo_id, year, loc,
files, classes, methods, complexity, clone_projects and clone_corpus_size.
The year denotes the feature cutoff; clone counts for the following year form
the outcome. The high-clone target requires exactly 5000 comparison projects and
uses the threshold 21. Record the clone detector, corpus and code metric
definitions with the source data. Without these measurements the stage reports
missing_local_code_metrics. This adapter does not run a clone detector or
reproduce the original Java study.

Raw metric files retain values in [0, 1] where applicable. Stage 07 and 08
also write percentage tables with the _percent suffix. AP differences and
their intervals use percentage points in those tables. Research notebooks
display rates as percentages and AP differences as percentage points.

Modified fork and derivative dates use the first owner commit as a proxy.
The data cannot establish the date of a functional change from that commit.
Import and dependency searches lack event dates, so the temporal experiment
cannot assign next-year outcomes for them. Snapshot targets retain these signals.
GNN comparisons include matched feature sets and the full tabular model.
Paired tables report the number of rows on each side and in the intersection.
