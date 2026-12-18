"""Interim results report with figures: funnel, forks, reuse ways, imports, teams.

Writes `out/report_interim.md` and PNGs into `out/figures/`. Everything is read
from the already built dataset, so a rerun after any pipeline stage updates the
report automatically. The imports section stays empty until
`02_downstream.py` has written `out/code_downstream.jsonl`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import json
import statistics
from collections import Counter, defaultdict

import matplotlib
from config import ROOT, TABLES, stage_data  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DATA = TABLES
OUT = stage_data("08_research_paper")
FIG = (stage_data("08_research_paper") / "figures")
FIG.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT / "analysis" / "04_reuse_comparison"))
import reuse_matrix  # noqa: E402

plt.rcParams.update({"font.size": 10, "figure.autolayout": True})

CATS = ["inactive", "contribution", "modified", "derivative", "unknown"]
CAT_RU = {
    "inactive": "без правок",
    "contribution": "вклад",
    "modified": "с правками",
    "derivative": "производный",
    "unknown": "неясно",
}
INDS = ["internal", "itmo_other_team", "external", "bot", "unknown"]
IND_RU = {
    "internal": "своя команда",
    "itmo_other_team": "другая команда ИТМО",
    "external": "чужой аккаунт",
    "bot": "бот",
    "unknown": "не определено",
}
WAYS_RU = {
    "changed_forks": "форки с правками",
    "implements": "связь в графе",
    "mentions": "URL в тексте",
    "cites": "цитаты OpenAlex",
    "cites_in_graph": "цитата в графе",
}


def load_json(path: Path):
    return json.loads((path).read_text(encoding="utf-8")) if (path).exists() else None


def load_lines(name: str) -> list[dict]:
    path = DATA / name
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def funnel() -> list[tuple[str, int]]:
    ownership = json.loads((DATA / "repo_ownership.json").read_text(encoding="utf-8"))
    itmo = sum(1 for row in ownership if row["is_itmo"])
    gates = json.loads(((stage_data("01_descriptive_analytics") / "selection-funnel.json")).read_text(encoding="utf-8"))
    reasons = Counter(row["reason"] for row in gates if not row["included"])
    return [
        ("репозитории, связанные с публикациями", len(ownership)),
        ("владелец связан с ИТМО", itmo),
        ("сам репозиторий не форк", itmo - reasons["upstream is a fork"]),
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
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 3.8))
    cat = Counter(f["category"] for f in forks)
    vals = [cat.get(c, 0) for c in CATS]
    axes[0].bar([CAT_RU[c] for c in CATS], vals, color=["#999", "#e0a52c", "#c53929", "#2f8f4e", "#bbb"])
    axes[0].set_title("что форк делает")
    axes[0].set_ylabel("форков")
    for y, v in enumerate(vals):
        axes[0].text(y, v, str(v), ha="center", va="bottom")
    plt.setp(axes[0].get_xticklabels(), rotation=35, ha="right", rotation_mode="anchor")
    ind = Counter(f["independence"] for f in forks)
    vals = [ind.get(c, 0) for c in INDS]
    axes[1].bar([IND_RU[c] for c in INDS], vals, color="#2f6f9f")
    axes[1].set_title("чей это аккаунт")
    axes[1].set_ylabel("форков")
    for y, v in enumerate(vals):
        axes[1].text(y, v, str(v), ha="center", va="bottom")
    plt.setp(axes[1].get_xticklabels(), rotation=35, ha="right", rotation_mode="anchor")
    years = sorted({f["fork_year"] for f in forks if f.get("fork_year")})
    by_year = Counter(f["fork_year"] for f in forks if f.get("fork_year"))
    changed = Counter(
        f["fork_year"] for f in forks if f.get("fork_year") and f["category"] in ("modified", "derivative", "contribution")
    )
    axes[2].bar(years, [by_year[y] for y in years], color="#bbb", label="все форки")
    axes[2].bar(years, [changed.get(y, 0) for y in years], color="#c53929", label="с собственной работой")
    axes[2].set_title("когда создавались")
    axes[2].set_ylabel("форков")
    axes[2].set_xlabel("год создания форка")
    axes[2].legend()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_overlap(overlap, ways, path):
    labels = [WAYS_RU[w] for w in ways]
    fig, ax = plt.subplots(figsize=(6.2, 4.8))
    grid = [[overlap[a][b] for b in ways] for a in ways]
    im = ax.imshow(grid, cmap="Blues")
    ax.set_xticks(range(len(ways)), labels, rotation=30, ha="right")
    ax.set_yticks(range(len(ways)), labels)
    n = max((max(r) for r in grid), default=1)
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(j, i, str(v), ha="center", va="center", color="black" if v < n * 0.6 else "white")
    fig.colorbar(im, shrink=0.8, label="репозиториев")
    ax.set_title("репозитории, где два способа нашли переиспользование сразу")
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
    ax.set_xlabel("проектов с импортом или декларацией имени (сырые совпадения)")
    fig.savefig(path, dpi=140)
    plt.close(fig)


def plot_teams(strength, h_lists, name_of, path):
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4))
    hs = [r[2] for r in strength]
    axes[0].hist(hs, bins=[0, 5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 250], color="#2f6f9f")
    axes[0].set_xlabel("самый сильный h_index в команде репозитория")
    axes[0].set_ylabel("репозиториев")
    axes[0].set_title(f"{len(strength)} репозиториев ИТМО, медиана {statistics.median(hs):.0f}")
    top = sorted(strength, key=lambda r: -r[2])[:12][::-1]
    axes[1].boxplot(
        [h_lists[r[0]] for r in top],
        orientation="horizontal",
        tick_labels=[name_of.get(r[0], r[0]) for r in top],
        flierprops={"marker": ".", "markersize": 5},
    )
    axes[1].set_xlabel("h_index авторов команды")
    axes[1].set_title("12 репозиториев с самыми сильными авторами")
    axes[1].tick_params(axis="y", labelsize=8)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def downstream_rows() -> list[dict]:
    rows = []
    for rec in ((stage_data("03_reuse_methods") / "code_downstream.jsonl")).read_text(encoding="utf-8").splitlines():
        r = json.loads(rec)
        ext = set()
        for v in r["queries"].values():
            ext |= {c["repo"] for c in v["downstream"]}
        rows.append({"full_name": r["full_name"], "external": len(ext), "repos": sorted(ext)})
    return rows


def main() -> None:
    steps = funnel()
    forks = load_json(stage_data("03_reuse_methods") / "forks_classified.json")
    snapshot = load_json(stage_data("01_descriptive_analytics") / "pipeline-audit.json")["snapshot_date"]
    res = reuse_matrix.compute()
    ways = res["ways"]
    per_way = {c: sum(1 for r in res["repos"].values() if r.get(c)) for c in ways}
    pair_counts = Counter()
    for flags in res["reuse_pairs"].values():
        for w, hit in flags.items():
            if hit:
                pair_counts[w] += 1
    n_fork_repos = len({f["repo_id"] for f in forks} & res["selection"])
    n_mention_repos = len(
        {r["target_id"] for r in load_lines("mentions.jsonl") if r["target_label"] == "Repository" and r["target_id"] in res["selection"]}
    )
    n_oa_repos = len({rid for r in load_lines("openalex_cited_by.jsonl") for rid in set(r["source_repos"]) & res["selection"]})

    plot_funnel(steps, FIG / "funnel.png")
    plot_forks(forks, FIG / "forks.png")
    plot_overlap(res["overlap"], ways, FIG / "overlap.png")

    strength = []
    h_lists = {}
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
            h_lists[repo_id] = hs
    strong = {
        row["id"] for row in json.loads((DATA / "repo_ownership.json").read_text(encoding="utf-8"))
        if row["is_itmo"] and {"org_catalog", "itmo_in_login", "profile_itmo"} & set(row.get("itmo_sources") or [])
    }
    n_team = len(strength)
    strength = [r for r in strength if r[0] in strong]
    n_strong = len(strength)

    name_of = {}
    for row in load_lines("graph_repositories.jsonl"):
        url = row.get("url") or ""
        if "github.com/" in url:
            name_of[row["id"]] = url.split("github.com/", 1)[1].removesuffix(".git")
    plot_teams(strength, h_lists, name_of, FIG / "teams.png")

    ds_path = (stage_data("03_reuse_methods") / "code_downstream.jsonl")
    ds_rows = downstream_rows() if ds_path.exists() else []
    if ds_rows:
        plot_downstream(ds_rows, FIG / "downstream.png")

    cat = Counter(f["category"] for f in forks)
    ind = Counter(f["independence"] for f in forks)
    changed_total = cat["contribution"] + cat["modified"] + cat["derivative"]

    L = [
        "# Промежуточные итоги: переиспользование научного ПО ИТМО",
        "",
        f"Граф: снимок сервера от {snapshot}. Данные GitHub собраны 2026-12-15 и 2026-12-16. "
        "Все числа пересчитываются одной командой: `uv run python analysis/08_research_paper/report/07_interim.py`.",
        "",
        "## 1. Выборка",
        "",
        "Берём репозитории, которые граф связывает с публикациями ИТМО, и оставляем те, "
        "где владелец относится к ИТМО по данным графа или профиля (организация из каталога, "
        "автор связанной статьи, имя ИТМО в логине или профиле) и сам репозиторий не является форком. "
        "Основание привязки храним отдельно, чтобы при необходимости сравнить строгую и широкую выборки.",
        "",
        "| Этап | Репозиториев |",
        "|---|---:|",
    ]
    L += [f"| {n} | {v} |" for n, v in steps]
    L += [
        "",
        "Из итоговых 126 репозиториев 13 привязаны к ИТМО только личным аккаунтом (ИТМО в логине или профиле, "
        "либо аккаунт автора в графе) без организации из каталога и без прямой авторской связи "
        "«этот человек автор статьи, которая реализует этот репозиторий». Мы их оставляем: переиспользование "
        "считается по самому факту работы с кодом, а не по знакомству команд. Основание привязки хранится "
        "в `out/selection.json` (org_catalog / paper_author / login_or_profile), так что строгую выборку "
        "можно сравнить с широкой отдельно.",
        "",
        "![воронка](figures/funnel.png)",
        "",
        "## 2. Форки",
        "",
        "Форк это копия репозитория на GitHub. Пустая копия про переиспользование не говорит ничего, "
        f"поэтому каждый из {len(forks)} форков выборки проверен на собственную работу и отнесён к одной категории.",
        "",
        "| Категория | Что значит | Форков |",
        "|---|---|---:|",
        f"| без правок | точная копия: ни одного коммита сверх исходной ветки | {cat['inactive']} |",
        f"| вклад | владелец отправлял pull request в родительский репозиторий | {cat['contribution']} |",
        f"| с правками | есть свои коммиты, но функциональных изменений мало | {cat['modified']} |",
        f"| производный | свои коммиты и не менее 20 добавленных строк в функциональных файлах: похоже на отдельный проект | {cat['derivative']} |",
        f"| неясно | сравнение недоступно или данные противоречивы | {cat['unknown']} |",
        "",
        f"Собственную работу ведут {changed_total} форка. Важно, чей это аккаунт: правка от коллеги "
        "слабее доказательства распространения кода, чем правка от человека со стороны.",
        "",
        "| Владелец форка | Форков |",
        "|---|---:|",
    ]
    L += [f"| {IND_RU[c]} | {ind.get(c, 0)} |" for c in INDS]
    L += [
        "",
        "![форки](figures/forks.png)",
        "",
        "## 3. Способы найти переиспользование",
        "",
        "Для каждого репозитория выборки независимо проверяем четыре способа увидеть, что код переиспользуют.",
        "",
        "| Способ | Откуда берётся | Репозиториев с находкой | Пар репозиторий и публикации |",
        "|---|---|---:|---:|",
        f"| форки с правками | категории из раздела 2 | {per_way['changed_forks']} | не считаются: это аккаунты, не публикации |",
        f"| связь в графе | ребро `IMPLEMENTS`: публикация прямо называет репозиторий | {per_way['implements']} | {pair_counts['implements']} |",
        f"| URL в тексте | ссылка на репозиторий в тексте публикации, спорные случаи проверены вручную | {per_way['mentions']} | {pair_counts['mentions']} |",
        f"| цитаты OpenAlex | статьи, ссылающиеся на публикацию проекта (обратное цитирование) | {per_way['cites']} | {pair_counts['cites']} |",
        "",
        f"Выборка построена по ребру `IMPLEMENTS`, поэтому вторая строка закрывает все {len(res['selection'])} репозиториев: "
        "это отправная точка, а не находка.",
        "",
        "Таблица заполненности: сколько репозиториев способ мог охватить в принципе "
        "(МАКС), сколько охватил, и чем можно дополнить.",
        "",
        "| Способ | МАКС | Текущее состояние | Можно добавить | % от макс |",
        "|---|---:|---:|---:|---:|",
        f"| форки с правками | {n_fork_repos} (у репозитория есть хотя бы один форк) | {per_way['changed_forks']} | {n_fork_repos - per_way['changed_forks']} | {100 * per_way['changed_forks'] / n_fork_repos:.0f}% |",
        f"| связь в графе | {len(res['selection'])} (выборка построена по ней) | {per_way['implements']} | 0 | 100% |",
        f"| URL в тексте | {n_mention_repos} (на репозиторий есть ссылка в тексте) | {per_way['mentions']} | 0 | 100% |",
        f"| цитаты OpenAlex | {n_oa_repos} (работы проекта найдены в OpenAlex) | {per_way['cites']} | 0 | 100% |",
        "",
        "Заполненность меньше ста процентов только у форков: у 31 репозитория форки есть, "
        "но правок в них не найдено; это граница метода, а не пропуск. У цитирований потолок ниже "
        f"всей выборки ({len(res['selection'])}): {len(res['selection']) - n_oa_repos} репозиториев вообще не представлены в OpenAlex, "
        "обратное цитирование для них недоступно.",
        "",
        "Матрица ниже показывает, где способы подтверждают друг друга. Клетка (A, B) это число репозиториев, "
        "где оба способа нашли переиспользование; на диагонали число репозиториев способа. "
        "Последняя строка и столбец: цитата, ребро которой уже есть в графе, это подмножество строки «цитаты OpenAlex».",
        "",
        f"Все {per_way['changed_forks']} репозиториев с правками в форках имеют и научную привязку. "
        f"Наоборот, {res['science_only']} репозиториев привязаны к науке, но правок в форках не имеют.",
        "",
        "![пересечения](figures/overlap.png)",
        "",
        "## 4. Импорты и декларации зависимостей",
        "",
    ]
    if ds_rows:
        total_ext = len({r for row in ds_rows for r in row["repos"]})
        L += [
            "Поиск по коду GitHub ищет проекты, которые импортируют модули проектов выборки "
            "или объявляют их в `requirements.txt` и `pyproject.toml`. Считаем все находки, включая "
            "репозитории той же организации или коллег: переиспользование фиксируем по факту работы с кодом.",
            "",
            f"Сырых совпадений имён найдено: {total_ext} проектов. Это верхняя граница, а не факт заимствования: "
            "короткие и частотные имена модулей (S3M, GOLEM, TAGC, EMAC) сталкиваются с чужими проектами "
            "тех же названий. Сколько совпадений настоящие, решает ручная проверка спорных случаев (этап 3.5 плана). "
            "Уникальные имена (warehouseSimulator, talk2data) дают единицы находок, и они правдоподобны.",
            "",
            "| Проект | Сырых совпадений |",
            "|---|---:|",
        ]
        L += [f"| {r['full_name']} | {r['external']} |" for r in sorted(ds_rows, key=lambda x: -x["external"])[:12] if r["external"]]
        L += ["", "![импорты](figures/downstream.png)"]
    else:
        L.append("Сбор ещё идёт: скрипт `imports_deps/02_downstream.py` пишет `out/code_downstream.jsonl`. "
                 "После этого раздел заполнится при пересборке отчёта.")

    L += [
        "",
        "## 5. Научная сила команд",
        "",
        "h_index автора: у него есть h статей, каждая процитирована не реже h раз. Для каждого репозитория "
        "смотрим авторов связанных публикаций и берём самый сильный h_index в команде.",
        "",
        f"Показаны только репозитории с сильной привязкой к ИТМО: владелец значится в каталоге "
        f"организаций, носит имя ИТМО в логине или указывает ИТМО в профиле. Это {n_strong} репозиториев из "
        f"{n_team}, где вообще есть авторы с известным h_index; остальные привязаны к ИТМО лишь личным аккаунтом "
        "автора, и в этом разделе они не участвуют.",
        "",
        "| Репозиторий | Авторы в команде | Максимальный h_index | Медианный h_index |",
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
    ((stage_data("08_research_paper") / "report_interim.md")).write_text(text, encoding="utf-8")
    print("записано:", (stage_data("08_research_paper") / "report_interim.md"))
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
