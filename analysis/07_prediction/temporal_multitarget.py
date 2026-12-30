"""Evaluate dated outcomes with expanding windows and snapshot outcomes with stratified folds."""
import argparse
from collections import defaultdict
from datetime import date

import pandas as pd
from feature_matrix import OUT
from historical_graph import GRAPH_FIELDS, annual_features
from matrix_sources import STAGE, read_json, read_lines, signal_records, sources

TEMPORAL_GROUPS = {
    "scientometrics": ["publication_count", "publication_year_span"],
    "github": ["age_years", "forks_to_year", "commits_to_year", "stars_to_year"],
    "graph": GRAPH_FIELDS,
    "topic": ["topic_profile", "topic_count", "topic_entropy", "topic_ai_share", "topic_coverage"],
    "people": ["author_count"],
    "text": ["title_words", "title_text"],
}


def historical_rows(data, through, cache=None, stage02=None):
    """Use publication years and dated events only. Missing coverage remains missing."""
    signals = signal_records(data)
    pubs = {p["id"]: p for p in data["publications"]}
    links, authors = defaultdict(set), defaultdict(set)
    for r in data["implements"]:
        links[r["repo_id"]].add(r["publication_id"])
    for r in data["authored"]:
        authors[r["publication_id"]].add(r["person_id"])
    pub_years = defaultdict(list)
    for pid, pub in pubs.items():
        if pub.get("year"):
            pub_years[int(pub["year"])].append(pid)
    repos = {r["id"]: r for r in data["repositories"]}
    stars = {r["repo_id"]: r for r in data["stars"]}
    lists = {r["repo_id"]: r for r in data["fork_lists"]}
    manifest_path = STAGE / "repository_events" / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else []
    captures = {(r["repo_id"], r.get("kind")): r for r in manifest}
    from cache import digest

    dated = {}
    citation_path = STAGE / "citation_coverage.json"
    citation_rows = read_json(citation_path) if citation_path.exists() else []
    citation_dates = {r["source"]: r["captured_at"][:10] for r in citation_rows if r.get("dated_complete")}
    citations = defaultdict(dict)
    for citation in data["citations"]:
        if citation.get("year"):
            citations[citation["source"]][citation["citing_id"]] = int(citation["year"])
    rows = []
    for rid in repos:
        for kind in ("fork", "commit", "star"):
            cap = captures.get((rid, kind), {})
            if cap.get("complete") and (cap.get("captured_at") or "")[:10] >= through.isoformat():
                dated[rid, kind] = [int(r["created_at"][:4]) for r in
                                     read_lines(STAGE / "repository_events" / digest(rid) / f"{kind}.jsonl")
                                     if r.get("created_at")]
    derivatives = defaultdict(list)
    for record in data["classified"]:
        if record.get("is_derivative") and record.get("first_own_commit"):
            derivatives[record["repo_id"]].append(int(record["first_own_commit"][:4]))

    def creation_date(rid, repo):
        # The graph node stores import time; dated captures hold the real creation date.
        path = STAGE / "repository_events" / digest(rid) / "repository.json"
        meta = (read_json(path).get("fields") or {}) if path.exists() else {}
        return meta.get("created_at") or lists.get(rid, {}).get("created_at") or repo.get("created_at")

    created_dates = {rid: creation_date(rid, repo) for rid, repo in repos.items()}
    born_years = [int(created[:4])
                  for created in created_dates.values() if created]
    last_year = through.year - (1 if (through.month, through.day) == (12, 31) else 2)
    years = range(min(born_years, default=last_year), last_year + 1)
    for year, annual in annual_features(data, years, cache, stage02=stage02):
        annual = annual.set_index("repo_id").to_dict("index")
        for rid in repos:
            created = created_dates[rid]
            if not created or int(created[:4]) > year:
                continue
            _, events, coverage = signals[rid]
            coverage = coverage.copy()
            coverage["citation"] = bool(links[rid]) and all(
                citation_dates.get(pid, "") >= through.isoformat() for pid in links[rid])
            dates = {k: [int(v[:4]) for v in values] for k, values in events.items()}
            for kind in ("fork", "commit", "star"):
                if (rid, kind) in dated:
                    dates[kind] = dated[rid, kind]
                    coverage[kind] = True
            star = stars.get(rid, {})
            star_years = {int(k): v for k, v in star.get("stars_by_year", {}).items()}
            star_ok = (star.get("status") == 200 and star.get("history_sum") == star.get("current_stars")
                       and (star.get("captured_at") or "")[:10] >= f"{year}-12-31")
            papers = [pubs[p] for p in links[rid] if p in pubs and pubs[p].get("year")
                      and int(pubs[p]["year"]) <= year]
            people = set().union(*(authors[p["id"]] for p in papers)) if papers else set()
            years = [int(p["year"]) for p in papers]
            title = " ".join(str(p.get("title") or "") for p in papers).strip()
            row = {"repo_id": rid, "year": year, "age_years": year - int(created[:4]),
                   "forks_to_year": sum(y <= year for y in dates.get("fork", [])) if coverage.get("fork") else None,
                   "commits_to_year": sum(y <= year for y in dates.get("commit", [])) if coverage.get("commit") else None,
                   "stars_to_year": sum(v for y, v in star_years.items() if y <= year) if star_ok else (sum(y <= year for y in dates["star"]) if coverage.get("star") else None),
                   "publication_count": len(papers), "publication_year_span": max(years) - min(years) if years else None,
                   "citations_to_year": (sum(sum(y <= year for y in citations[p["id"]].values()) for p in papers)
                                         if papers and all(citation_dates.get(p["id"], "") >= f"{year}-12-31"
                                                           for p in papers) else None),
                   **annual.get(rid, {}),
                   "author_count": len(people), "title_text": title, "title_words": len(title.split()) if title else None}
            for kind in ("fork", "modified_fork", "owner_commit", "mention", "citation"):
                # Citation coverage lacks successful empty queries. Publication year is a retrospective proxy.
                label = "modified_fork_first_commit_proxy" if kind == "modified_fork" else kind
                row[f"target_{label}"] = (int(year + 1 in dates.get(kind, []))
                                          if coverage.get(kind) else None)
            if coverage.get("modified_fork"):
                first = [int(v[:4]) for v in events.get("derivative", [])] or derivatives[rid]
                row["target_derivative_first_commit_proxy"] = int(year + 1 in first)
            else:
                row["target_derivative_first_commit_proxy"] = None
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed-through", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    from feature_matrix import snapshot_tables
    from research_experiments import evaluate_experiments

    graph, _ = snapshot_tables()
    frame = historical_rows(sources(), args.observed_through, OUT / ".cache" / "annual_graph", stage02=graph)
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT / "temporal_dataset.csv", index=False)
    from research_experiments import GROUPS

    feature_coverage = []
    for year, part in frame.groupby("year"):
        for group, fields in GROUPS.items():
            for field in fields:
                feature_coverage.append({"year": year, "group": group, "feature": field,
                                         "rows": len(part), "known": int(part[field].notna().sum())})
    pd.DataFrame(feature_coverage).to_csv(OUT / "temporal_feature_coverage.csv", index=False)
    metrics, predictions, coverage = evaluate_experiments(frame)
    metrics.to_csv(OUT / "temporal_metrics.csv", index=False)
    predictions.to_csv(OUT / "temporal_predictions.csv", index=False)
    coverage.to_csv(OUT / "temporal_coverage.csv", index=False)
    print(f"Temporal rows: {len(frame)}, evaluations: {len(metrics)}")


if __name__ == "__main__":
    main()
