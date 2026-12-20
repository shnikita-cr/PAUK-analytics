"""Repository roles and scientific collaboration summaries."""

from collections import Counter

import networkx as nx
import pandas as pd


def repository_teams(data, coauthors, communities):
    teams, members, departments = [], [], []
    profiles = {}
    for node in data.by_label["GitHubProfile"]:
        login = data.nodes[node].get("login")
        if isinstance(login, str):
            profiles.setdefault(login.strip().lower(), []).append(node)
    person_logins = Counter(
        data.nodes[p]["github"].strip().lower() for p in data.by_label["Person"]
        if isinstance(data.nodes[p].get("github"), str) and data.nodes[p]["github"].strip()
    )
    for repo in sorted(data.by_label["Repository"]):
        a = data.repo_authors.get(repo, set())
        d = data.developers.get(repo, set())
        union = a | d
        coauthor_team = coauthors.subgraph(union)
        intersection = a & d
        counts = Counter()
        unknown_profiles = 0
        for person in sorted(union):
            login = data.nodes[person].get("github")
            known = (isinstance(login, str) and bool(login.strip())
                     and len(profiles.get(login.strip().lower(), [])) == 1
                     and person_logins[login.strip().lower()] == 1)
            unknown_profiles += int(not known)
            members.append({
                "repo_id": data.nodes[repo]["id"], "person_id": data.nodes[person]["id"],
                "author": person in a, "developer": person in d,
                "github_match": "unique_login" if known else "unknown",
                "person_group": data.groups[person],
            })
            for department in data.membership.get(person, set()):
                counts[(department, "author")] += int(person in a)
                counts[(department, "developer")] += int(person in d)
        for (department, role), count in sorted(counts.items()):
            if count:
                departments.append({"repo_id": data.nodes[repo]["id"], "department_id": data.nodes[department]["id"],
                                    "role": role, "people": count})
        teams.append({
            "repo_id": data.nodes[repo]["id"], "node_id": repo, "group": data.groups[repo],
            "authors": len(a), "developers": len(d), "intersection": len(intersection),
            "author_only": len(a - d), "developer_only": len(d - a), "union": len(union),
            "jaccard": len(intersection) / len(union) if union else None,
            "author_developer_share_pct": 100 * len(intersection) / len(a) if a else None,
            "developer_author_share_pct": 100 * len(intersection) / len(d) if d else None,
            "unknown_github_matches": unknown_profiles, "department_count": len({x[0] for x in counts}),
            "coauthor_density": nx.density(coauthor_team) if union else None,
            "coauthor_components": nx.number_connected_components(coauthor_team) if union else None,
            "coauthor_communities": len({communities[p] for p in union}),
            "stars_num": data.nodes[repo].get("stars_num"), "forks_num": data.nodes[repo].get("forks_num"),
        })
    return teams, members, departments


def author_roles(data):
    rows = []
    for e in data.edges:
        if e["relationship_type"] != "AUTHORED":
            continue
        a, b = e["source_id"], e["target_id"]
        if a not in data.by_label["Person"] or b not in data.by_label["Publication"]:
            continue
        p = e["properties"]
        rows.append({"person_id": data.nodes[a]["id"], "publication_id": data.nodes[b]["id"],
                     "position": p.get("position"), "is_corresponding": p.get("is_corresponding"),
                     "group": data.groups[a]})
    return pd.DataFrame(rows, columns=["person_id", "publication_id", "position", "is_corresponding", "group"])


def partnerships(graph, thresholds):
    rows = []
    for threshold in thresholds:
        edges = [(a, b) for a, b, e in graph.edges(data=True) if e["common_count"] >= threshold]
        rows.append({"threshold": threshold, "pairs": len(edges), "participants": len({n for e in edges for n in e})})
    return rows
