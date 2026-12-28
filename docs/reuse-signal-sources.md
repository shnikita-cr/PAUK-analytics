# Sources of reuse signals

Where each reuse signal comes from, which part GitHub computes for us, and which
routes no longer answer. Unless a line says otherwise, the numbers come from the
graph snapshot of 2026-12-16 and the reuse observations collected against it.

## Dated GitHub records

`analysis/03_reuse_methods/repository_events.py` reads seven endpoints for every
repository in the graph: forks, stars, default-branch commits, pull requests,
issues, releases and the recent activity feed. Each page holds 100 records. The
script writes one JSONL file per repository plus `manifest.json` with the capture
date. GitHub keeps no complete historical log behind these endpoints, so deleted
records, private activity and rewritten history move the counts.

`analysis/03_reuse_methods/run.py` sets the order of the steps, and the flag
`PAUK_COLLECT=1` turns collection on.

## Signals and their sources

| Output | Script | What it holds | Who computes the fact |
|---|---|---|---|
| `repository_events/manifest.json` | `repository_events.py` | seven dated record sets per repository | GitHub list endpoints, paged |
| `fork_signals.json` per repository | `full_fork_signals.py` | fork state: empty, touched, developed | GitHub compare endpoint |
| `code_downstream.jsonl` | `imports_deps/downstream.py` | repositories that import the module | GitHub code search |
| `pypi_names.json` | `imports_deps/pypi_names.py` | PyPI package that matches a repository | pypi.org JSON |
| `citation_coverage.json` | `openalex_citations.py` | citing works per publication | OpenAlex |
| `fedot_family_github.json` | `fedot/dependents.py` | named FEDOT repositories and their manifests | GitHub contents endpoint |
| `github_event_quality.csv` | `event_quality.py` | pagination status, missing dates, repeated ids | this project |

## What GitHub computes and what this project computes

Three places read repository files. None of them clones a repository or parses
source code, because the matching is already done when the answer arrives.

```python
# imports_deps/downstream.py keeps only the repository name from each hit
for it in payload.get("items") or []:
    name = it["repository"]["full_name"]
```

```python
# full_fork_signals.py sums additions of changed files the API already listed
files = payload.get("files") or []
additions = sum(int(f.get("additions") or 0) for f in files
                if f.get("status") in {"added", "modified"} and is_functional_file(f.get("filename") or ""))
```

```python
# fedot/dependents.py is the only place where file text arrives
content = base64.b64decode(payload.get("content") or "").decode("utf-8", "replace")
hits = [line.strip() for line in content.splitlines() if "fedot" in line.casefold()]
```

| Conclusion | Source of the fact |
|---|---|
| `target_import_hit` | a hit in GitHub code search for `"import mod"` and `"from mod import"` |
| `target_dependency_hit` | a hit in GitHub code search for `mod filename:requirements.txt` and `mod filename:pyproject.toml` |
| `target_modified_fork`, `target_derivative` | the `files[]` and `commits[]` fields of the compare answer |
| fedot lines in dependency manifests | file text from the contents endpoint |

`classify.py` decides whether a changed file carries project functionality from
its path and extension alone, without reading the file.

## Targets in stage 07

`analysis/07_prediction/matrix_sources.py` turns the signals into targets:

```python
SIGNALS = ("fork", "modified_fork", "derivative", "import_hit", "dependency_hit",
           "mention", "citation", "owner_commit")
```

Stage 07 adds `target_any_signal`, which is one when at least one other target is
one. `data/07_prediction/target_coverage.csv` from the last completed run:

| Target | Known | Positive | Negative |
|---|---|---|---|
| `target_fork` | 128 | 60 | 68 |
| `target_modified_fork` | 124 | 21 | 103 |
| `target_derivative` | 124 | 18 | 106 |
| `target_owner_commit` | 124 | 21 | 103 |
| `target_import_hit` | 26 | 26 | 0 |
| `target_dependency_hit` | 20 | 20 | 0 |
| `target_mention` | 442 | 255 | 187 |
| `target_citation` | 216 | 216 | 0 |
| `target_any_signal` | 275 | 275 | 0 |

`import_hit`, `dependency_hit`, `citation` and `any_signal` have no negative
rows: these collectors write only what they find, so a missing row means an
unknown, not a zero.

## Dependents are not in the API

Checked on 2026-12-29:

| Route | Answer |
|---|---|
| `/repos/aimclub/FEDOT/dependency-graph/dependents` | 404 |
| `/repos/requests/requests/dependency-graph/dependents` | 404 |
| `/repos/aimclub/FEDOT/dependency-graph/sbom` | 200 |

GitHub documents dependents, the repositories and packages that depend on a
repository, only for the dependency graph page at
`https://github.com/<owner>/<repo>/network/dependents`. Neither REST nor GraphQL
returns that list. The route `/dependency-graph/sbom` returns the other
direction: what the repository itself depends on.

So `fedot_dependents.json` cannot be rebuilt from the same route. Two sources
remain:

1. Code search, the way `imports_deps/downstream.py` already works:
   `fedot filename:requirements.txt`, `fedot filename:pyproject.toml`,
   `"from fedot import" language:python`.
2. The dependents page itself, `?dependent_type=REPOSITORY` for repositories
   that import the package and `?dependent_type=PACKAGE` for lockfile entries.
   The page is server-rendered HTML with no JSON route, so this needs an HTML
   parser.

Code search returns text matches, so comments and documentation mention fedot as
well as imports. The page separates repositories from packages, and it needs a
parser.

## GraphQL

GraphQL is a query language and a single endpoint for an API. A client sends one
POST with a query that names the fields it wants, and the answer repeats that
shape. GitHub serves it at `https://api.github.com/graphql`, authenticated with
the same token the REST calls use, and it counts against its own budget of 5,000
points per hour, separate from the REST core budget.

```python
import requests

query = """
query {
  rateLimit { limit remaining resetAt cost }
  repository(owner: "aimclub", name: "FEDOT") {
    nameWithOwner
    dependencyGraphManifests { totalCount }
  }
}
"""
answer = requests.post("https://api.github.com/graphql",
                       headers={"Authorization": f"Bearer {token}"},
                       json={"query": query}, timeout=40).json()
```

One request can carry nested fields that REST would need several calls to
collect. The schema is typed, and introspection describes it, so a client can
list the fields of a type instead of guessing. In GraphQL the repository type
has one field with "depend" in its name:

| Field | Meaning |
|---|---|
| `Repository.dependencyGraphManifests` | the manifests the repository itself carries, 15 for `aimclub/FEDOT` |

There is no dependents field. GraphQL gives the same direction as the REST
route `dependency-graph/sbom`, so it does not replace the dependents page.
