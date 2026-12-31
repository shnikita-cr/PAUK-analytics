# Research protocol

## 1. Candidate-level comparison (stage 04)

The unit is (source repository, downstream repository) or (source repository,
downstream publication). Evaluate these two units separately. Original implementation
links identify source papers; they do not establish later use.

Use `benchmark_labels.csv` for independent annotation. Read source and downstream
materials, without using the rule columns in `benchmark_sample.csv` during annotation.
For repository pairs, label **yes** when downstream code actually incorporates,
imports or implements a substantive part of the source software. A bare fork, a
lexical module name match or an upstream contribution alone does not establish
downstream use. For publication pairs, use **yes** when the paper explicitly uses,
adapts or evaluates the software; a citation or mention alone does not suffice.
Use **no** for a demonstrable absence of use in the inspected material; otherwise
use **uncertain**. Record a URL, file/line or page in `reference` and a short explanation
in `note`. Preserve the sample IDs. Do not infer ground truth from fork classification.

The script samples up to 30 pairs per exact signal pattern (seed 42) and retains
inverse inclusion weights. Report weighted precision, recall and F1 on definite
annotations within the union of retrieved candidates, along with uncertain counts.
The union cannot measure recall over all GitHub projects or all publications.
Compare the active-fork-or-code-search rule against the bare-fork baseline;
compare the mention-and-citation rule against citation-only on publication pairs.
The union rule has conditional recall 1 by construction, so report its precision
and coverage rather than treating recall 1 as a scientific finding.
Annotate the full sample before evaluation. A second reviewer can independently
label a subset and report agreement (Cohen's kappa) before resolving differences.
Labels written with a language model carry a `model_assisted` note and do not
replace the independent manual pass. The annotation step remains the scientific
operation; do not create synthetic labels.

## 2. Robustness (stage 06)

Compare broad and strict ownership selection. Vary the functional-addition threshold
and the treatment of unknown affiliation. The Wilson intervals describe proportions
under a binomial model; the institutional selection is not a random sample of all
research software. A rule-positive fork remains a candidate for actual reuse.

## 3. Dated-event prediction (stage 07)

Choose `--observed-through` as the latest day that all local fork-list and comparison
captures jointly cover. The input exports do not retain a per-request capture date
for every comparison. Confirm coverage from the acquisition records before choosing
this date. The experiment excludes inaccessible or incomplete lists and truncated
comparison commit arrays, and reports the exclusions. A successful list covers
forks still visible at capture; deletion, rebasing, later merges and unlinked GitHub
identities may hide historical events. Treat the experiment as retrospective and
condition all claims on visible histories.

The unit is repository-year. The target indicates whether a visible fork has its
first observed fork-owner divergence commit in the following complete calendar year.
It is a dated engineering activity proxy, not a label for actual code reuse.
Do not backdate final functional diffs or current metadata. Star counts require
a matching history total and a capture after the feature cutoff; otherwise retain
missing values. Compute coauthor degree from publications with year at most the
feature year, using the current graph's retrospective publication records.
The source-paper selection and relationship discovery reflect the current capture.

Fit logistic regression and random forest in expanding windows, with train years
strictly less than the test year. Fit imputation and scaling on training rows only.
Use the same repository-year rows and folds for all feature sets. Compare
constant prevalence, cumulative fork count, prior observed owner-commit count,
dated popularity, popularity + activity, popularity + science and all groups.
Average precision is primary; report ROC-AUC, test support and prevalence per year.
Compare paired average precision changes for feature-group ablation.
Do not interpret the old grouped random-fold experiments as temporal forecasts.

## 4. Current graph integration (stage 08)

Join selected repository IDs to the active stage 02 capture. Preserve unmatched
IDs and report the join rate. Network statistics describe the full graph; the
selected rows do not constitute an induced graph. Compare author/developer overlap
and snapshot popularity with observed citation counts. The citation export does
not distinguish zero citations from an unqueried source, so correlations condition
on repositories with observed citing works. Report sample size, Spearman rho and
Benjamini-Hochberg adjusted p-values. Do not interpret as causal effects.

## 5. Social analytics (stage 05)

Keep authors with zero coauthors and preserve the unknown ITMO flag. Compare
Pearson and Spearman associations with publication count and publication-year span.
Both contact count and publication count grow with observation opportunity; the
correlations do not identify effects of collaboration on productivity.

## 6. Report and presentation

Use results from the current run, not the stored exploratory notebook outputs.
Show cohort and coverage, candidate-level comparison, sensitivity, matching temporal
folds and ablation, and limitations. Discuss prior work from related-work.md.
Finalize the paper after the quantitative results and manual annotation are available.
