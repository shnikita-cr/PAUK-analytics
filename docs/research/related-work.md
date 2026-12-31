# Related work and comparable experiments

| Work | Research question and method | PAUK comparison |
|---|---|---|
| Guandalino et al. (2026), [GitScholar](https://arxiv.org/abs/2609.26361), [dataset](https://huggingface.co/datasets/huawei-csl/GitScholar) | Link AI preprints to GitHub activity and predict later research impact. Combine academic history with repository engagement; report up to 12% improvement in early prediction precision. | Evaluate dated popularity features, then add observed fork activity and retrospective scientific graph features on identical PAUK years. Citation prediction and observed fork commits have distinct targets. |
| Bhattarai et al. (2022), [Open-source Code Repository Attributes Predict Impact of Computer Science Research](https://doi.org/10.1145/3529372.3530927), [code](https://github.com/x-labs-xyz/jcdl-open-source-science) | Associate citations with repository attributes; classify highly cited papers using star histories. | Compare star/fork engagement against observed citations using Spearman correlation; adapt dated popularity models to the PAUK outcome. |
| Färber (2020), [Analyzing the GitHub Repositories of Research Papers](https://doi.org/10.1145/3383583.3398578), [paper](https://faerber-lab.github.io/assets/pdf/publications/GitHub_JCDL2020.pdf) | Use Microsoft Academic Graph links and characterize GitHub activity, code languages and paper-author/developer overlap. | Replicate author/developer overlap and popularity distributions on the PAUK selection; study collaboration structure. |
| Dozmorov (2018), [GitHub Statistics as a Measure of the Impact of Open-Source Bioinformatics Software](https://doi.org/10.3389/fbioe.2018.00198), [code](https://github.com/mdozmorov/bioinformatics-impact) | Study GitHub metrics as indicators of bioinformatics software impact. | Compare observed citation counts with stars and forks. Separate popularity from actual software reuse. |
| Hu et al. (2016), [Influence analysis of Github repositories](https://doi.org/10.1186/s40064-016-2897-7) | Rank repositories with weighted HITS over user-repository star graphs, including monthly rankings. | Contrast graph structure with popularity; PAUK does not retain stargazer identities in the weekly star counts, so it cannot reproduce the star-graph HITS method from those counts. |
| Munaiah et al. (2017), [Curating GitHub for engineered software projects](https://doi.org/10.1007/s10664-017-9512-6) | Separate engineered projects from unrelated or low-information repositories. | Analyze sensitivity to repository selection and fork activity rules; treat ambiguous ownership separately. |
| What makes a popular academic AI repository? (2021), [paper](https://doi.org/10.1007/s10664-020-09916-6) | Contrast popular and unpopular academic AI repositories using engineering-practice features. | Compare candidate reuse groups and examine popularity as a separate outcome. Snapshot engineering attributes cannot enter retrospective forecasting without dated versions. |
| Thakur et al. (2025), [Scientific Open-Source Software Is Less Likely to Become Abandoned Than One Might Think!](https://doi.org/10.1145/3729369), [data and code](https://doi.org/10.5281/zenodo.15278783) | Curate scientific software and study maintenance and longevity. | Distinguish repository maintenance, popularity and downstream reuse. Compare scope and selection rules rather than equating abandonment with reuse. |
| Schindler et al. (2021), [SoMeSci](https://arxiv.org/abs/2108.09070), [dataset](https://zenodo.org/records/8100213) | Manually annotate software mentions, including actual use versus software creation. | Annotate PAUK publication candidates as actual use, no use or uncertain; exclude original implementation links from reuse candidates. |
| Garijo et al. (2024), [Bidirectional Paper-Repository Tracing in Software Engineering](https://2024.msrconf.org/details/msr-2024-data-and-tool-showcase-track/14/Bidirectional-Paper-Repository-Tracing-in-Software-Engineering) | Identify links between papers and their implementations from LaTeX and PDF sources. | Separate implementation links, citation links and reuse links; compare the last two against independent labels. |

## Research contribution to test

The study links repository activity, publication records, coauthorship and developer
relations in an institutional graph. It tests whether multiple observed reuse signals
improve identification over fork-only or citation-only rules, and whether historical
scientific collaboration improves prediction of subsequently observed fork activity
beyond dated GitHub popularity. These are hypotheses, not established results.

Other studies report metrics for different tasks and datasets. Do not compare those
published scores directly against PAUK's average precision. A quantitative comparison
uses common pairs, labels, target definitions and time windows. The PAUK models adopt
feature families from prior work; they do not claim to reproduce GitScholar's model
or predict its citation target.

## Current comparisons

Stage 08 compares popularity and prior activity ranks against logistic regression
and random forests on the same PAUK targets and folds. Its ablation tables
report each feature group alone and after removing it. The candidate comparison
uses stage 04 independent labels to compare fork, import, dependency, mention
and citation rules with a combined model. These rules follow the criteria in the
table above. They do not reproduce the full training procedures of the cited
papers. Report candidate recall only within the retrieved union.

## Graph extensions on common PAUK data

Stage 08 `literature_comparison.py` compares GH with GH+G (popularity
baseline inspired by Bhattarai and GitScholar), GH+S with GH+S+G
(GitScholar-inspired), and scientific and topic-adjusted baselines with
their graph extensions. The feature families are adaptations. GitScholar
predicts citation impact for papers, while the main PAUK task predicts
repository reuse signals. The separate citation benchmark addresses
next-year paper citations. Neither experiment reproduces the original
datasets or published scores.

Each pair uses the intersection of repository, target and year, checks
target agreement and reports yearly AP, sample size and paired differences.
The summary uses equal weight per test year and repository-cluster bootstrap
intervals conditional on fitted models. Compare coverage before comparing
different pairs. Yeow's clone-based task requires independent code metrics
and clone labels; the software metrics adapter reports missing inputs when
these are absent.

The citation task also runs `citation_graph.py`, which joins annual graph
features through publication-to-repository implementation links. It compares
the same citation baseline with and without graph features on the same
graph-covered papers. The graph describes repository author teams, not the
paper citation network. The experiment reports MAE and Spearman correlation
by year and model. Coverage can be small. Extrapolated log predictions use
the maximum training count as an upper bound. This adaptation cannot
reproduce the original GitScholar result.

## External datasets

Two independent external experiments use the authors' released data:

- GitScholar: `gitscholar_external.py` predicts next-calendar-year citations
  of externally linked arXiv papers. It compares Ridge and histogram boosting
  with citation, author-count and GitHub activity features, with and without
  historical coauthor degree and strength. Each test year follows all training
  years. Repository links define a retrospective cohort and may come from later
  crawls. This selection limits prospective interpretation. Citation coverage
  through the supplied date is an assumption to verify against the source.
- Bhattarai et al.: `bhattarai_external.py` uses the released
  `detailed_commits_all.csv`. It classifies papers above the yearly citation
  90th percentile, with the original star-history filter. Logistic regression
  and random forest compare repository attributes, author graph features and
  their combination on identical stratified folds. Author names approximate
  identities. Graph edges use earlier years only. Citation counts and GitHub
  attributes are retrospective snapshots, so this experiment measures
  association, not a prospective forecast.

Run each script with `--download` to fetch its pinned public source. GitScholar
also requires `--observed-through YYYY-MM-DD` for the assumed observation
boundary. Both scripts accept `--data` and `--output`. The external runs
write metrics and manifests separately from PAUK results. Their targets,
samples and validation differ, so compare baseline versus graph within each
dataset. These adapters do not reproduce every model in the original papers.
