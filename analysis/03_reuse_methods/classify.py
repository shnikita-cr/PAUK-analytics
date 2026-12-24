"""Classify forks, judge independence, and build the repository-year panel.

The category and independence labels decide what counts as reuse; the panel
turns the fork list into one row per repository and year, which the dataset
and the report both read.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import date

from config import ROOT, TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("03_reuse_methods")
OUT.mkdir(parents=True, exist_ok=True)

SOURCE_EXT = {
    ".py", ".pyx", ".ipynb", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".scala",
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".cu", ".f90", ".f", ".for",
    ".go", ".rs", ".rb", ".php", ".jl", ".r", ".m", ".swift", ".cs", ".sh", ".lua",
    ".sql", ".proto", ".v", ".sv", ".vhd", ".tex",
}
NON_CODE = re.compile(
    r"(^|/)(docs?|examples?/docs|\.github|tests?|test_data|benchmarks?|ci)(/|$)"
    r"|(^|/)(README|LICENSE|CHANGELOG|CONTRIBUTING|CITATION|AUTHORS|NOTICE|Makefile|Dockerfile"
    r"|\.gitignore|\.gitattributes|\.pre-commit-config\.yaml|requirements[\w.-]*\.txt"
    r"|environment\.ya?ml|setup\.cfg|pyproject\.toml|poetry\.lock|\.travis\.yml|tox\.ini)(\.|$|/)",
    re.IGNORECASE,
)
ITMO_TEXT = re.compile(r"(?<!\w)itmo(?!\w)", re.IGNORECASE)
NON_ITMO_ORG = re.compile(
    r"(university|universit|institute|inc\.?|ltd|llc|gmbh|corp|laboratory|lab\b|college|school)",
    re.IGNORECASE,
)
INDEPENDENT = frozenset({"external", "itmo_other_team"})
NON_FUNCTIONAL = re.compile(
    r"(^|/)(examples?|experiments?|cases?|tutorials?|docs?|tests?|test|benchmarks?|notebooks?)(/|$)",
    re.IGNORECASE,
)


def load_json(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load_lines(name: str):
    with (DATA / f"{name}.jsonl").open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def is_code_file(path: str) -> bool:
    lowered = path.lower()
    if NON_CODE.search(lowered):
        return False
    return Path(lowered).suffix in SOURCE_EXT


def is_functional_file(path: str) -> bool:
    """Code that carries the project's functionality, not experiments or docs."""
    lowered = path.lower()
    if not is_code_file(lowered):
        return False
    return not (Path(lowered).suffix == ".ipynb" or NON_FUNCTIONAL.search(lowered))


