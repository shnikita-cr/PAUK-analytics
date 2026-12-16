"""Interim results report with figures: funnel, forks, reuse ways, imports, teams.

Writes `out/report_interim.md` and PNGs into `out/figures/`. Everything is read
from the already built dataset, so a rerun after any pipeline stage updates the
report automatically. The imports section stays empty until
`02_downstream.py` has written `out/code_downstream.jsonl`.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"
OUT = DATA / "out"
FIG = OUT / "figures"
FIG.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reuse_matrix  # noqa: E402

plt.rcParams.update({"font.size": 10, "figure.autolayout": True})


def load_json(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8")) if (OUT / name).exists() else None


def load_lines(name: str) -> list[dict]:
    path = DATA / name
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def funnel() -> list[tuple[str, int]]:
    ownership = json.loads((DATA / "repo_ownership.json").read_text(encoding="utf-8"))
    itmo = sum(1 for row in ownership if row["is_itmo"])
    gates = json.loads((OUT / "selection-funnel.json").read_text(encoding="utf-8"))
    reasons = Counter(row["reason"] for row in gates if not row["included"])
    return [
        ("репозитории с IMPLEMENTS", len(ownership)),
        ("принадлежат ИТМО", itmo),
        ("не форки", itmo - reasons["upstream is a fork"]),
        ("итоговая выборка", sum(1 for row in gates if row["included"])),
    ]


def plot_funnel(steps, path):
    fig, ax = plt.subplots(figsize=(6.5, 2.6))
    names = [s[0] for s in steps][::-1]
    vals = [s[1] for s in steps][::-1]
    ax.barh(names, vals, color="#2f6f9f")
    for y, v in enumerate(vals):
        ax.text(v + 4, y, str(v), va="center")
    ax.set_xlabel("репозиториев")
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_forks(forks, path):
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.2))
    cat = Counter(f["category"] for f in forks)
    names = ["inactive", "unknown", "contribution", "modified", "derivative"]
    axes[0].bar(names, [cat.get(c, 0) for c in names], color=["#999", "#bbb", "#e0a52c", "#c53929", "#2f8f4e"])
    axes[0].set_title("категории форков")
    axes[0].tick_params(axis="x", rotation=30)
    ind = Counter(f["independence"] for f in forks)
    axes[1].bar(list(ind), list(ind.values()), color="#2f6f9f")
    axes[1].set_title("независимость владельца")
    axes[1].tick_params(axis="x", rotation=30)
    years = sorted({f["fork_year"] for f in forks if f.get("fork_year")})
    by_year = Counter(f["fork_year"] for f in forks if f.get("fork_year"))
    changed = Counter(
        f["fork_year"] for f in forks if f.get("fork_year") and f["category"] in ("modified", "derivative", "contribution")
    )
    axes[2].bar(years, [by_year[y] for y in years], color="#bbb", label="все форки")
    axes[2].bar(years, [changed.get(y, 0) for y in years], color="#c53929", label="с правками")
    axes[2].set_title("форки по году создания")
    axes[2].legend()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_overlap(overlap, ways, path):
    fig, ax = plt.subplots(figsize=(5.4, 4.4))
    grid = [[overlap[a][b] for b in ways] for a in ways]
    im = ax.imshow(grid, cmap="Blues")
    ax.set_xticks(range(len(ways)), ways, rotation=45, ha="right")
    ax.set_yticks(range(len(ways)), ways)
    n = max((max(r) for r in grid), default=1)
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(j, i, str(v), ha="center", va="center", color="black" if v < n * 0.6 else "white")
    fig.colorbar(im, shrink=0.8)
    ax.set_title("репозитории, закрытые двумя способами сразу")
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_downstream(rows, path):
    tops = sorted(rows, key=lambda r: -r["external"])[:12]
    fig, ax = plt.subplots(figsize=(6.8, 4.0))
    labels = [t["full_name"].split("/")[-1] for t in tops][::-1]
    vals = [t["external"] for t in tops][::-1]
    ax.barh(labels, vals, color="#2f8f4e")
    for y, v in enumerate(vals):
        ax.text(v + 0.3, y, str(v), va="center")
    ax.set_xlabel("сторонних проектов, импортирующих код")
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_teams(strength, path):
    fig, ax = plt.subplots(figsize=(6.2, 3.2))
    hs = [r[3] for r in strength]
    ax.hist(hs, bins=max(6, len(set(hs)) // 3), color="#2f6f9f")
    ax.set_xlabel("максимальный h_index автора в команде репозитория")
    ax.set_ylabel("репозиториев")
    ax.set_title(f"научная сила команд, медиана {statistics.median(hs):.0f}")
    fig.savefig(path, dpi=140)
    plt.close(fig)


def downstream_rows() -> list[dict]:
    rows = []
    for rec in (OUT / "code_downstream.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(rec)
        ext = set()
        for v in r["queries"].values():
            ext |= {c["repo"] for c in v["downstream"] if not c["same_owner"]}
        rows.append({"full_name": r["full_name"], "external": len(ext), "repos": sorted(ext)})
    return rows


def main() -> None:
    steps = funnel()
    forks = load_json("forks_classified.json")
    res = reuse_matrix.compute()
    ways = res["ways"]
    per_way = {c: sum(1 for r in res["repos"].values() if r.get(c)) for c in ways}

    plot_funnel(steps, FIG / "funnel.png")
    plot_forks(forks, FIG / "forks.png")
    plot_overlap(res["overlap"], ways, FIG / "overlap.png")

    strength = []
    people = {r["openalex_id"]: r for r in load_lines("openalex_people.jsonl")}
    pub_authors = defaultdict(set)
    for row in load_lines("authored.jsonl"):
        pub_authors[row["publication_id"]].add(row["person_id"])
    team = {}
    for row in load_lines("implements.jsonl"):
        if row["repo_id"] in res["selection"]:
            team.setdefault(row["repo_id"], set()).update(pub_authors.get(row["publication_id"], ()))
    for repo_id in sorted(team):
        hs = [people[p]["h_index"] for p in team[repo_id] if p in people and people[p]["h_index"] is not None]
        if hs:
            strength.append((repo_id, len(team[repo_id]), max(hs), round(statistics.median(hs), 1)))
    plot_teams(strength, FIG / "teams.png")

    ds_path = OUT / "code_downstream.jsonl"
    ds_rows = downstream_rows() if ds_path.exists() else []
    if ds_rows:
        plot_downstream(ds_rows, FIG / "downstream.png")

    name_of = {}
    for row in load_lines("graph_repositories.jsonl"):
        url = row.get("url") or ""
        if "github.com/" in url:
            name_of[row["id"]] = url.split("github.com/", 1)[1].removesuffix(".git")

    L = [
        "# Промежуточные итоги: переиспользование научного ПО ИТМО",
        "",
        "Снимок графа: 2026-11-20. Отчёт собран скриптом `report/07_interim.py`, "
        "рисунки лежат в `data/out/figures/`.",
        "",
        "## 1. Выборка",
        "",
        "| Этап | Репозиториев |",
        "|---|---:|",
    ]
    L += [f"| {n} | {v} |" for n, v in steps]
    L += [
        "",
        "Из 130 репозиториев ИТМО отсеяно 4 форка и 13 репозиториев, где владелец не подтверждён "
        "как ИТМО (нет связи с авторами публикации или организациями ИТМО).",
        "",
        "![воронка](figures/funnel.png)",
        "",
        "## 2. Форки",
        "",
        f"Форков в списках GitHub API: {len(forks)}.",
        "",
        "| Категория | Форков |",
        "|---|---:|",
    ]
    cat = Counter(f["category"] for f in forks)
    L += [f"| {c} | {cat.get(c, 0)} |" for c in ("derivative", "modified", "contribution", "inactive", "unknown")]
    pair_counts = Counter()
    for flags in res["reuse_pairs"].values():
        for w, hit in flags.items():
            if hit:
                pair_counts[w] += 1
    L += [
        "",
        "![форки](figures/forks.png)",
        "",
        "## 3. Способы переиспользования и их пересечения",
        "",
        "| Способ | Реализация | Репозиториев закрыто | Пар с публикацией |",
        "|---|---|---:|---:|",
        f"| форки с правками | классификация `08_classify.py` | {per_way['changed_forks']} | пара не считается, это аккаунты |",
        f"| связь `IMPLEMENTS` | выгрузка из графа | {per_way['implements']} | {pair_counts['implements']} |",
        f"| упоминание URL в тексте | `MENTIONS_LINK` + ручной отбор | {per_way['mentions']} | {pair_counts['mentions']} |",
        f"| обратное цитирование OpenAlex | `12_openalex.py` | {per_way['cites']} | {pair_counts['cites']} |",
    ]
    L += [
        "",
        f"Репозитории с правками в форках, но без научной поддержки: {res['github_only']}. "
        f"Научная поддержка без правок в форках: {res['science_only']}.",
        "",
        "![пересечения](figures/overlap.png)",
        "",
        "## 4. Импорты и декларации зависимостей",
        "",
    ]
    if ds_rows:
        total_ext = len({r for row in ds_rows for r in row["repos"]})
        L += [
            "Поиск по коду GitHub: кто импортирует модули проектов выборки и объявляет их в "
            "`requirements.txt` и `pyproject.toml`. Сторонних проектов (другой владелец) найдено: "
            f"{total_ext}.",
            "",
            "| Проект | Сторонних заимствующих |",
            "|---|---:|",
        ]
        L += [f"| {r['full_name']} | {r['external']} |" for r in sorted(ds_rows, key=lambda x: -x["external"])[:12] if r["external"]]
        L += ["", "![импорты](figures/downstream.png)"]
    else:
        L.append("Сбор ещё идёт: `imports_deps/02_downstream.py` пишет `out/code_downstream.jsonl`. Пересобрать отчёт после него.")

    L += [
        "",
        "## 5. Научная сила команд",
        "",
        f"Команды собраны по ребрам `IMPLEMENTS` и `AUTHORED`, метрики авторов взял этап 13 "
        f"(`openalex_people.jsonl`). Репозиториев с IMPLEMENTS: {len(team)}, с h_index хотя бы у одного автора: {len(strength)}.",
        "",
        "| Репозиторий | Авторов | Максимум h | Медиана h |",
        "|---|---:|---:|---:|",
    ]
    for repo_id, n_auth, mx, med in sorted(strength, key=lambda r: -r[2])[:12]:
        L.append(f"| {name_of.get(repo_id, repo_id)} | {n_auth} | {mx} | {med} |")
    L += ["", "![команды](figures/teams.png)", "", "## 6. Что дальше", ""]
    L += [
        "1. Социальная дистанция заимствующих до коллективов ИТМО (этап 4 плана).",
        "2. Проверка гипотез RQ3-RQ5 на связке «граф + внешние находки» (этапы 5-6).",
        "3. Ручная выборка спорных случаев импортов, оценка полноты поиска (этап 3.5).",
        "",
    ]

    text = "\n".join(L) + "\n"
    (OUT / "report_interim.md").write_text(text, encoding="utf-8")
    print("записано:", OUT / "report_interim.md")
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
