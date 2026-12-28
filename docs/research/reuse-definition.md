# Operational definition of scientific software reuse

For an upstream repository R and a downstream actor D, actual reuse means that D
executes, imports, incorporates or adapts code from R in a distinct project or
scientific workflow. A link alone does not establish code use. The study observes
proxies and reports their coverage separately.

| Signal | Operational meaning | Interpretation |
|---|---|---|
| fork | GitHub fork creation | Copying intent or discovery, including unchanged copies |
| modified_fork | Fork has commits ahead of upstream from its owner | Activity beyond the copy, including nonfunctional changes |
| derivative | Modified fork with at least 20 additions in functional source files | Heuristic for adaptation, sensitive to file classification and diff limits |
| import_hit | Code search returns an import or from match outside the source | Candidate use, subject to name collisions and search limits |
| dependency_hit | Code search returns a requirements or pyproject match | Candidate dependency, subject to manual review |
| mention | Relevant link in a publication | Scientific reference to software |
| citation | OpenAlex lists a work citing a source publication | Scientific attention to a paper |
| owner_commit | Fork owner authored an observed commit beyond upstream | Activity proxy, which can include documentation |

The repository targets indicate at least one observed signal of the specified
kind. The composite target is positive if any signal is positive, negative only
if every signal is known and negative, and unknown otherwise. Candidate labels
from stage 04 have a different unit: a source and downstream pair.

## Selection and coverage

Stage 03 `classify.py` selects repositories with IMPLEMENTS links whose owners
match an ITMO person, the organization catalog, an ITMO login or profile text.
It records the basis and funnel in `selection.json` and
`selection-funnel.json`. Stage 07 starts from all Repository nodes and marks
this selection as a separate slice. The number of rows follows the active
capture. The full matrix does not imply full coverage of every target.

Missing API pages, inaccessible repositories, absent search coverage and ambiguous
links produce missing targets. New OpenAlex captures record successful empty queries in
`citation_coverage.json`. Older captures lack this record, so absence remains
unknown. Code search covers
Python name candidates and can miss private, unindexed or renamed projects.
The collector marks failed or truncated searches as incomplete.

## Time and evaluation

Snapshot models use stratified folds and describe associations in the capture.
They cannot establish prospective performance. Temporal models train on years
before the test year and predict an event in the following year. Features use
only records dated through the feature year. Publication years approximate
availability dates. Graph relationships and current affiliations lack historical
versions, so temporal features reconstruct coauthorship from dated papers and
exclude current graph centralities and affiliations.

Fork, modified fork and owner commit targets rely on visible forks and commits.
The first owner commit is a proxy for the date of modification. The derivative
proxy uses the first owner commit of a fork that meets the current derivative
rule, so it cannot date the actual functional change. Imports and dependencies
lack event dates and receive snapshot evaluation only. Citation dates use
publication years and require a complete OpenAlex capture for negative labels. Stars and forks can disappear, and
default-branch commit history can change after rebases. Historical counts thus
describe surviving records.

Stage 08 compares methods on identical folds and targets. Stage 04 candidate
labels support a separate weighted comparison with grouped folds by source
repository. Recall is conditional on the retrieved candidate union. The
comparison adapts criteria from related work; it does not reproduce published
scores on different data or claim to implement complete external systems.

Snapshot models omit the current fork count for fork-related targets and the
current citing-work count for citation and composite targets. This prevents
direct target reconstruction from a count. Temporal evaluation retains past
counts. Folds without positive test cases have no average precision, and folds
with one test class have no ROC AUC. The output retains their coverage.