def year_of(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value[:4])
    except ValueError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed-through", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    repos = {row["repo_id"]: row for row in load_json("forks_by_repo.json")}
    compares = load_json("fork_compare.json")
    pulls = {(row["upstream"].casefold(), row["fork_owner"].casefold(), row["fork_name"].split("/")[-1].casefold()): row for row in load_json("fork_pulls.json")}
    owners = {(row["login"] or "").casefold(): row for row in load_json("fork_owners.json")}
    mongo_repos = {row["id"]: row for row in load_lines("repositories")}
    ownership = load_json("repo_ownership.json")
    itmo_repos = {row["id"]: row for row in ownership if row["is_itmo"]}
    pauk_logins = {row["github"].casefold() for row in load_lines("graph_persons_github") if row.get("github")}
    orgs = {
        item["login"].casefold()
        for item in json.loads(
            (ROOT / "analysis" / "itmo_github_orgs.json").read_text(encoding="utf-8")
        )["organizations"]
    }

    github_of_person = {
        row["id"]: row["github"].casefold() for row in load_lines("graph_persons_github") if row.get("github")
    }
    authored_by_pub: dict[str, set[str]] = defaultdict(set)
    for row in load_lines("authored"):
        login = github_of_person.get(row["person_id"])
        if login:
            authored_by_pub[row["publication_id"]].add(login)

    upstream_authors: dict[str, set[str]] = defaultdict(set)
    for repo_id, doc in mongo_repos.items():
        for pub_id in doc.get("publication_ids") or []:
            upstream_authors[repo_id] |= authored_by_pub.get(pub_id, set())

    # A repository counts as ITMO's own scientific code when it is not itself a
    # fork and repo_ownership marks its owner as ITMO by any of the collected
    # means. The strength of the owner mark is recorded per repository in
    # selection.json so that strict and broad samples stay comparable (RQ6).
    def owner_basis(repo_id: str) -> str:
        repo = itmo_repos[repo_id]
        if "org_catalog" in repo["itmo_sources"]:
            return "org_catalog"
        if repo["owner"] in upstream_authors.get(repo_id, set()):
            return "paper_author"
        return "login_or_profile"

    itmo_repos = {
        repo_id: repo
        for repo_id, repo in itmo_repos.items()
        if not (mongo_repos.get(repo_id) or {}).get("is_fork")
    }

    forks = []
    for row in compares:
        repo_id = row["repo_id"]
        doc = mongo_repos.get(repo_id) or {}
        owner = (row["fork_owner"] or "").casefold()
        status = row.get("status")
        ahead = row.get("ahead_by") or 0
        files = row.get("files") or []
        commits = row.get("commits") or []
        code_files = [f for f in files if is_code_file(f.get("filename") or "")]
        functional = [
            f for f in files
            if is_functional_file(f.get("filename") or "")
            and f.get("status") in ("added", "modified")
        ]
        functional_additions = sum(int(f.get("additions") or 0) for f in functional)
        own_commits = [c for c in commits if (c.get("login") or "").casefold() == owner]
        added = [f for f in code_files if f.get("status") == "added"]
        code_additions = sum(int(f.get("additions") or 0) for f in code_files)
        pull = pulls.get((row["upstream"].casefold(), owner, row["fork_name"].split("/")[-1].casefold())) or {}
        pull_items = pull.get("pulls") or []
        merged = [p for p in pull_items if p.get("merged_at")]
        open_pr = [p for p in pull_items if p.get("state") == "open"]

        first_commit = min(
            (c["date"] for c in own_commits if c.get("date") and row.get("fork_created_at")
             and c["date"] >= row["fork_created_at"]), default=None,
        )
        created_year = year_of(row.get("fork_created_at"))
        own_commit_year = year_of(first_commit)
        pr_created_years = {year_of(p.get("created_at")) for p in pull_items} - {None}
        pr_merged_years = {year_of(p.get("merged_at")) for p in merged} - {None}
        pr_created_year = min(pr_created_years) if pr_created_years else None
        pr_merged_year = min(pr_merged_years) if pr_merged_years else None
        flags = {
            "has_own_commits": bool(own_commits),
            "is_modified": status == 200 and bool(ahead and own_commits),
            "is_derivative": status == 200 and bool(ahead and own_commits and functional and functional_additions >= 20),
            "has_pr": bool(pull_items),
            "is_pr_merged": bool(merged),
        }
        change_year = None
        change_year_source = None
        if flags["is_modified"]:
            change_year = own_commit_year
            change_year_source = "own_commit" if own_commit_year else None
        event_year = min(
            (year for year in (created_year, own_commit_year, pr_created_year, pr_merged_year) if year is not None),
            default=None,
        )

        if status != 200:
            category, reason = "unknown", f"сравнение недоступно, HTTP {status}"
        elif not ahead:
            category, reason = "inactive", "нет коммитов сверх исходной ветки"
        elif pull_items:
            category = "contribution"
            state = "слит" if merged else "открыт" if open_pr else "закрыт"
            reason = f"есть pull request #{pull_items[0]['number']} ({state})"
        elif not own_commits:
            category, reason = "unknown", "расхождение есть, но коммитов владельца форка нет"
        elif functional and functional_additions >= 20:
            category = "derivative"
            reason = (
                f"собственных коммитов {len(own_commits)}, файлов функциональности {len(functional)}, "
                f"добавлено в них строк {functional_additions}"
            )
        else:
            category = "modified"
            reason = (
                f"собственных коммитов {len(own_commits)}, файлов кода {len(code_files)}, "
                f"функциональных правок {functional_additions}"
            )

        profile = (owners.get(owner) or {}).get("user") or {}
        login = profile.get("login") or ""
        is_bot = (
            profile.get("type") == "Bot"
            or login.endswith("[bot]")
            or owner.endswith("bot")
            or "bot" in owner
        )
        profile_text = " ".join(
            str(profile.get(key) or "") for key in ("company", "location", "bio", "name")
        )
        contributors = {(c or "").casefold() for c in doc.get("contributors") or []}
        if owner in contributors or owner in upstream_authors.get(repo_id, set()):
            independence = "internal"
            ind_reason = "владелец входит в исходную команду: участники репозитория или авторы публикаций"
        elif owner in pauk_logins or owner in orgs or "itmo" in owner or ITMO_TEXT.search(profile_text):
            independence = "itmo_other_team"
            ind_reason = "владелец связан с ИТМО по данным PAUK или профилю, но не участник исходной команды"
        elif is_bot:
            independence = "bot"
            ind_reason = "учётная запись автоматизирована"
        elif profile.get("company") and NON_ITMO_ORG.search(str(profile.get("company"))):
            independence = "external"
            ind_reason = f"профиль называет другую организацию: {profile['company']}"
        else:
            independence = "unknown"
            ind_reason = "сведений о принадлежности владельца нет"

        forks.append({
            "repo_id": repo_id,
            "upstream": row["upstream"],
            "upstream_owner": row["upstream_owner"],
            "fork_owner": row["fork_owner"],
            "fork_name": row["fork_name"],
            "fork_url": f"https://github.com/{row['fork_owner']}/{(row.get('fork_name') or '').split('/')[-1]}",
            "fork_created_at": row.get("fork_created_at"),
            "fork_pushed_at": row.get("fork_pushed_at"),
            "fork_year": created_year,
            "fork_created_year": created_year,
            "own_commit_year": own_commit_year,
            "pr_created_year": pr_created_year,
            "pr_merged_year": pr_merged_year,
            "change_year": change_year,
            "change_year_source": change_year_source,
            "event_year": event_year,
            **flags,
            "status": status,
            "ahead_by": ahead,
            "behind_by": row.get("behind_by"),
            "files_total": len(files),
            "code_files": [f.get("filename") for f in code_files],
            "code_additions": code_additions,
            "functional_files": [f.get("filename") for f in functional],
            "functional_additions": functional_additions,
            "added_files": len(added),
            "own_commits": len(own_commits),
            "first_own_commit": first_commit,
            "prs": pull_items,
            "pr_merged": bool(merged),
            "category": category,
            "category_reason": reason,
            "independence": independence,
            "independence_reason": ind_reason,
            "is_bot": is_bot,
        })

    (OUT / "classification_manifest.json").write_text(
        json.dumps({"observed_through": args.observed_through.isoformat()}, indent=2), encoding="utf-8")
    (stage_data("03_reuse_methods") / "selection.json").write_text(
        json.dumps(
            {
                "repo_ids": sorted(itmo_repos),
                "owner_basis": {repo_id: owner_basis(repo_id) for repo_id in itmo_repos},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (stage_data("03_reuse_methods") / "forks_classified.json").write_text(json.dumps(forks, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"selection repositories: {len(itmo_repos)}")
    print(f"forks: {len(forks)}")
    print("categories:", dict(Counter(f["category"] for f in forks)))
    print("independence:", dict(Counter(f["independence"] for f in forks)))
    deriv = [f for f in forks if f["category"] == "derivative"]
    print(f"derivative: {len(deriv)}")
    print("derivative independence:", dict(Counter(f["independence"] for f in deriv)))

    funnel = []
    for repo_id in repos:
        if repo_id in itmo_repos:
            reason = "included"
        elif (mongo_repos.get(repo_id) or {}).get("is_fork"):
            reason = "upstream is a fork"
        else:
            reason = "not in the ITMO ownership list"
        funnel.append({"repo_id": repo_id, "included": reason == "included", "reason": reason})
    for repo_id in sorted(set(itmo_repos) - set(repos)):
        funnel.append({"repo_id": repo_id, "included": False, "reason": "no fork list"})
    panel = []
    for repo_id, repo in itmo_repos.items():
        created = year_of((repos.get(repo_id) or {}).get("created_at"))
        created_status = "github_api"
        if created is None:
            created = year_of(repo.get("created_at"))
            created_status = "pauk_dump" if created is not None else None
        repo_forks = [f for f in forks if f["repo_id"] == repo_id]
        if created is None:
            observed = [f["event_year"] for f in repo_forks if f["event_year"] is not None]
            if observed:
                created = min(observed)
                created_status = "first_event"
        if created is None:
            funnel.append({"repo_id": repo_id, "included": False, "reason": "unknown creation date"})
            continue
        for year in range(created, args.observed_through.year + 1):
            target_observed = date(year + 1, 12, 31) <= args.observed_through
            in_year = [f for f in repo_forks if f["fork_created_year"] == year]
            changed = [
                f for f in repo_forks
                if (f["is_modified"] and f["change_year"] == year)
                or (f["has_pr"] and f["pr_created_year"] == year)
            ]
            derivatives = [f for f in changed if f["is_derivative"]]
            independent = [f for f in derivatives if f["independence"] in INDEPENDENT]
            contributions = [f for f in repo_forks if f["has_pr"] and f["pr_created_year"] == year + 1]
            merged = [f for f in repo_forks if f["is_pr_merged"] and f["pr_merged_year"] == year + 1]
            panel.append({
                "target_observed": target_observed,
                "repo_id": repo_id,
                "repo": f"{repo['owner']}/{repo['name']}",
                "year": year,
                "created": year == created,
                "created_year_status": created_status,
                "forks": len(in_year),
                "changed_forks": len(changed),
                "derivative_forks": len(derivatives),
                "independent_derivative_forks": len(independent),
                "target_next_year": int(any(
                    f["is_derivative"] and f["change_year"] == year + 1 for f in repo_forks
                )) if target_observed else None,
                "target_any_changed_next_year": int(any(
                    (f["is_modified"] and f["change_year"] == year + 1)
                    or (f["has_pr"] and f["pr_created_year"] == year + 1)
                    for f in repo_forks
                )) if target_observed else None,
                "target_contribution_next_year": int(bool(contributions)) if target_observed else None,
                "target_pr_merged_next_year": int(bool(merged)) if target_observed else None,
            })
    (stage_data("03_reuse_methods") / "panel.json").write_text(json.dumps(panel, ensure_ascii=False, indent=1), encoding="utf-8")
    (stage_data("03_reuse_methods") / "selection-funnel.json").write_text(json.dumps(funnel, ensure_ascii=False, indent=1), encoding="utf-8")
    positives = [p for p in panel if p["target_next_year"] == 1]
    print(f"panel rows: {len(panel)}; positive rows: {len(positives)}; repos with a positive year: {len({p['repo_id'] for p in positives})}")


if __name__ == "__main__":
    main()
