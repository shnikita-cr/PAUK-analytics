"""Build the full scientific answer notebook from local artifacts.

Run:
  uv run python analysis/08_research_paper/report/10_notebook.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
from textwrap import dedent

import nbformat
from config import ROOT, stage_data  # noqa: E402
from nbclient import NotebookClient

OUT = stage_data("08_research_paper")
NB = ROOT / "analysis" / "08_research_paper" / "pauk_scientific_answers.ipynb"


def md(text: str):
    return nbformat.v4.new_markdown_cell(dedent(text).strip("\n") + "\n")


def code(text: str):
    return nbformat.v4.new_code_cell(dedent(text).strip("\n") + "\n")


CELLS = [
    md("""\
    # Ответы на аналитические научные вопросы PAUK-analytics

    Блокнот даёт полный ответ по вопросам 1-37 из `local-instructions/00_Порядок_работы.md`.
    Для каждого вопроса указаны статус, метод, источник, найденные значения, ограничение и следующий шаг.
    Живой сервер не использовался: все числа получены из локальных выгрузок `data/` и артефактов `data/<stage>/`.

    Статусы:

    - `посчитано` : есть число или таблица по локальным данным;
    - `частично` : есть часть данных или косвенный показатель;
    - `не посчитано` : нужен новый расчёт или сбор.

    Правила счёта:

    - `IMPLEMENTS`, релевантные URL в текстах, обратные цитирования OpenAlex, правки в форках и непроверенные совпадения поиска кода GitHub хранятся раздельно;
    - способы не складываются без удаления повторов;
    - непроверенное совпадение поиска кода GitHub является верхней границей, а не установленным заимствованием;
    - `unknown` не относится ни к внутренним, ни к внешним заимствованиям;
    - объект анализа: 126 репозиториев ИТМО из выборки `selection.json`; внешние репозитории (крупные фреймворки вроде PyTorch, случайные совпадения поиска кода) не исследуются сами по себе, а учитываются только как акторы переиспользования ИТМО-проектов.
    """),
    md("""\
    ## 0. Источники, выборка и границы

    Ячейка ниже загружает локальные артефакты и показывает границы выборки. Все последующие таблицы считаются из этих же объектов, без ручных правок чисел.
    """),
    code("""\
    from __future__ import annotations

    import json
    import statistics
    import sys
    from collections import Counter, defaultdict
    from itertools import combinations
    from pathlib import Path

    import matplotlib.pyplot as plt
    import networkx as nx
    import numpy as np
    import pandas as pd
    from IPython.display import Markdown, display
    from matplotlib.colors import LinearSegmentedColormap
    from scipy.stats import gaussian_kde, spearmanr

    pd.set_option("display.max_colwidth", 160)

    ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "config.toml").exists())
    sys.path.insert(0, str(ROOT / "analysis" / "common"))
    from config import TABLES, stage_data
    DATA = TABLES
    OUT = stage_data("08_research_paper")

    sys.path.insert(0, str(ROOT / "analysis" / "04_reuse_comparison"))
    from reuse_matrix import compute  # noqa: E402


    def jload(path: Path):
        return json.loads(path.read_text(encoding="utf-8"))


    def jlines(path: Path) -> list[dict]:
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]


    def pct(num: int, den: int) -> str:
        return "0.0%" if den == 0 else f"{100 * num / den:.1f}%"


    def dist(vals: list[int]) -> dict:
        if not vals:
            return {"n": 0, "mean": 0, "median": 0, "p90": 0, "p95": 0, "max": 0, "zero": 0}
        s = sorted(vals)
        n = len(s)
        return {
            "n": n,
            "mean": round(statistics.mean(s), 2),
            "median": float(statistics.median(s)),
            "p90": s[int(0.9 * (n - 1))],
            "p95": s[int(0.95 * (n - 1))],
            "max": max(s),
            "zero": sum(v == 0 for v in s),
        }


    def share_top(vals: list[int], frac: float) -> float:
        vals = sorted(vals, reverse=True)
        total = sum(vals)
        if total == 0:
            return 0.0
        n = max(1, round(len(vals) * frac))
        return 100 * sum(vals[:n]) / total


    MONO = LinearSegmentedColormap.from_list("mono", ["#dbe9f6", "#08306b"])


    def density_keep(values: list, floor: float = 0.05) -> np.ndarray:
        # Keep points whose kernel density is at least 5% of the peak: this drops
        # sparse-tail outliers without cutting the whole upper tail of a skewed metric
        # the way an IQR fence does.
        arr = np.asarray(values, dtype=float)
        if arr.size == 0 or float(arr.std()) == 0.0:
            return np.ones(arr.size, dtype=bool)
        dens = gaussian_kde(arr)(arr)
        return dens >= floor * dens.max()


    def force_atlas_2(nodes: list[str], edges: dict, n_iter: int = 250, seed: int = 7):
        graph = nx.Graph()
        graph.add_nodes_from(nodes)
        node_set = set(nodes)
        for (left, right), weight in edges.items():
            if left in node_set and right in node_set:
                graph.add_edge(left, right, weight=max(1, int(weight)))
        # linlog and gravity keep dense chains from collapsing into a strip and pull isolated nodes back.
        return nx.forceatlas2_layout(graph, max_iter=n_iter, weight="weight", seed=seed,
                                     linlog=True, strong_gravity=True)


    def trimmed(values: list):
        arr = np.asarray(values, dtype=float)
        if arr.size == 0:
            return [], 0
        keep = density_keep(arr)
        kept = [float(value) for value, flag in zip(arr, keep) if flag]
        return kept, int(arr.size - len(kept))


    def pair_hist(name: str, values: list, bins: int = 14, unit: str = "значение") -> None:
        kept, dropped = trimmed(values)
        fig, axes = plt.subplots(1, 2, figsize=(11.5, 3.9))
        axes[0].hist(values, bins=bins, alpha=0.85, color="steelblue")
        axes[0].set_title(f"{name}: все значения")
        axes[0].set_ylabel("объектов")
        axes[0].annotate(f"макс {max(values):g}", xy=(0.98, 0.9), xycoords="axes fraction", ha="right", fontsize=9)
        axes[1].hist(kept, bins=max(4, bins // 2), alpha=0.85, color="seagreen")
        axes[1].set_title(f"{name}: убрано {dropped} выбросов по плотности")
        axes[1].set_xlabel(unit)
        axes[1].set_ylabel("объектов")
        plt.tight_layout()
        plt.show()


    def pair_scatter(x: list, y: list, xlabel: str, ylabel: str, title: str) -> None:
        mask = density_keep(x) & density_keep(y)
        dropped = int(np.count_nonzero(~mask))
        fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4))
        axes[0].scatter(x, y, alpha=0.6, s=28)
        axes[0].set_title(f"{title}: все значения")
        axes[1].scatter(np.asarray(x)[mask], np.asarray(y)[mask], alpha=0.7, s=28, color="seagreen")
        axes[1].set_title(f"{title}: убрано {dropped} выбросов по плотности")
        for ax in axes:
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
        plt.tight_layout()
        plt.show()


    def clean_scatter(ax, x: list, y: list) -> int:
        # Scatter with density-based outlier cleaning; returns the dropped count.
        mask = density_keep(x) & density_keep(y)
        ax.scatter(np.asarray(x)[mask], np.asarray(y)[mask], alpha=0.65, s=30, color="seagreen")
        return int(np.count_nonzero(~mask))


    def md_table(headers: list[str], rows: list[list[object]]) -> str:
        head = "| " + " | ".join(headers) + " |"
        sep = "| " + " | ".join(["---"] * len(headers)) + " |"
        body = ["| " + " | ".join(str(x) for x in row) + " |" for row in rows]
        return "\\n".join([head, sep, *body])


    def show_table(title: str, headers: list[str], rows: list[list[object]]) -> None:
        display(Markdown(f"### {title}\\n\\n" + md_table(headers, rows)))


    QUESTION_META = {
        1: ("счёт id в выгрузке и выборке", "graph_repositories.jsonl, selection.json"),
        2: ("счёт рёбер IMPLEMENTS и релевантных URL", "implements.jsonl, mentions.jsonl"),
        3: ("описательные статистики по рёбрам IMPLEMENTS", "implements.jsonl"),
        4: ("авторы по IMPLEMENTS, разработчики по contributors", "authored.jsonl, repo_ownership.json, graph_persons_github.jsonl"),
        5: ("сопоставление авторов с подразделениями", "authored.jsonl, person_departments.jsonl"),
        6: ("корреляция Спирмена", "graph_repositories.jsonl, implements.jsonl, authored.jsonl, openalex_cited_by.jsonl"),
        7: ("доли нулей, top-10%, кривые Лоренца", "graph_repositories.jsonl, implements.jsonl, authored.jsonl"),
        8: ("проверка наличия проекции репозиторий-репозиторий", "implements.jsonl, authored.jsonl"),
        9: ("проверка мер посредничества", "authored.jsonl, selection.json"),
        10: ("проверка компонент связности", "implements.jsonl, authored.jsonl"),
        11: ("проверка сообществ по рёбрам", "graph_repositories.jsonl"),
        12: ("списки соавторов по проекту", "authored.jsonl, implements.jsonl"),
        13: ("проверка расстояний между группами", "authored.jsonl, person_departments.jsonl"),
        14: ("проверка центральностей людей", "repo_ownership.json, authored.jsonl"),
        15: ("Jaccard множеств авторов и разработчиков", "authored.jsonl, repo_ownership.json, graph_persons_github.jsonl"),
        16: ("число репозиториев на автора", "implements.jsonl, authored.jsonl"),
        17: ("сравнение счётчиков без корреляции", "implements.jsonl, repo_ownership.json"),
        18: ("проверка пар соавторства и разработки", "authored.jsonl, repo_ownership.json"),
        19: ("размеры команд и подразделений", "authored.jsonl, person_departments.jsonl"),
        20: ("проверка межсообщественных связей", "authored.jsonl, person_departments.jsonl"),
        21: ("счёт IMPLEMENTS и релевантных URL", "implements.jsonl, mentions.jsonl"),
        22: ("обратные цитирования OpenAlex", "openalex_cited_by.jsonl, publications.jsonl"),
        23: ("проверка разметки контекста цитирования", "openalex_cited_by.jsonl"),
        24: ("пересечение авторов и подразделений", "openalex_cited_by.jsonl, authored.jsonl, person_departments.jsonl"),
        25: ("разница годов публикации", "openalex_cited_by.jsonl, publications.jsonl"),
        26: ("корреляция Спирмена", "graph_repositories.jsonl, openalex_cited_by.jsonl"),
        27: ("классификация форков по правкам", "forks_classified.json, fork_compare.json"),
        28: ("непроверенные совпадения поиска кода GitHub", "code_downstream.jsonl"),
        29: ("поиск имён на PyPI", "pypi_names.json"),
        30: ("косвенная оценка по цитирующим работам и URL", "openalex_cited_by.jsonl, mentions.jsonl"),
        31: ("пересечение флагов по репозиториям", "reuse_matrix.compute, selection.json"),
        32: ("классификация владельцев форков", "forks_classified.json"),
        33: ("проверка сопоставления акторов", "forks_classified.json, openalex_cited_by.jsonl"),
        34: ("проверка сообществ и событий", "authored.jsonl, forks_classified.json"),
        35: ("агрегат по коллективу заимствующего", "forks_classified.json"),
        36: ("проверка центральностей команд", "authored.jsonl, forks_classified.json"),
        37: ("проверка нормализованных пар", "code_downstream.jsonl, forks_classified.json"),
    }

    def show_answers(title: str, headers: list[str], rows: list[list[object]]) -> None:
        extended = headers[:3] + ["Метод", "Источник"] + headers[3:]
        enriched = [row[:3] + list(QUESTION_META[int(row[0])]) + row[3:] for row in rows]
        show_table(title, extended, enriched)


    selection = jload((stage_data("01_descriptive_analytics") / "selection.json"))
    sel_ids = set(selection["repo_ids"])
    owner_basis = selection.get("owner_basis", {})

    repos = {row["id"]: row for row in jlines(DATA / "graph_repositories.jsonl")}
    ownership = {row["id"]: row for row in jload(DATA / "repo_ownership.json")}
    implements = jlines(DATA / "implements.jsonl")
    mentions = jlines(DATA / "mentions.jsonl")
    authored = jlines(DATA / "authored.jsonl")
    persons = {row["id"]: row for row in jlines(DATA / "persons.jsonl")}
    persons_github = jlines(DATA / "graph_persons_github.jsonl")
    person_departments = jlines(DATA / "person_departments.jsonl")
    publications = {row["id"]: row for row in jlines(DATA / "publications.jsonl")}
    cited_by = jlines(DATA / "openalex_cited_by.jsonl")
    forks = jload((stage_data("03_reuse_methods") / "forks_classified.json"))
    pypi_names = jload((stage_data("03_reuse_methods") / "pypi_names.json"))
    code_hits = jlines((stage_data("03_reuse_methods") / "code_downstream.jsonl"))
    audit = jload((stage_data("01_descriptive_analytics") / "pipeline-audit.json"))
    matrix = compute()

    owners = {
        (repos.get(rid, {}).get("owner_login") or ownership.get(rid, {}).get("owner_login") or "").lower()
        for rid in sel_ids
    } - {""}

    pubs_by_repo = defaultdict(set)
    for row in implements:
        if row["repo_id"] in sel_ids:
            pubs_by_repo[row["repo_id"]].add(row["publication_id"])

    authors_by_pub = defaultdict(set)
    for row in authored:
        authors_by_pub[row["publication_id"]].add(row["person_id"])

    authors_by_repo = {
        rid: set().union(*(authors_by_pub.get(pub, set()) for pub in pubs))
        for rid, pubs in pubs_by_repo.items()
    }
    for rid in sel_ids:
        authors_by_repo.setdefault(rid, set())

    login_to_person = defaultdict(set)
    for row in persons_github:
        if row.get("github"):
            login_to_person[str(row["github"]).lower()].add(row["id"])

    developers_by_repo = {}
    for rid in sel_ids:
        found = set()
        for login in ownership.get(rid, {}).get("contributors") or []:
            found |= login_to_person.get(str(login).lower(), set())
        developers_by_repo[rid] = found

    dept_by_person = defaultdict(set)
    for row in person_departments:
        if row.get("person_id") and row.get("department_id"):
            dept_by_person[row["person_id"]].add(row["department_id"])

    depts_by_repo = {
        rid: set().union(*(dept_by_person.get(person, set()) for person in people))
        for rid, people in authors_by_repo.items()
    }

    mention_repos = {
        row["target_id"]
        for row in mentions
        if row["target_label"] == "Repository" and row.get("is_relevant")
    }
    mention_pairs = sum(
        1
        for row in mentions
        if row["target_label"] == "Repository"
        and row.get("is_relevant")
        and row["target_id"] in sel_ids
    )

    citing_by_repo = defaultdict(set)
    for row in cited_by:
        for rid in set(row.get("source_repos") or []) & sel_ids:
            if row.get("citing_id"):
                citing_by_repo[rid].add(row["citing_id"])
    citing_works = set().union(*citing_by_repo.values()) if citing_by_repo else set()

    changed_forks = [row for row in forks if row["category"] in ("derivative", "modified", "contribution")]
    fork_cat = Counter(row["category"] for row in forks)
    fork_owner = Counter(row["independence"] for row in forks)
    changed_owner = Counter(row["independence"] for row in changed_forks)
    repos_with_forks = {row["repo_id"] for row in forks} & sel_ids
    repos_changed_forks = {row["repo_id"] for row in changed_forks} & sel_ids

    hits_by_repo = {}
    for row in code_hits:
        external = set()
        for query in row["queries"].values():
            for hit in query.get("downstream", []):
                external.add(hit["repo"])
        hits_by_repo[row["repo_id"]] = external
    all_external = set().union(*hits_by_repo.values()) if hits_by_repo else set()
    hit_repos = {rid for rid, external in hits_by_repo.items() if external}

    stars = [int(repos.get(rid, {}).get("stars_num") or 0) for rid in sel_ids]
    fork_nums = [int(repos.get(rid, {}).get("forks_num") or 0) for rid in sel_ids]
    pub_counts = [len(pubs_by_repo.get(rid, set())) for rid in sel_ids]
    author_counts = [len(authors_by_repo.get(rid, set())) for rid in sel_ids]
    dev_counts = [len(developers_by_repo.get(rid, set())) for rid in sel_ids]
    dept_counts = [len(depts_by_repo.get(rid, set())) for rid in sel_ids]
    mention_flags = [int(rid in mention_repos) for rid in sel_ids]
    cite_counts = [len(citing_by_repo.get(rid, set())) for rid in sel_ids]

    basis_counts = Counter(owner_basis.get(rid, "unknown") for rid in sel_ids)
    basis_labels = {
        "org_catalog": "организация в каталоге",
        "paper_author": "автор связанной статьи",
        "login_or_profile": "логин или профиль",
    }

    show_table(
        "Источники и границы",
        ["Проверка", "Значение"],
        [
            ["Срез графа", audit.get("snapshot_date", "не указан")],
            ["Сбор GitHub", "2026-12-15/16"],
            ["поиск кода GitHub", "2026-12-16/17"],
            ["Живой сервер", "не использовался"],
            ["Выборка", f"{len(sel_ids)} репозиториев"],
            ["Уникальные владельцы", str(len(owners))],
            ["Связи IMPLEMENTS в выборке", str(sum(pub_counts))],
            ["Релевантные пары с URL", str(mention_pairs)],
            ["Уникальные цитирующие работы", str(len(citing_works))],
            ["Форки", str(len(forks))],
            ["Проекты с непроверенным совпадением поиска кода", str(len(hit_repos))],
        ],
    )

    show_table(
        "Основание привязки владельца к ИТМО",
        ["Основание", "Репозиториев", "Доля"],
        [
            [basis_labels[key], basis_counts.get(key, 0), pct(basis_counts.get(key, 0), len(sel_ids))]
            for key in ("org_catalog", "paper_author", "login_or_profile")
        ],
    )
    """),
    md("""\
    ## A. Репозитории: масштаб и научный контекст

    Вопросы 1-7 отвечают на вопрос, сколько научного ПО видно в графе и насколько оно связано с публикациями,людьми и GitHub-метриками. Строки ниже дают короткий ответ, а последующие ячейки раскрывают распределенияи корреляции.
    """),
    code("""\
    stars_d = dist(stars)
    forks_d = dist(fork_nums)
    pubs_d = dist(pub_counts)
    authors_d = dist(author_counts)
    devs_d = dist(dev_counts)
    depts_d = dist(dept_counts)

    multi_dept = sum(value >= 2 for value in dept_counts)
    group_1 = sum(value == 1 for value in pub_counts)
    group_2 = sum(value == 2 for value in pub_counts)
    group_3 = sum(value >= 3 for value in pub_counts)

    a_rows = [
        ["1", "Масштаб графа и выборки", "частично",
         f"в графе {len(repos)} репозиториев; в выборке {len(sel_ids)}; владельцев {len(owners)}",
         "доля ИТМО среди всех репозиториев графа без фильтра IMPLEMENTS не посчитана",
         "посчитать долю по полному графу, не только по выборке"],
        ["2", "Связь с публикациями", "частично",
         f"IMPLEMENTS у {len(sel_ids)} из {len(sel_ids)}; URL в тексте у {len(mention_repos & sel_ids)}; без URL {len(sel_ids - (mention_repos & sel_ids))}",
         "полная матрица по всем репозиториям графа не собрана",
         "построить матрицу IMPLEMENTS x MENTIONS по всем репозиториям"],
        ["3", "Публикации на репозиторий", "посчитано",
         f"mean {pubs_d['mean']}, median {pubs_d['median']:.0f}, p90 {pubs_d['p90']}, p95 {pubs_d['p95']}, max {pubs_d['max']}; группы 1/2/3+: {group_1}/{group_2}/{group_3}",
         "распределение считается только по выборке ИТМО",
         "повторить распределение по всему графу"],
        ["4", "Исследователи на проект", "частично",
         f"авторы: mean {authors_d['mean']}, median {authors_d['median']:.0f}, p90 {authors_d['p90']}, max {authors_d['max']}; разработчики по contributors: median {devs_d['median']:.0f}",
         "список contributors неполный и не равен CONTRIBUTED_TO",
         "выгрузить CONTRIBUTED_TO из исходного графа"],
        ["5", "Подразделения на проект", "посчитано",
         f"межподразделенческих проектов {multi_dept} из {len(sel_ids)} ({pct(multi_dept, len(sel_ids))}); медиана подразделений {depts_d['median']:.0f}",
         "организации внешних авторов не сопоставлены",
         "добавить сопоставление авторов с организациями"],
        ["6", "GitHub и научный масштаб", "посчитано",
         "см. таблицу корреляций Спирмена ниже",
         "корреляции описательные, не причинные",
         "проверить устойчивость и контроль по году создания"],
        ["7", "Неравномерность результатов", "посчитано",
         f"нули: звёзды {pct(stars_d['zero'], len(sel_ids))}, форки {pct(forks_d['zero'], len(sel_ids))}, публикации {pct(pubs_d['zero'], len(sel_ids))}; top-10%: звёзды {share_top(stars, 0.1):.1f}%, форки {share_top(fork_nums, 0.1):.1f}%, публикации {share_top(pub_counts, 0.1):.1f}%",
         "кумулятивные кривые по всему графу не построены",
         "добавить кривые Лоренца и доверительные интервалы"],
    ]

    show_answers(
        "Ответы A, вопросы 1-7",
        ["№", "Вопрос", "Статус", "Результат", "Ограничение", "Следующий шаг"],
        a_rows,
    )
    """),
    code("""\
    show_table(
        "Распределения по выборке",
        ["Показатель", "n", "mean", "median", "p90", "p95", "max", "нули"],
        [
            [name, d["n"], d["mean"], f"{d['median']:.0f}", d["p90"], d["p95"], d["max"], d["zero"]]
            for name, d in [
                ("звёзды", stars_d),
                ("форки", forks_d),
                ("публикации", pubs_d),
                ("авторы", authors_d),
                ("разработчики по contributors", devs_d),
                ("подразделения", depts_d),
            ]
        ],
    )

    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.2))
    for ax, values, title, xlabel in [
        (axes[0, 0], pub_counts, "Связки IMPLEMENTS", "число публикаций на репозиторий"),
        (axes[0, 1], author_counts, "Авторы статей", "число авторов на репозиторий"),
        (axes[1, 0], stars, "Звёзды GitHub", "число звёзд на репозиторий"),
        (axes[1, 1], fork_nums, "Форки GitHub", "число форков на репозиторий"),
    ]:
        kept, dropped = trimmed(values)
        ax.hist(kept, bins=12, alpha=0.75, color="seagreen")
        ax.set_title(f"{title}: без {dropped} выбросов по плотности")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("репозиториев")
    plt.tight_layout()
    plt.show()

    fig, axes = plt.subplots(1, 4, figsize=(13.5, 4.2))
    for ax, values, name in [
        (axes[0], pub_counts, "число публикаций"),
        (axes[1], author_counts, "число авторов"),
        (axes[2], stars, "число звёзд"),
        (axes[3], fork_nums, "число форков"),
    ]:
        kept, _ = trimmed(values)
        ax.boxplot(kept, showfliers=True)
        ax.set_ylabel(name)
        ax.set_xticks([])
    fig.suptitle("Разброс показателей после чистки выбросов по плотности, вопросы 3 и 7")
    plt.tight_layout()
    plt.show()

    def lorenz_curve(values: list[int]):
        ordered = sorted(values)
        total = sum(ordered)
        xs = [0.0]
        ys = [0.0]
        running = 0
        for index, value in enumerate(ordered, 1):
            running += value
            xs.append(index / len(ordered))
            ys.append(running / total if total else 0.0)
        return xs, ys

    fig, ax = plt.subplots(figsize=(7, 5))
    for values, label in [
        (stars, "звёзды"),
        (fork_nums, "форки"),
        (pub_counts, "публикации"),
        (author_counts, "авторы"),
    ]:
        xs, ys = lorenz_curve(values)
        ax.plot(xs, ys, label=label)
    ax.plot([0, 1], [0, 1], linestyle="--", color="grey", label="равномерно")
    ax.set_xlabel("доля репозиториев, отсортированных по возрастанию показателя")
    ax.set_ylabel("накопленная доля: звёзды, форки, публикации, авторы")
    ax.set_title("Концентрация результатов, вопрос 7")
    ax.legend()
    plt.tight_layout()
    plt.show()
    """),
    code("""\
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))
    axes[0].bar(["1", "2", "3+"], [group_1, group_2, group_3])
    axes[0].set_title("Группы по числу публикаций")
    axes[0].set_xlabel("число публикаций о репозитории")
    axes[0].set_ylabel("репозиториев")
    axes[1].bar(
        [basis_labels[key] for key in ("org_catalog", "paper_author", "login_or_profile")],
        [basis_counts.get(key, 0) for key in ("org_catalog", "paper_author", "login_or_profile")],
    )
    axes[1].set_title("Основание привязки владельца")
    axes[1].set_ylabel("репозиториев")
    axes[1].tick_params(axis="x", rotation=15)
    clean_scatter(axes[2], pub_counts, author_counts)
    axes[2].set_title("Публикации и авторы проекта, без выбросов по плотности")
    axes[2].set_xlabel("число публикаций")
    axes[2].set_ylabel("число авторов")
    plt.tight_layout()
    plt.show()

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2))
    for ax, values, xlabel in [
        (axes[0], stars, "число звёзд"),
        (axes[1], fork_nums, "число форков"),
        (axes[2], pub_counts, "число публикаций"),
    ]:
        ordered = np.sort(values)
        ax.step(ordered, np.arange(1, len(ordered) + 1) / len(ordered), where="post")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("доля репозиториев")
        ax.set_ylim(0, 1)
    fig.suptitle("Накопленные распределения, вопросы 3 и 7")
    plt.tight_layout()
    plt.show()
    """),
    code("""\
    def spearman_text(x: list[int], y: list[int]) -> str:
        if len(set(x)) < 2 or len(set(y)) < 2:
            return "не определено"
        rho, p_value = spearmanr(x, y)
        if rho != rho:
            return "не определено"
        return f"{rho:.2f} (p={p_value:.2g})"


    corr_rows = []
    for github_name, github_values in [("звёзды", stars), ("форки", fork_nums)]:
        for science_name, science_values in [
            ("публикации", pub_counts),
            ("авторы", author_counts),
            ("подразделения", dept_counts),
            ("релевантный URL", mention_flags),
            ("цитирования", cite_counts),
        ]:
            corr_rows.append([github_name, science_name, spearman_text(github_values, science_values)])

    show_table(
        "Корреляции Спирмена, вопросы 6 и 26",
        ["GitHub-метрика", "Научная метрика", "rho и p"],
        corr_rows,
    )

    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.5))
    for ax, x, y, xlabel, ylabel in [
        (axes[0, 0], stars, pub_counts, "число звёзд", "число публикаций"),
        (axes[0, 1], stars, author_counts, "число звёзд", "число авторов"),
        (axes[1, 0], fork_nums, cite_counts, "число форков", "число обратных цитирований"),
        (axes[1, 1], stars, mention_flags, "число звёзд", "URL в тексте (0 или 1)"),
    ]:
        clean_scatter(ax, x, y)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title(f"{xlabel} против {ylabel}, без выбросов по плотности")
    plt.tight_layout()
    plt.show()

    metrics = [
        ("звёзды", stars),
        ("форки", fork_nums),
        ("публикации", pub_counts),
        ("авторы", author_counts),
        ("подразделения", dept_counts),
        ("URL", mention_flags),
        ("цитирования", cite_counts),
    ]
    matrix_corr = np.array([
        [
            spearmanr(x, y).statistic if len(set(x)) > 1 and len(set(y)) > 1 else 0.0
            for _, y in metrics
        ]
        for _, x in metrics
    ])
    labels_corr = [name for name, _ in metrics]
    fig, ax = plt.subplots(figsize=(8, 7))
    image = ax.imshow(matrix_corr, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(labels_corr)), labels_corr, rotation=45, ha="right")
    ax.set_yticks(range(len(labels_corr)), labels_corr)
    for i in range(len(labels_corr)):
        for j in range(len(labels_corr)):
            ax.text(j, i, f"{matrix_corr[i, j]:.2f}", ha="center", va="center", fontsize=8)
    fig.colorbar(image, ax=ax, label="rho Спирмена")
    ax.set_title("Матрица корреляций, вопросы 6 и 26")
    plt.tight_layout()
    plt.show()
    """),
    md("""\
    ## B. Структура графа: центральности, компоненты, сообщества

    Вопросы 8-14 требуют явных проекций по рёбрам. Готовой проекции репозиторий-репозиторий и сети людей в артефактах нет, поэтому проекции построены здесь вручную: ребро репозиториев это число общих авторов статей, ребро людей это число совместных публикаций. По этим рёбрам посчитаны взвешенная степень, компоненты связности и сообщества меткой-пропагандой. PageRank, посредничество и плотность подграфов ещё не вычислены, это работа в процессе.
    """),
    code("""\
    b_answers = [
        [8, "Центральность репозиториев", "частично",
         "взвешенная степень по общим авторам посчитана (таблица ниже и набор 2); PageRank и посредничество ещё не вычислены",
         "посчитать PageRank и посредничество по тем же рёбрам"],
        [9, "Проекты-мосты", "не посчитано",
         "посредничество и список межсообщественных рёбер ещё не вычислены",
         "посчитать посредничество и выделить рёбра между сообществами"],
        [10, "Фрагментированность", "посчитано",
         "число компонент, крупнейшая компонента и изоляты по проекции репозиториев (таблица ниже и набор 3)",
         "повторить на полном графе, не только на выборке"],
        [11, "Сообщества репозиториев", "частично",
         "сообщества меткой-пропагандой на проекции по общим авторам, модулярность в наборе 3; это проверяемая модель, а не готовое разбиение из базы",
         "проверить устойчивость разбиения Louvain или Leiden"],
        [12, "Связность авторов внутри проекта", "частично",
         "рёбра соавторства внутри выборки построены (набор 2); плотность подграфа команды ещё не вычислена",
         "посчитать плотность и компоненты подграфа каждой команды"],
        [13, "Связи удалённых групп", "частично",
         "расстояния по соавторству через BFS посчитаны для владельцев форков и цитирующих работ (набор 8)",
         "увеличить покрытие сопоставления логинов с персонами"],
        [14, "Зависимость от участников", "частично",
         "степень людей по соавторству получена (набор 2); остальные центральности людей и устойчивость связности ещё не вычислены",
         "посчитать центральности людей и проверку связности без узлов"],
    ]

    show_answers(
        "Ответы B, вопросы 8-14",
        ["№", "Вопрос", "Статус", "Что известно", "Следующий шаг"],
        b_answers,
    )
    """),
    code("""\
    repo_scope = sorted(sel_ids, key=lambda rid: len(authors_by_repo[rid]), reverse=True)[:40]
    authors_to_repos = defaultdict(set)
    for rid in repo_scope:
        for person in authors_by_repo[rid]:
            authors_to_repos[person].add(rid)

    repo_edges = Counter()
    for linked_repos in authors_to_repos.values():
        if len(linked_repos) > 1:
            for left, right in combinations(sorted(linked_repos), 2):
                repo_edges[(left, right)] += 1

    angles = np.linspace(0, 2 * np.pi, len(repo_scope), endpoint=False)
    repo_pos = {rid: (np.cos(angle), np.sin(angle)) for rid, angle in zip(repo_scope, angles)}

    fig, ax = plt.subplots(figsize=(11.5, 11.5))
    for (left, right), weight in repo_edges.items():
        x_pair = [repo_pos[left][0], repo_pos[right][0]]
        y_pair = [repo_pos[left][1], repo_pos[right][1]]
        ax.plot(x_pair, y_pair, color="steelblue", alpha=min(0.7, 0.12 + weight * 0.12), linewidth=0.6 + weight * 0.4)
    sizes = [45 + 16 * len(authors_by_repo[rid]) for rid in repo_scope]
    colors = [len(depts_by_repo.get(rid, set())) for rid in repo_scope]
    scatter = ax.scatter(
        [repo_pos[rid][0] for rid in repo_scope],
        [repo_pos[rid][1] for rid in repo_scope],
        s=sizes,
        c=colors,
        cmap=MONO,
        alpha=0.9,
    )
    ax.set_title("Проекция репозиториев по общим авторам, 40 проектов")
    fig.colorbar(scatter, ax=ax, label="подразделений")
    ax.axis("off")
    plt.tight_layout()
    plt.show()

    scope_authors = set().union(*(authors_by_repo[rid] for rid in sel_ids)) if authors_by_repo else set()
    coauthor_edges = Counter()
    for people in authors_by_pub.values():
        people_scope = sorted(people & scope_authors)
        for left, right in combinations(people_scope, 2):
            coauthor_edges[(left, right)] += 1

    coauthor_degree = Counter()
    for (left, right), weight in coauthor_edges.items():
        coauthor_degree[left] += weight
        coauthor_degree[right] += weight
    top_authors = [person for person, _ in coauthor_degree.most_common(30)]
    author_repo_local = defaultdict(set)
    for rid in sel_ids:
        for person in authors_by_repo.get(rid, set()):
            author_repo_local[person].add(rid)

    author_angles = np.linspace(0, 2 * np.pi, len(top_authors), endpoint=False)
    author_pos = {person: (np.cos(angle), np.sin(angle)) for person, angle in zip(top_authors, author_angles)}

    fig, ax = plt.subplots(figsize=(11.5, 11.5))
    for (left, right), weight in coauthor_edges.items():
        if left not in author_pos or right not in author_pos:
            continue
        x_pair = [author_pos[left][0], author_pos[right][0]]
        y_pair = [author_pos[left][1], author_pos[right][1]]
        ax.plot(x_pair, y_pair, color="seagreen", alpha=min(0.7, 0.1 + weight * 0.12), linewidth=0.6 + weight * 0.4)
    sizes = [40 + 4 * coauthor_degree[person] for person in top_authors]
    colors = [len(author_repo_local.get(person, set())) for person in top_authors]
    scatter = ax.scatter(
        [author_pos[person][0] for person in top_authors],
        [author_pos[person][1] for person in top_authors],
        s=sizes,
        c=colors,
        cmap=MONO,
        alpha=0.9,
    )
    ax.set_title("Сеть соавторства, 30 активных авторов")
    fig.colorbar(scatter, ax=ax, label="репозиториев на автора")
    ax.axis("off")
    plt.tight_layout()
    plt.show()
    """),
    code("""\
    author_to_repos_all = defaultdict(set)
    for rid in sel_ids:
        for person in authors_by_repo.get(rid, set()):
            author_to_repos_all[person].add(rid)

    all_repo_edges = Counter()
    for linked in author_to_repos_all.values():
        if len(linked) > 1:
            for left, right in combinations(sorted(linked), 2):
                all_repo_edges[(left, right)] += 1

    repo_degree = Counter()
    for (left, right), weight in all_repo_edges.items():
        repo_degree[left] += weight
        repo_degree[right] += weight

    parent = {rid: rid for rid in sel_ids}


    def find(rid: str) -> str:
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid


    for left, right in all_repo_edges:
        first, second = find(left), find(right)
        if first != second:
            parent[first] = second
    component_sizes = Counter(find(rid) for rid in sel_ids)

    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    top_degree = repo_degree.most_common(12)
    axes[0, 0].bar([rid.split("/")[-1][-10:] for rid, _ in top_degree], [value for _, value in top_degree])
    axes[0, 0].set_title("Взвешенная степень репозиториев")
    axes[0, 0].set_xlabel("репозиторий ИТМО (хвост имени)")
    axes[0, 0].set_ylabel("взвешенная степень по общим авторам")
    axes[0, 0].tick_params(axis="x", rotation=45)
    axes[0, 1].hist(list(all_repo_edges.values()), bins=12, alpha=0.75)
    axes[0, 1].set_title("Вес рёбер по общим авторам")
    axes[0, 1].set_xlabel("число общих авторов в паре репозиториев")
    axes[0, 1].set_ylabel("рёбер")
    sizes = sorted(component_sizes.values(), reverse=True)[:10]
    axes[0, 2].bar(range(1, len(sizes) + 1), sizes)
    axes[0, 2].set_title("Размеры компонент")
    axes[0, 2].set_xlabel("номер компоненты")
    axes[0, 2].set_ylabel("репозиториев в компоненте")
    top_authors_degree = coauthor_degree.most_common(12)
    axes[1, 0].bar([person[-8:] for person, _ in top_authors_degree], [value for _, value in top_authors_degree])
    axes[1, 0].set_title("Степень авторов в соавторстве")
    axes[1, 0].set_xlabel("автор (хвост id персоны)")
    axes[1, 0].set_ylabel("взвешенная степень соавторства")
    axes[1, 0].tick_params(axis="x", rotation=45)
    axes[1, 1].hist(list(coauthor_edges.values()), bins=12, alpha=0.75)
    axes[1, 1].set_title("Вес рёбер соавторства")
    axes[1, 1].set_xlabel("число совместных публикаций в паре")
    axes[1, 1].set_ylabel("рёбер")
    clean_scatter(axes[1, 2], [repo_degree[rid] for rid in sel_ids], pub_counts)
    axes[1, 2].set_title("Степень репозитория и публикации, без выбросов")
    axes[1, 2].set_xlabel("взвешенная степень по общим авторам")
    axes[1, 2].set_ylabel("число публикаций")
    plt.tight_layout()
    plt.show()

    linked_repo_count = len({rid for pair in all_repo_edges for rid in pair})
    edge_people = {person for pair in coauthor_edges for person in pair}

    show_table(
        "Структурные агрегаты по рёбрам, вопросы 8-14",
        ["Показатель", "Значение", "Кого и чего это касается"],
        [
            ["рёбер репозиторий-репозиторий", str(len(all_repo_edges)),
             f"только пары с хотя бы одним общим автором; пар без общих авторов не существует в проекции"],
            ["репозиториев хотя с одним общим автором", f"{linked_repo_count} из {len(sel_ids)}",
             f"остальные {len(sel_ids) - linked_repo_count} не связаны ни с кем и не участвуют в метриках рёбер"],
            ["людей хотя с одним ребром соавторства", f"{len(edge_people)} из {len(scope_authors)}",
             "только статьи выбранных репозиториев; автор без соавторов в этих статьях не входит в счёт"],
            ["рёбер соавторства", str(len(coauthor_edges)), "пары людей по совместным публикациям выборки"],
            ["компонент в проекции репозиториев", str(len(component_sizes)), "включая одиночные несвязанные проекты"],
            ["крупнейшая компонента", str(max(component_sizes.values())), "посчитано"],
            ["PageRank и посредничество", "не посчитано", "в работе"],
        ],
    )
    """),
    md("""\
    ## C. Люди: авторы, разработчики, команды

    Прямого ребра `CONTRIBUTED_TO` в локальных выгрузках нет. Как косвенный показатель используем поле `contributors` из `repo_ownership.json` и связку GitHub-логина с персоной из `graph_persons_github.jsonl`. Это позволяет считать пересечение авторов и разработчиков на уровне персон, но не заменяет полный граф разработки.
    """),
    code("""\
    author_ids = set().union(*authors_by_repo.values()) if authors_by_repo else set()
    github_person_ids = {row["id"] for row in persons_github if row.get("github")}

    def jaccard(left: set, right: set) -> float | None:
        union = left | right
        return len(left & right) / len(union) if union else None

    per_repo_j = {
        rid: jaccard(authors_by_repo.get(rid, set()), developers_by_repo.get(rid, set()))
        for rid in sel_ids
    }
    j_values = [value for value in per_repo_j.values() if value is not None]

    author_repos = defaultdict(set)
    for rid, people in authors_by_repo.items():
        for person in people:
            author_repos[person].add(rid)
    dev_repos = defaultdict(set)
    for rid, people in developers_by_repo.items():
        for person in people:
            dev_repos[person].add(rid)

    author_repo_counts = [len(value) for value in author_repos.values()]
    author_repo_d = dist(author_repo_counts)

    show_table(
        "Проверка сопоставления людей",
        ["Показатель", "Значение"],
        [
            ["персон с GitHub-логином в графе", str(len(github_person_ids))],
            ["авторов связанных публикаций", str(len(author_ids))],
            ["авторов с привязанным GitHub-логином", str(len(author_ids & github_person_ids))],
            ["репозиториев со значением Jaccard", str(len(j_values))],
            ["медиана Jaccard по репозиториям", f"{statistics.median(j_values):.2f}" if j_values else "нет"],
            ["авторов, связанных с несколькими репозиториями", str(sum(v >= 2 for v in author_repo_counts))],
            ["максимум репозиториев на автора", str(author_repo_d["max"])],
        ],
    )

    c_answers = [
        [15, "Пересечение авторов и разработчиков", "частично",
         f"Jaccard посчитан по contributors для {len(j_values)} репозиториев; медиана {statistics.median(j_values):.2f}" if j_values else "нет значений Jaccard",
         "список contributors неполный, прямого CONTRIBUTED_TO нет",
         "выгрузить CONTRIBUTED_TO и повторить расчёт"],
        [16, "Люди, связывающие проекты", "частично",
         f"авторов с двумя и более проектами {sum(v >= 2 for v in author_repo_counts)}; максимум {author_repo_d['max']}",
         "посредническая центральность сети людей не посчитана",
         "построить сеть людей и посчитать centrality"],
        [17, "Научная активность и разработка", "частично",
         "счётчики публикаций и репозиториев на автора есть; корреляция между научной и разработческой активностью ещё не вычислена",
         "посчитать корреляцию между числом публикаций и числом проектов на автора"],
        [18, "Соавторство и совместная разработка", "частично",
         "пары соавторства построены (набор 2); пары совместной разработки по contributors ещё не построены",
         "построить вторую проекцию и сравнить пары"],
        [19, "Структура команд", "частично",
         f"медиана команды по авторам {authors_d['median']:.0f}, максимум {authors_d['max']}; подразделений в медиане {depts_d['median']:.0f}",
         "плотность соавторства и сообщества команд не посчитаны",
         "посчитать плотность подграфа команды"],
        [20, "Люди-мосты между направлениями", "не посчитано",
         "нет тематик и сообществ",
         "межсообщественные связи не измерены",
         "построить тематическую модель и сообщества"],
    ]

    show_answers(
        "Ответы C, вопросы 15-20",
        ["№", "Вопрос", "Статус", "Результат", "Ограничение", "Следующий шаг"],
        c_answers,
    )

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].hist(j_values, bins=10, alpha=0.75)
    axes[0].set_title("Jaccard авторов и разработчиков")
    axes[0].set_xlabel("доля общих людей в объединении (0..1)")
    axes[0].set_ylabel("репозиториев")
    clean_scatter(axes[1], author_counts, dev_counts)
    axes[1].set_title("Авторы и разработчики проекта, без выбросов")
    axes[1].set_xlabel("число авторов статей")
    axes[1].set_ylabel("число разработчиков по contributors")
    plt.tight_layout()
    plt.show()
    """),
    md("""\
    ### Дополнительно: активность в GitHub и зависимость от одной персоны

    Этот разрез не входит в нумерацию вопросов 1-37, но отвечает на практический вопрос: кто реально делал коммиты и без кого проект не вышел бы. Источник: `fork_compare.json`. Учитываются коммиты в форках репозиториев выборки; история основного репозитория отдельно не разобрана. Сначала счёт в целом по исходному проекту, затем в разрезе отдельных форков.
    """),
    code("""\
    fork_compare = jload(DATA / "fork_compare.json")

    commit_rows = []
    for row in fork_compare:
        if row["repo_id"] not in sel_ids:
            continue
        fork_name = f"{row.get('fork_owner', '')}/{row.get('fork_name', '')}"
        for commit in row.get("commits") or []:
            login = commit.get("login")
            if login:
                commit_rows.append((row["repo_id"], fork_name, str(login).lower(), commit.get("date")))

    commit_counter = Counter(row[2] for row in commit_rows)
    forks_per_login = defaultdict(set)
    repos_per_login = defaultdict(set)
    for rid, fork_name, login, _ in commit_rows:
        forks_per_login[login].add(fork_name)
        repos_per_login[login].add(rid)

    top_rows = []
    for login, count in commit_counter.most_common(15):
        linked = sorted(login_to_person.get(login, set()))
        top_rows.append([
            login,
            str(count),
            str(len(forks_per_login[login])),
            str(len(repos_per_login[login])),
            "да" if linked else "нет",
        ])

    show_table(
        "Активность по логинам, первые 15",
        ["Логин", "Коммитов", "Форков", "Исходных проектов", "Связан с персоной PAUK"],
        top_rows,
    )

    repo_commits = defaultdict(Counter)
    for rid, _, login, _ in commit_rows:
        repo_commits[rid][login] += 1

    repo_dep = []
    for rid, counter in repo_commits.items():
        total = sum(counter.values())
        top_login, top_count = counter.most_common(1)[0]
        repo_dep.append((rid, total, len(counter), top_login, top_count, top_count / total))
    repo_dep.sort(key=lambda item: -item[1])

    repo_50 = sum(item[5] >= 0.5 for item in repo_dep)
    repo_80 = sum(item[5] >= 0.8 for item in repo_dep)
    repo_shares = [item[5] for item in repo_dep]

    show_table(
        "Зависимость от одного участника в целом по репозиторию",
        ["Исходный проект", "Коммитов во всех форках", "Логинов", "Лидер", "Коммитов лидера", "Доля лидера"],
        [
            [rid.split("/")[-1], str(total), str(logins), login, str(top_count), f"{share:.0%}"]
            for rid, total, logins, login, top_count, share in repo_dep[:20]
        ],
    )

    show_table(
        "Концентрация правок по исходным проектам",
        ["Показатель", "Значение"],
        [
            ["проектов с коммитами в форках", str(len(repo_dep))],
            ["проектов, где лидер дал не менее 50% коммитов", f"{repo_50} из {len(repo_dep)} ({pct(repo_50, len(repo_dep))})"],
            ["проектов, где лидер дал не менее 80% коммитов", f"{repo_80} из {len(repo_dep)} ({pct(repo_80, len(repo_dep))})"],
            ["медиана доли лидера", f"{statistics.median(repo_shares):.2f}" if repo_shares else "нет данных"],
        ],
    )

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.4))
    top_repos = list(reversed(repo_dep[:10]))
    axes[0].barh([item[0].split("/")[-1][-14:] for item in top_repos], [item[1] for item in top_repos])
    axes[0].set_title("Коммиты по исходным проектам")
    axes[0].set_xlabel("число коммитов во всех форках проекта")
    axes[0].set_ylabel("репозиторий ИТМО (хвост имени)")
    axes[1].hist(repo_shares, bins=10, alpha=0.75)
    axes[1].set_title("Доля лидера во всех коммитах проекта")
    axes[1].set_xlabel("доля лидера в коммитах проекта (0..1)")
    axes[1].set_ylabel("проектов")
    clean_scatter(axes[2], [item[1] for item in repo_dep], repo_shares)
    axes[2].set_title("Объём проекта и доля лидера, без выбросов")
    axes[2].set_xlabel("число коммитов во всех форках проекта")
    axes[2].set_ylabel("доля лидера в коммитах проекта (0..1)")
    plt.tight_layout()
    plt.show()

    commits_per_fork = defaultdict(Counter)
    for rid, fork_name, login, _ in commit_rows:
        commits_per_fork[(rid, fork_name)][login] += 1

    dependency = []
    for (rid, fork_name), counter in commits_per_fork.items():
        total = sum(counter.values())
        if total == 0:
            continue
        top_login, top_count = counter.most_common(1)[0]
        dependency.append((rid, fork_name, top_login, top_count, total, top_count / total))

    dependency_50 = sum(item[5] >= 0.5 for item in dependency)
    dependency_80 = sum(item[5] >= 0.8 for item in dependency)
    shares = [item[5] for item in dependency]

    show_table(
        "Зависимость от одного участника в разрезе форка",
        ["Показатель", "Значение"],
        [
            ["форков с коммитами", str(len(dependency))],
            ["всего коммитов", str(len(commit_rows))],
            ["уникальных логинов", str(len(commit_counter))],
            ["форков, где лидер дал не менее 50% коммитов", f"{dependency_50} / {pct(dependency_50, len(dependency))}"],
            ["форков, где лидер дал не менее 80% коммитов", f"{dependency_80} / {pct(dependency_80, len(dependency))}"],
            ["медиана доли лидера", f"{statistics.median(shares):.2f}" if shares else "нет данных"],
        ],
    )

    strongest = sorted(dependency, key=lambda item: (-item[5], -item[4]))[:12]
    show_table(
        "Наибольшая доля коммитов одного логина внутри форка",
        ["Исходный проект", "Форк", "Логин", "Коммитов логина", "Всего коммитов", "Доля"],
        [
            [rid, fork_name, login, str(top_count), str(total), f"{share:.0%}"]
            for rid, fork_name, login, top_count, total, share in strongest
        ],
    )

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.2))
    top_display = list(reversed(commit_counter.most_common(10)))
    axes[0].barh([login for login, _ in top_display], [count for _, count in top_display])
    axes[0].set_title("Коммиты по логинам")
    axes[0].set_xlabel("число коммитов в форках")
    axes[0].set_ylabel("GitHub-логин")
    axes[1].hist(shares, bins=10, alpha=0.75)
    axes[1].set_title("Доля коммитов лидера в форке")
    axes[1].set_xlabel("доля лидера в коммитах форка (0..1)")
    axes[1].set_ylabel("форков")
    clean_scatter(axes[2], [item[4] for item in dependency], shares)
    axes[2].set_title("Размер форка и доля лидера, без выбросов")
    axes[2].set_xlabel("число коммитов в форке")
    axes[2].set_ylabel("доля лидера в коммитах форка (0..1)")
    plt.tight_layout()
    plt.show()
    """),
    md("""\
    ## D. Научное распространение и обратные цитирования

    Обратные цитирования OpenAlex показывают интерес к статье об исходном ПО. Это не доказывает запуск или импорт кода. Ниже отдельно посчитаны покрытие цитированиями, задержка до первого цитирования и совпадениеавторов цитирующих работ с командой исходного репозитория.
    """),
    code("""\
    citing_authors = set()
    for row in cited_by:
        citing_authors |= authors_by_pub.get(row["citing_id"], set())
    citing_depts = set().union(*(dept_by_person.get(person, set()) for person in citing_authors)) if citing_authors else set()

    lag_by_repo = defaultdict(list)
    for row in cited_by:
        source_year = publications.get(row["source"], {}).get("year")
        citing_year = row.get("year")
        if source_year is None or citing_year is None:
            continue
        lag = int(citing_year) - int(source_year)
        for rid in set(row.get("source_repos") or []) & sel_ids:
            lag_by_repo[rid].append(lag)
    first_lags = [min(values) for values in lag_by_repo.values() if values]
    lag_d = dist(first_lags)

    same_team = 0
    same_dept = 0
    outside_or_unknown = 0
    no_citing_authors = 0
    for row in cited_by:
        citing = authors_by_pub.get(row["citing_id"], set())
        if not citing:
            no_citing_authors += 1
            continue
        citing_departments = set().union(*(dept_by_person.get(person, set()) for person in citing))
        for rid in set(row.get("source_repos") or []) & sel_ids:
            if citing & authors_by_repo.get(rid, set()):
                same_team += 1
            elif citing_departments & depts_by_repo.get(rid, set()):
                same_dept += 1
            else:
                outside_or_unknown += 1

    show_table(
        "Научные следы, вопросы 21-26",
        ["Показатель", "Значение"],
        [
            ["репозиториев с IMPLEMENTS", str(len(sel_ids))],
            ["пар IMPLEMENTS в выборке", str(sum(pub_counts))],
            ["репозиториев с релевантным URL", str(len(mention_repos & sel_ids))],
            ["пар с релевантным URL", str(mention_pairs)],
            ["репозиториев с обратными цитированиями", str(len(citing_by_repo))],
            ["уникальных цитирующих работ", str(len(citing_works))],
            ["авторов цитирующих работ", str(len(citing_authors))],
            ["подразделений авторов цитирующих работ", str(len(citing_depts))],
            ["задержка до первого цитирования, медиана", f"{lag_d['median']:.0f} лет" if first_lags else "нет данных"],
            ["задержка до первого цитирования, p90", f"{lag_d['p90']} лет" if first_lags else "нет данных"],
            ["диапазон задержки", f"{min(first_lags)}..{max(first_lags)}" if first_lags else "нет данных"],
            ["репозиториев с посчитанной задержкой", f"{len(first_lags)} из {len(citing_by_repo)}: без года статьи или цитирования задержка не считается"],
        ],
    )

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].hist(first_lags, bins=12, alpha=0.75)
    axes[0].set_title("Задержка до первого цитирования")
    axes[0].set_xlabel("задержка от года статьи до цитирования, лет")
    axes[0].set_ylabel("репозиториев")
    categories = ["команда", "другое подразделение", "вне или неизвестно", "нет данных об авторах"]
    values = [same_team, same_dept, outside_or_unknown, no_citing_authors]
    axes[1].bar(categories, values)
    axes[1].set_title("Принадлежность авторов цитирующих работ")
    axes[1].set_ylabel("пар репозиторий-работа")
    axes[1].tick_params(axis="x", rotation=20)
    plt.tight_layout()
    plt.show()
    """),
    code("""\
    d_answers = [
        [21, "Публикации о ПО и ссылки на него", "частично",
         f"IMPLEMENTS: {len(sel_ids)} репозиториев и {sum(pub_counts)} пар; URL: {len(mention_repos & sel_ids)} репозиториев и {mention_pairs} пар",
         "разделение описания ПО и простой ссылки по тексту не завершено",
         "классифицировать контекст упоминания"],
        [22, "Цитирования статей об исходном ПО", "посчитано",
         f"{len(citing_works)} уникальных работ у {len(citing_by_repo)} репозиториев; авторов {len(citing_authors)}, подразделений {len(citing_depts)}",
         "организации внешних авторов не сопоставлены",
         "добавить сопоставление с организациями"],
        [23, "Доля цитат с реальным применением", "не посчитано",
         "есть только факт цитирования",
         "нет разметки контекста цитирования",
         "собрать тексты и разметить применение"],
        [24, "Выход за пределы авторской команды", "частично",
         f"совпадение с командой {same_team}, другое подразделение {same_dept}, внешний или неизвестный {outside_or_unknown}, без данных об авторах {no_citing_authors}",
         "внешний и неизвестный случай не разделены",
         "сопоставить авторов с организациями"],
        [25, "Задержка до первого применения", "частично",
         f"медиана {lag_d['median']:.0f} лет, p90 {lag_d['p90']}, диапазон {min(first_lags)}..{max(first_lags)}" if first_lags else "нет данных",
         "это задержка до цитирования, не до запуска кода",
         "разметить даты фактического применения"],
        [26, "Связь с GitHub-метриками", "посчитано",
         "см. таблицу корреляций Спирмена выше",
         "корреляции описательные, размер выборки невелик",
         "проверить на полном графе"],
    ]

    show_answers(
        "Ответы D, вопросы 21-26",
        ["№", "Вопрос", "Статус", "Результат", "Ограничение", "Следующий шаг"],
        d_answers,
    )
    """),
    md("""\
    ## E. Способы переиспользования

    Четыре способа считаются отдельно: правки в форках, непроверенные совпадения поиска кода GitHub, декларации зависимостей и научное применение как косвенная оценка по публикациям. Таблица охвата показывает, какую часть доступного для каждого способа множества удалось закрыть. Строки не складываются.
    """),
    code("""\
    linked_packages = [row for row in pypi_names if row.get("linked")]
    code_search_count = sum(
        1 for row in code_hits
        if any(query.get("downstream") for query in row["queries"].values())
    )
    code_repos_count = len(hit_repos)

    coverage_rows = [
        ["форки с правками", str(len(repos_with_forks)), str(len(repos_changed_forks)),
         str(len(repos_with_forks - repos_changed_forks)), pct(len(repos_changed_forks), len(repos_with_forks))],
        ["IMPLEMENTS", str(len(sel_ids)), str(len(sel_ids)), "0", "100.0%"],
        ["URL в тексте", str(len(mention_repos & sel_ids)), str(len(mention_repos & sel_ids)), "0", "100.0%"],
        ["обратные цитирования", str(len(citing_by_repo)), str(len(citing_by_repo)), "0", "100.0%"],
        ["поиск кода, непроверенные совпадения", str(len(code_hits)), str(code_repos_count),
         str(len(code_hits) - code_repos_count), pct(code_repos_count, len(code_hits))],
        ["декларации зависимостей", str(len(linked_packages)), "0", str(len(linked_packages)), "0.0%"],
    ]

    show_table(
        "Охват способов переиспользования",
        ["Сигнал", "МАКС", "Текущее состояние", "Можно добавить", "% от макс"],
        coverage_rows,
    )

    show_table(
        "Форки, вопросы 27 и 32",
        ["Категория или владелец", "Количество", "Доля"],
        [
            [label, str(count), pct(count, len(forks))]
            for label, count in [
                ("без правок", fork_cat.get("inactive", 0)),
                ("вклад через pull request", fork_cat.get("contribution", 0)),
                ("правки, малая функциональность", fork_cat.get("modified", 0)),
                ("производный проект", fork_cat.get("derivative", 0)),
                ("неясно", fork_cat.get("unknown", 0)),
            ]
        ] + [
            ["с правками: " + label, str(count), pct(count, len(changed_forks))]
            for label, count in sorted(changed_owner.items())
        ],
    )

    show_table(
        "Импорты и зависимости, вопросы 28 и 29",
        ["Показатель", "Значение"],
        [
            ["репозиториев проверено поиском кода GitHub", str(len(code_hits))],
            ["репозиториев с непроверенным совпадением", str(code_repos_count)],
            ["уникальных внешних проектов без проверки", str(len(all_external))],
            ["статус совпадений", "верхняя граница, проверка вручную не выполнена"],
            ["имён на PyPI", str(sum(1 for row in pypi_names if row.get("status") == "found"))],
            ["пакетов связаны с репозиторием", str(len(linked_packages))],
            ["проверенных downstream-зависимых", "0"],
        ],
    )

    fig, axes = plt.subplots(1, 2, figsize=(13, 4))
    fork_labels = ["без правок", "PR", "малые правки", "производные", "неясно"]
    fork_values = [
        fork_cat.get("inactive", 0),
        fork_cat.get("contribution", 0),
        fork_cat.get("modified", 0),
        fork_cat.get("derivative", 0),
        fork_cat.get("unknown", 0),
    ]
    axes[0].bar(fork_labels, fork_values)
    axes[0].set_title("Классы форков")
    axes[0].set_xlabel("класс форка")
    axes[0].set_ylabel("форков")
    axes[0].tick_params(axis="x", rotation=15)
    coverage_names = [row[0] for row in coverage_rows]
    coverage_shares = [float(row[4].rstrip("%")) for row in coverage_rows]
    axes[1].barh(coverage_names, coverage_shares)
    axes[1].set_title("Охват способов, % от доступного")
    axes[1].set_xlabel("охват способа, % от доступного множества")
    plt.tight_layout()
    plt.show()
    """),
    code("""\
    way_labels = {
        "changed_forks": "правки в форках",
        "implements": "IMPLEMENTS",
        "mentions": "URL в тексте",
        "cites": "цитирования",
        "cites_in_graph": "цитирование в графе",
    }
    ways = matrix["ways"]
    overlap_rows = [
        [way_labels[row]] + [matrix["overlap"][row][col] for col in ways]
        for row in ways
    ]
    show_table(
        "Пересечения способов, вопрос 31",
        ["Способ"] + [way_labels[col] for col in ways],
        overlap_rows,
    )

    fig, ax = plt.subplots(figsize=(7, 5))
    data = [[matrix["overlap"][row][col] for col in ways] for row in ways]
    image = ax.imshow(data, cmap="Blues")
    ax.set_xticks(range(len(ways)), [way_labels[way] for way in ways], rotation=45, ha="right")
    ax.set_yticks(range(len(ways)), [way_labels[way] for way in ways])
    for i, line in enumerate(data):
        for j, value in enumerate(line):
            ax.text(j, i, str(value), ha="center", va="center", fontsize=9)
    fig.colorbar(image, ax=ax, label="репозиториев")
    plt.tight_layout()
    plt.show()

    display(Markdown(
        f"Научный след без правок в форках: {matrix['science_only']} репозиториев. "
        f"Только правки в форках без научного следа: {matrix['github_only']} репозиториев."
    ))
    """),
    code("""\
    e_answers = [
        [27, "Форки с собственными правками", "посчитано",
         f"{len(forks)} форков; с правками {len(changed_forks)} ({pct(len(changed_forks), len(forks))}) у {len(repos_changed_forks)} репозиториев",
         "категория unknown требует ручной проверки",
         "проверить 30 неясных форков"],
        [28, "Проекты с импортом кода", "частично",
         f"{code_repos_count} из {len(code_hits)} репозиториев имеют непроверенное совпадение поиска кода; {len(all_external)} внешних проектов без проверки",
         "строковый поиск даёт много случайных совпадений",
         "проверить импорты вручную"],
        [29, "Проекты с декларацией зависимостей", "частично",
         f"{len(linked_packages)} пакета связаны с репозиторием; проверенных downstream 0",
          "не выявлены проекты, которые используют пакет, есть только связка репозиторий-пакет",
         "найти рабочий источник зависимых проектов"],
        [30, "Публикации о научном применении", "частично",
         f"косвенная оценка: {len(citing_works)} цитирующих работ и {mention_pairs} пар с URL",
         "цитирование не равно применению кода",
         "разметить контекст применений"],
        [31, "Пересечения способов", "частично",
         f"матрица посчитана для 5 флагов; science_only {matrix['science_only']}, github_only {matrix['github_only']}",
         "проверенные импорты и зависимости не включены",
         "построить единую таблицу пар источник-заимствующий проект"],
        [32, "Выход за пределы коллектива", "частично",
         f"с правками: internal {changed_owner.get('internal', 0)}, itmo_other_team {changed_owner.get('itmo_other_team', 0)}, external {changed_owner.get('external', 0)}, unknown {changed_owner.get('unknown', 0)}",
         "для цитирований, импортов и зависимостей принадлежность не сопоставлена",
         "сопоставить акторов и организации"],
    ]

    show_answers(
        "Ответы E, вопросы 27-32",
        ["№", "Вопрос", "Статус", "Результат", "Ограничение", "Следующий шаг"],
        e_answers,
    )
    """),
    md("""\
    ## F. Социальное распространение

    Вопросы 33-37 требуют сопоставления заимствующего актора с персоной PAUK, расстояния по соавторству и принадлежности к сообществам. Сопоставление идёт по GitHub-логину: оно покрыто лишь частично, точные доли посчитаны в наборе 8. Для импортов из поиска кода GitHub логин актора в записи совпадения не хранится, расстояние по соавторству для них невозможно получить из локальных данных.
    """),
    code("""\
    mapped_owners = len({str(row.get("fork_owner", "")).lower() for row in forks if row.get("fork_owner")} & set(login_to_person))
    total_owners = len({str(row.get("fork_owner", "")).lower() for row in forks if row.get("fork_owner")})

    f_answers = [
        [33, "Использование людьми из научной сети", "частично",
         f"владельцы форков сопоставлены с персонами по GitHub-логину: {mapped_owners} из {total_owners}; расстояния по соавторству посчитаны в наборе 8",
         "покрытие сопоставления ограничено GitHub-логинами: без логина расстояние не измерить",
         "дорастить сопоставление логинов и профилей"],
        [34, "Переход кода между сообществами", "не посчитано",
         "события заимствования не привязаны к сообществам репозиториев",
         "наложить события форков и цитирований на сообщества из набора 3",
         "посчитать межсообщественные переходы"],
        [35, "Коллективы, чаще использующие чужое ПО", "не посчитано",
         "агрегата по коллективу заимствующего проекта ещё нет",
         "число случаев на коллектив ещё не вычислено",
         "собрать таблицу заимствующих коллективов"],
        [36, "Центральность команды и распространение", "не посчитано",
         "командные центральности ещё не вычислены",
         "связь центральности с внешними заимствованиями не проверена",
         "посчитать центральности коллективов и сравнить группы"],
        [37, "Социальные пути четырёх способов", "частично",
         "расстояния по способам сравнены в наборе 8 для форков и цитирований; импорты без логина сопоставить нельзя",
         "нормализованной таблицы пар источник-заимствующий проект ещё нет",
         "нормализовать пары и повторить расчёт"],
    ]

    show_answers(
        "Ответы F, вопросы 33-37",
        ["№", "Вопрос", "Статус", "Что известно", "Ограничение", "Следующий шаг"],
        f_answers,
    )
    """),
    md("""\
    ## Девять наборов визуализаций

    Ниже собраны все девять наборов из раздела `Визуализации` файла `local-instructions/00_Порядок_работы.md`.
    Каждый набор показан отдельной группой графиков. Для наборов 2 и 3 сообщества ищет метка-пропаганда на проекции
    репозиториев по общим авторам: это не готовый граф сообщества из исходной базы, а проверяемая модель.
    """),
    code("""\
    display(Markdown("### Набор 1. Распределения публикаций, авторов, разработчиков, упоминаний и форков"))

    mention_by_repo = Counter(
        row["target_id"]
        for row in mentions
        if row["target_label"] == "Repository" and row.get("is_relevant") and row["target_id"] in sel_ids
    )
    forks_per_repo = Counter(row["repo_id"] for row in forks if row["repo_id"] in sel_ids)
    changed_per_repo = Counter(row["repo_id"] for row in changed_forks if row["repo_id"] in sel_ids)

    series = [
        ("публикации", pub_counts),
        ("авторы", author_counts),
        ("разработчики", dev_counts),
        ("URL в тексте", [mention_by_repo.get(rid, 0) for rid in sel_ids]),
        ("форки GitHub", fork_nums),
        ("форки в сборе", [forks_per_repo.get(rid, 0) for rid in sel_ids]),
    ]

    units = {
        "публикации": "число публикаций IMPLEMENTS",
        "авторы": "число авторов статей",
        "разработчики": "число разработчиков по contributors",
        "URL в тексте": "число релевантных URL в текстах",
        "форки GitHub": "число форков на GitHub",
        "форки в сборе": "число форков в собранном списке",
    }

    for name, values in series:
        pair_hist(name, values, unit=units[name])

    fig, axes = plt.subplots(2, 3, figsize=(15, 5.8))
    for ax, (name, values) in zip(axes.ravel(), series):
        kept, _ = trimmed(values)
        ax.boxplot(kept, showfliers=True)
        ax.set_title(f"Разброс после чистки: {name}")
        ax.set_ylabel(units[name])
        ax.set_xticks([])
    plt.tight_layout()
    plt.show()

    fig, axes = plt.subplots(2, 3, figsize=(15, 6.8))
    for ax, (name, values) in zip(axes.ravel(), series):
        ordered = np.sort(values)
        ax.step(ordered, np.arange(1, len(ordered) + 1) / len(ordered), where="post")
        ax.set_xlabel(units[name])
        ax.set_ylabel("доля репозиториев")
        ax.set_ylim(0, 1)
        ax.set_title(f"Накопленное распределение: {name}")
    plt.tight_layout()
    plt.show()

    show_table(
        "Числа набора 1",
        ["Показатель", "mean", "median", "p90", "p95", "max", "нули"],
        [
            [name, f"{statistics.mean(values):.2f}", f"{statistics.median(values):.0f}",
             f"{np.percentile(values, 90):.0f}", f"{np.percentile(values, 95):.0f}",
             f"{max(values)}", sum(value == 0 for value in values)]
            for name, values in series
        ],
    )
    """),
    code("""\
    display(Markdown("### Набор 2. Сеть репозиториев: размер по центральности, цвет по сообществу"))

    repo_adj = defaultdict(dict)
    for (left, right), weight in all_repo_edges.items():
        repo_adj[left][right] = weight
        repo_adj[right][left] = weight


    def modularity(adjacency, node_labels: dict) -> float:
        twice = sum(sum(neighbours.values()) for neighbours in adjacency.values())
        if twice == 0:
            return 0.0
        strength = {node: sum(neighbours.values()) for node, neighbours in adjacency.items()}
        within = defaultdict(float)
        total = defaultdict(float)
        for node, neighbours in adjacency.items():
            total[node_labels[node]] += strength[node]
            for neighbour, weight in neighbours.items():
                if node_labels[neighbour] == node_labels[node]:
                    within[node_labels[node]] += weight
        return sum(within[c] / twice - (total[c] / twice) ** 2 for c in total)


    def label_propagation(adjacency: dict, rounds: int = 30):
        node_labels = {node: index for index, node in enumerate(sorted(adjacency))}
        curve = []
        for _ in range(rounds):
            moved = False
            order = sorted(adjacency, key=lambda node: -sum(adjacency[node].values()))
            for node in order:
                if not adjacency[node]:
                    continue
                scores = defaultdict(float)
                for neighbour, weight in adjacency[node].items():
                    scores[node_labels[neighbour]] += weight
                best = min(scores, key=lambda label: (-scores[label], label))
                if node_labels[node] != best:
                    node_labels[node] = best
                    moved = True
            curve.append(modularity(adjacency, node_labels))
            if not moved:
                break
        return node_labels, curve


    communities, modularity_curve = label_propagation(repo_adj)
    community_sizes = Counter(communities.values())
    connected = [node for node in repo_adj if repo_adj[node]]

    positions = force_atlas_2(connected, {tuple(sorted(edge)): weight for edge, weight in all_repo_edges.items()}, n_iter=300, seed=7)
    # Communities stay discrete labels but are drawn on one continuous gradient ordered by community size.
    community_order = sorted(community_sizes, key=lambda cid: -community_sizes[cid])
    community_rank = {cid: rank for rank, cid in enumerate(community_order)}
    node_colors = np.array([community_rank[communities[node]] for node in connected], dtype=float)

    fig, ax = plt.subplots(figsize=(16, 14))
    for (left, right), weight in all_repo_edges.items():
        if left not in positions or right not in positions:
            continue
        ax.plot([positions[left][0], positions[right][0]], [positions[left][1], positions[right][1]],
                color="0.55", alpha=min(0.75, 0.15 + weight * 0.15), linewidth=0.5 + weight * 0.45, zorder=1)
    scatter = ax.scatter(
        [positions[node][0] for node in connected],
        [positions[node][1] for node in connected],
        s=[40 + 70 * repo_degree[node] for node in connected],
        c=node_colors,
        cmap=MONO,
        alpha=0.92,
        zorder=2,
        edgecolors="black",
        linewidths=0.4,
    )
    for node in sorted(connected, key=lambda node: -repo_degree[node])[:12]:
        ax.annotate(node.split("/")[-1][:18], positions[node], fontsize=8, xytext=(4, 4), textcoords="offset points")
    ax.set_title("Проекция репозиториев по общим авторам: размер по степени, цвет по сообществу", fontsize=14)
    ax.set_axis_off()
    colorbar = fig.colorbar(scatter, ax=ax, shrink=0.75, label="непрерывная шкала сообществ по размеру")
    colorbar.set_ticks(list(range(len(community_order))),
                       labels=[f"сообщество {rank} ({community_sizes[cid]} реп.)" for rank, cid in enumerate(community_order)])
    plt.tight_layout()
    plt.show()

    top_central = sorted(connected, key=lambda node: -repo_degree[node])[:18]
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.bar([node.split("/")[-1][-10:] for node in top_central], [repo_degree[node] for node in top_central],
           color=[MONO(community_rank[communities[node]] / max(1, len(community_order) - 1)) for node in top_central])
    ax.set_ylabel("взвешенная степень по общим авторам")
    ax.set_xlabel("репозиторий ИТМО (хвост имени)")
    ax.set_title("Самые центральные репозитории, цвет по сообществу")
    ax.tick_params(axis="x", rotation=60, labelsize=8)
    plt.tight_layout()
    plt.show()

    show_table(
        "Итоги набора 2",
        ["Показатель", "Значение"],
        [
            ["узлов в проекции", str(len(repo_adj))],
            ["узлов со связями", str(len(connected))],
            ["рёбер", str(len(all_repo_edges))],
            ["сообществ найдено", str(len(community_sizes))],
            ["модулярность", f"{max(modularity_curve):.3f}"],
        ],
    )
    """),
    code("""\
    display(Markdown("### Набор 3. Размеры компонент и сообществ, модулярность"))

    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    comp_sizes = sorted(component_sizes.values(), reverse=True)
    axes[0, 0].bar(range(1, len(comp_sizes) + 1), comp_sizes)
    axes[0, 0].set_title("Размеры компонент связности")
    axes[0, 0].set_xlabel("номер компоненты")
    axes[0, 0].set_ylabel("репозиториев")
    comm_sizes = sorted(community_sizes.values(), reverse=True)
    axes[0, 1].bar(range(1, len(comm_sizes) + 1), comm_sizes)
    axes[0, 1].set_title("Размеры сообществ")
    axes[0, 1].set_xlabel("ранг сообщества")
    axes[0, 1].set_ylabel("репозиториев")
    axes[1, 0].plot(range(1, len(modularity_curve) + 1), modularity_curve, marker="o")
    axes[1, 0].set_title("Модулярность по итерациям метки-пропаганды")
    axes[1, 0].set_xlabel("итерация")
    axes[1, 0].set_ylabel("Q")
    axes[1, 0].grid(alpha=0.3)
    axes[1, 1].hist(comp_sizes, bins=12, alpha=0.8)
    axes[1, 1].set_title("Распределение размеров компонент")
    axes[1, 1].set_xlabel("репозиториев в компоненте")
    axes[1, 1].set_ylabel("число компонент")
    plt.tight_layout()
    plt.show()

    show_table(
        "Числа набора 3",
        ["Показатель", "Значение"],
        [
            ["компонент всего", f"{len(component_sizes)} из {len(sel_ids)} репозиториев, включая одиночные"],
            ["крупнейшая компонента", f"{max(component_sizes.values())} репозиториев"],
            ["репозиториев без общих авторов (изоляцияты)",
             f"{sum(value == 1 for value in component_sizes.values())} из {len(sel_ids)}"],
            ["сообществ", f"{len(community_sizes)} только среди связанных репозиториев, изоляцияты вне их"],
            ["крупнейшее сообщество", str(max(community_sizes.values()))],
            ["модулярность", f"{max(modularity_curve):.3f}"],
        ],
    )
    """),
    code("""\
    display(Markdown("### Набор 4. Научная популярность против показателей GitHub"))

    mention_counts = [mention_by_repo.get(rid, 0) for rid in sel_ids]
    pairs = [
        ("число звёзд", stars, "число публикаций", pub_counts),
        ("число звёзд", stars, "число авторов", author_counts),
        ("число форков", fork_nums, "число публикаций", pub_counts),
        ("число форков", fork_nums, "число обратных цитирований", cite_counts),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.6))
    for ax, (xname, x, yname, y) in zip(axes.ravel(), pairs):
        mask = density_keep(x) & density_keep(y)
        ax.scatter(np.asarray(x)[mask], np.asarray(y)[mask], alpha=0.6, s=36, color="seagreen")
        ax.set_xlabel(xname)
        ax.set_ylabel(yname)
        ax.set_title(f"{xname} и {yname}, rho Спирмена={spearmanr(x, y).statistic:.2f}, без {int(np.count_nonzero(~mask))} выбросов")
    plt.tight_layout()
    plt.show()

    ordered = sorted(sel_ids, key=lambda rid: -len(citing_by_repo.get(rid, set())))[:12]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), sharex=True)
    ticks = [rid.split("/")[-1][-12:] for rid in ordered]
    axes[0].bar(range(len(ordered)), [len(citing_by_repo.get(rid, set())) for rid in ordered])
    axes[0].set_ylabel("число цитирующих работ")
    axes[0].set_title("12 репозиториев ИТМО с наибольшим числом обратных цитирований")
    axes[1].bar(range(len(ordered)), [int(repos.get(rid, {}).get("stars_num") or 0) for rid in ordered], color="darkorange")
    axes[1].set_ylabel("число звёзд GitHub")
    axes[1].set_title("Те же репозитории: звёзды")
    for ax in axes:
        ax.set_xticks(range(len(ordered)), ticks, rotation=45, ha="right", fontsize=8)
        ax.set_xlabel("репозиторий ИТМО (хвост имени)")
    plt.tight_layout()
    plt.show()

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    for ax, (name, values) in zip(axes, [("число звёзд", stars), ("число форков", fork_nums), ("число релевантных URL", mention_counts)]):
        mask = density_keep(values) & density_keep(cite_counts)
        ax.scatter(np.asarray(values)[mask], np.asarray(cite_counts)[mask], alpha=0.6, s=34, color="seagreen")
        ax.set_xlabel(name)
        ax.set_ylabel("число цитирующих работ")
        ax.set_title(f"{name} против цитирований, без выбросов по плотности")
    plt.tight_layout()
    plt.show()
    """),
    code("""\
    display(Markdown("### Набор 5. Пересечения авторов статей и разработчиков кода"))

    both = sum(1 for rid in sel_ids if authors_by_repo[rid] & developers_by_repo[rid])
    only_authors = sum(1 for rid in sel_ids if authors_by_repo[rid] - developers_by_repo[rid])
    only_devs = sum(1 for rid in sel_ids if developers_by_repo[rid] - authors_by_repo[rid])
    neither = sum(1 for rid in sel_ids if not authors_by_repo[rid] and not developers_by_repo[rid])

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    axes[0].bar(["и авторы, и разработчики", "только авторы", "только разработчики", "никого"],
                [both, only_authors, only_devs, neither])
    axes[0].set_title("Типы перекрытия по репозиториям")
    axes[0].tick_params(axis="x", rotation=20)
    axes[0].set_ylabel("репозиториев")
    axes[1].bar(["авторы с GitHub", "авторы без GitHub"],
                [len(author_ids & github_person_ids), len(author_ids - github_person_ids)])
    axes[1].set_title("Покрытие авторов логином GitHub")
    axes[1].set_ylabel("персон")
    overlap_mask = density_keep(author_counts) & density_keep(dev_counts)
    axes[2].scatter(np.asarray(author_counts)[overlap_mask], np.asarray(dev_counts)[overlap_mask], alpha=0.6, s=34, color="seagreen")
    limit = max(max(author_counts), max(dev_counts)) + 1
    axes[2].plot([0, limit], [0, limit], linestyle="--", color="grey")
    axes[2].set_xlabel("авторов")
    axes[2].set_ylabel("разработчиков по contributors")
    axes[2].set_title("Авторы и разработчики одного проекта")
    plt.tight_layout()
    plt.show()

    ranked = sorted(sel_ids, key=lambda rid: (len(authors_by_repo[rid]), len(developers_by_repo[rid])), reverse=True)
    grid = np.array([[len(authors_by_repo[rid]), len(developers_by_repo[rid]),
                      len(authors_by_repo[rid] & developers_by_repo[rid])] for rid in ranked])

    fig, axes = plt.subplots(1, 2, figsize=(15, 5.2))
    image = axes[0].imshow(grid.T, aspect="auto", cmap=MONO)
    axes[0].set_yticks(range(3), ["авторы", "разработчики", "пересечение"])
    axes[0].set_xlabel("репозиторий ИТМО, сортировка по размеру команды")
    axes[0].set_title("Матрица команда против разработки")
    fig.colorbar(image, ax=axes[0], shrink=0.8, label="число людей")
    axes[1].bar([rid.split("/")[-1][-10:] for rid in ranked[:25]],
                [len(authors_by_repo[rid] & developers_by_repo[rid]) for rid in ranked[:25]])
    axes[1].set_title("Пересечение авторов и разработчиков, первые 25 проектов")
    axes[1].set_xlabel("репозиторий ИТМО (хвост имени)")
    axes[1].set_ylabel("общих авторов и разработчиков")
    axes[1].tick_params(axis="x", rotation=70, labelsize=7)
    plt.tight_layout()
    plt.show()

    no_pub_repos = sum(1 for rid in sel_ids if not authors_by_repo[rid])
    no_dev_repos = sum(1 for rid in sel_ids if not developers_by_repo[rid])
    display(Markdown(
        f"Пересечение считает только людей в обоих списках: автор приходит из статей репозитория, "
        f"разработчик из поля contributors с привязанным GitHub-логином. "
        f"{no_pub_repos} репозиториев из {len(sel_ids)} вообще без авторов статей, "
        f"{no_dev_repos} без сопоставленных разработчиков, поэтому столбцы маленькие."
    ))
    """),
    code("""\
    display(Markdown("### Набор 6. Матрица связей научных коллективов и переходы ПО между ними"))

    display(Markdown(
        "Обе матрицы ограничены 14 подразделениями с наибольшим числом авторов и считают только тех людей, "
        "у которых подразделение известно в графе: авторы без привязанного подразделения в ячейки не попадают, "
        "поэтому значения заметно меньше общего числа соавторских пар."
    ))

    dept_name = {}
    for row in person_departments:
        if row.get("department_id"):
            dept_name[row["department_id"]] = row.get("department_ru") or row.get("department") or row["department_id"]

    dept_authors = Counter()
    for person, depts in dept_by_person.items():
        if person in author_ids:
            for dept in depts:
                dept_authors[dept] += 1
    top_depts = [dept for dept, _ in dept_authors.most_common(14)]

    coauthor_dept = Counter()
    for (left, right), weight in coauthor_edges.items():
        for first in dept_by_person.get(left, set()) & set(top_depts):
            for second in dept_by_person.get(right, set()) & set(top_depts):
                if first != second:
                    coauthor_dept[(first, second)] += weight

    cross_dept = Counter()
    for rid in sel_ids:
        depts = sorted(depts_by_repo.get(rid, set()) & set(top_depts))
        for first, second in combinations(depts, 2):
            cross_dept[(first, second)] += 1

    grid_dept = np.zeros((len(top_depts), len(top_depts)))
    for (first, second), weight in coauthor_dept.items():
        grid_dept[top_depts.index(first), top_depts.index(second)] = weight
        grid_dept[top_depts.index(second), top_depts.index(first)] = weight

    fig, axes = plt.subplots(1, 2, figsize=(17, 7))
    image = axes[0].imshow(grid_dept, cmap=MONO)
    axes[0].set_xticks(range(len(top_depts)), [dept_name.get(d, d)[:18] for d in top_depts], rotation=75, ha="right", fontsize=7)
    axes[0].set_yticks(range(len(top_depts)), [dept_name.get(d, d)[:18] for d in top_depts], fontsize=7)
    axes[0].set_title("Соавторство между подразделениями")
    fig.colorbar(image, ax=axes[0], shrink=0.8, label="пар соавторства")
    grid_cross = np.zeros((len(top_depts), len(top_depts)))
    for (first, second), weight in cross_dept.items():
        grid_cross[top_depts.index(first), top_depts.index(second)] = weight
        grid_cross[top_depts.index(second), top_depts.index(first)] = weight
    image2 = axes[1].imshow(grid_cross, cmap="Blues")
    axes[1].set_xticks(range(len(top_depts)), [dept_name.get(d, d)[:18] for d in top_depts], rotation=75, ha="right", fontsize=7)
    axes[1].set_yticks(range(len(top_depts)), [dept_name.get(d, d)[:18] for d in top_depts], fontsize=7)
    axes[1].set_title("Общие репозитории двух подразделений")
    fig.colorbar(image2, ax=axes[1], shrink=0.8, label="репозиториев")
    plt.tight_layout()
    plt.show()

    dept_nodes = top_depts
    dept_edges = {tuple(sorted(pair)): weight for pair, weight in cross_dept.items()}
    dept_positions = force_atlas_2(dept_nodes, dept_edges, n_iter=240, seed=11)
    fig, ax = plt.subplots(figsize=(13.5, 13.5))
    for (first, second), weight in cross_dept.items():
        ax.plot([dept_positions[first][0], dept_positions[second][0]],
                [dept_positions[first][1], dept_positions[second][1]],
                color="steelblue", alpha=min(0.85, 0.2 + weight * 0.12), linewidth=0.8 + weight * 0.7)
    scatter = ax.scatter([dept_positions[dept][0] for dept in dept_nodes],
                         [dept_positions[dept][1] for dept in dept_nodes],
                         s=[48 + 8 * dept_authors[dept] for dept in dept_nodes],
                         c=[dept_authors[dept] for dept in dept_nodes], cmap=MONO, edgecolors="black", zorder=3)
    for dept in dept_nodes:
        ax.annotate(dept_name.get(dept, dept)[:24], dept_positions[dept], fontsize=9, alpha=0.9)
    fig.colorbar(scatter, ax=ax, label="авторов", shrink=0.75)
    ax.set_title("Переходы ПО между коллективами: узел подразделение, ребро общий репозиторий")
    ax.set_axis_off()
    plt.tight_layout()
    plt.show()

    top_dept_set = set(top_depts)
    dept_linked_authors = sum(1 for person in author_ids if dept_by_person.get(person))
    dept_covered_edges = sum(
        1 for (left, right) in coauthor_edges
        if dept_by_person.get(left, set()) & top_dept_set and dept_by_person.get(right, set()) & top_dept_set
    )

    show_table(
        "Межподразделенческие связки, набор 6",
        ["Показатель", "Значение"],
        [
            ["авторов выборки с хотя бы одним подразделением", f"{dept_linked_authors} из {len(author_ids)}"],
            ["подразделений показано в матрицах", f"{len(top_depts)} из {len(set(dept_name))} (14 с наибольшим числом авторов)"],
            ["пар соавторства с обоими авторами в этих 14 подразделениях", f"{dept_covered_edges} из {len(coauthor_edges)}"],
            ["подразделений в выборке", str(len(set().union(*(depts_by_repo.get(rid, set()) for rid in sel_ids))))],
            ["пар подразделений через соавторство", f"{len(coauthor_dept)} только внутри показанных 14 подразделений"],
            ["пар подразделений через общий репозиторий", f"{len(cross_dept)} только внутри показанных 14 подразделений"],
            ["репозиториев с двумя и более подразделениями", f"{multi_dept} из {len(sel_ids)}"],
        ],
    )
    """),
    code("""\
    display(Markdown("### Набор 7. Пересечения четырёх способов переиспользования и доля внешних случаев"))

    science_ids = {rid for rid in sel_ids if citing_by_repo.get(rid) or rid in mention_repos}
    way_names = ["правки в форках", "научное применение", "импорты из поиска кода", "зависимости на PyPI"]
    way_sets = {
        "правки в форках": set(repos_changed_forks),
        "научное применение": science_ids,
        "импорты из поиска кода": set(hit_repos),
        "зависимости на PyPI": set(),
    }

    grid_ways = np.array([[len(way_sets[a] & way_sets[b]) for b in way_names] for a in way_names])
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    image = axes[0].imshow(grid_ways, cmap="Blues")
    axes[0].set_xticks(range(4), way_names, rotation=20, ha="right", fontsize=8)
    axes[0].set_yticks(range(4), way_names, fontsize=8)
    for i in range(4):
        for j in range(4):
            axes[0].text(j, i, str(grid_ways[i, j]), ha="center", va="center", fontsize=9)
    axes[0].set_title("Парные пересечения способов, репозиториев")
    fig.colorbar(image, ax=axes[0], shrink=0.8)

    counts_per_way = Counter()
    for rid in sel_ids:
        active = [name for name in way_names if rid in way_sets[name]]
        counts_per_way[len(active)] += 1
    axes[1].bar([str(key) for key in sorted(counts_per_way)], [counts_per_way[key] for key in sorted(counts_per_way)])
    axes[1].set_title("Сколько способов найдено у одного репозитория")
    axes[1].set_xlabel("число способов")
    axes[1].set_ylabel("репозиториев")
    plt.tight_layout()
    plt.show()

    fig, ax = plt.subplots(figsize=(11, 5))
    labels_combo = ["только форки", "только наука", "только поиск кода", "форки и наука", "наука и поиск кода", "все три"]
    combos = [
        len(way_sets["правки в форках"] - way_sets["научное применение"] - way_sets["импорты из поиска кода"]),
        len(way_sets["научное применение"] - way_sets["правки в форках"] - way_sets["импорты из поиска кода"]),
        len(way_sets["импорты из поиска кода"] - way_sets["правки в форках"] - way_sets["научное применение"]),
        len(way_sets["правки в форках"] & way_sets["научное применение"] - way_sets["импорты из поиска кода"]),
        len(way_sets["научное применение"] & way_sets["импорты из поиска кода"] - way_sets["правки в форках"]),
        len(way_sets["правки в форках"] & way_sets["научное применение"] & way_sets["импорты из поиска кода"]),
    ]
    ax.bar(labels_combo, combos)
    ax.set_title("Исключительные комбинации способов")
    ax.set_ylabel("репозиториев")
    ax.tick_params(axis="x", rotation=20)
    plt.tight_layout()
    plt.show()

    cited_scope = [row for row in cited_by if set(row.get("source_repos") or []) & sel_ids]
    cited_ids_in = {row["citing_id"] for row in cited_scope if row.get("in_graph")}
    cited_ids_out = {row["citing_id"] for row in cited_scope if row["citing_id"] not in cited_ids_in}
    external_rows = [
        ["правки в форках", changed_owner.get("external", 0) + changed_owner.get("unknown", 0), len(changed_forks)],
        ["научные цитирования", len(cited_ids_out), len(cited_ids_in | cited_ids_out)],
        ["импорты из поиска кода", len(all_external), len(all_external)],
        ["зависимости на PyPI", 0, 0],
    ]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    axes[0].bar([row[0] for row in external_rows], [row[1] for row in external_rows],
                bottom=[row[2] - row[1] for row in external_rows], alpha=0.75)
    axes[0].bar([row[0] for row in external_rows], [row[1] for row in external_rows], alpha=0.95, label="внешние или неизвестные")
    axes[0].set_title("Внешние и неизвестные случаи по способам")
    axes[0].tick_params(axis="x", rotation=18)
    axes[0].set_ylabel("объектов")
    shares = [100 * row[1] / row[2] if row[2] else 0 for row in external_rows]
    axes[1].barh([row[0] for row in external_rows], shares, alpha=0.9)
    axes[1].set_title("Доля внешних и неизвестных, %")
    axes[1].set_xlabel("процент")
    for index, value in enumerate(shares):
        axes[1].text(value + 1, index, f"{value:.0f}%", va="center", fontsize=9)
    plt.tight_layout()
    plt.show()

    show_table(
        "Способы переиспользования, набор 7",
        ["Способ", "Репозиториев", "Внешних или неизвестных", "Что это значит"],
        [
            ["правки в форках", str(len(way_sets["правки в форках"])), str(changed_owner.get("external", 0) + changed_owner.get("unknown", 0)), "коммиты или слитый pull request"],
            ["научное применение", str(len(science_ids)), str(len(cited_ids_out)), "цитирование или URL в тексте, не запуск кода"],
            ["импорты из поиска кода GitHub", str(len(hit_repos)), str(len(all_external)), "непроверенное совпадение, проверка вручную не выполнена"],
            ["зависимости на PyPI", "0", "0",
             "пакеты связаны с репозиториями ИТМО, но проекты, которые их используют, не выявлены: метод даёт нули во всех пересечениях"],
        ],
    )
    """),
    code("""\
    display(Markdown("### Набор 8. Социальные расстояния отдельно по способам"))

    co_full = defaultdict(set)
    for people in authors_by_pub.values():
        people = list(people)
        for first, second in combinations(people, 2):
            co_full[first].add(second)
            co_full[second].add(first)


    def social_distance(source: str, targets: set, limit: int = 2) -> int | None:
        if not targets:
            return None
        if source in targets:
            return 0
        seen = {source}
        frontier = [source]
        for depth in range(1, limit + 1):
            nxt = []
            for node in frontier:
                for neighbour in co_full.get(node, ()):
                    if neighbour in targets:
                        return depth
                    if neighbour not in seen:
                        seen.add(neighbour)
                        nxt.append(neighbour)
            frontier = nxt
            if not frontier:
                break
        return None


    buckets = ["0", "1", "2", "более 2", "нет сопоставления"]


    def bucket_name(distance) -> str:
        if distance is None:
            return "более 2"
        return str(distance)


    fork_distance = Counter()
    fork_events = 0
    for row in changed_forks:
        if row["repo_id"] not in sel_ids:
            continue
        fork_events += 1
        persons = login_to_person.get(str(row.get("fork_owner", "")).lower(), set())
        team = authors_by_repo.get(row["repo_id"], set()) | developers_by_repo.get(row["repo_id"], set())
        if not persons or not team:
            fork_distance["нет сопоставления"] += 1
            continue
        distances = [social_distance(person, team) for person in persons]
        best = min((value for value in distances if value is not None), default=None)
        fork_distance[bucket_name(best) if best is not None else "нет сопоставления"] += 1

    cite_distance = Counter()
    cite_events = 0
    for row in cited_scope:
        citing = authors_by_pub.get(row["citing_id"], set())
        for rid in set(row.get("source_repos") or []) & sel_ids:
            cite_events += 1
            team = authors_by_repo.get(rid, set())
            if citing & team:
                cite_distance["0"] += 1
            elif not citing:
                cite_distance["нет сопоставления"] += 1
            else:
                distances = [social_distance(person, team) for person in citing]
                best = min((value for value in distances if value is not None), default=None)
                cite_distance[bucket_name(best) if best is not None else "более 2"] += 1

    hit_distance = Counter({"нет сопоставления": len(all_external)})
    dep_distance = Counter({"нет сопоставления": len(linked_packages)})
    distance_sets = [
        ("правки в форках", fork_distance, fork_events),
        ("научные цитирования", cite_distance, cite_events),
        ("импорты из поиска кода", hit_distance, len(all_external)),
        ("зависимости на PyPI", dep_distance, len(linked_packages)),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(15, 5.4))
    bottom = np.zeros(len(buckets))
    palette = ["#1b7837", "#5aae61", "#a6d96a", "#fdae61", "0.55"]
    for (name, counter, total), color in zip(distance_sets, palette):
        values = np.array([counter.get(bucket, 0) / total * 100 if total else 0 for bucket in buckets])
        axes[0].bar(buckets, values, bottom=bottom, label=f"{name} (n={total})", color=color, alpha=0.85)
        bottom += values
    axes[0].set_title("Распределение социальных расстояний по способам, %")
    axes[0].set_ylabel("доля событий, %")
    axes[0].set_xlabel("расстояние по соавторству")
    axes[0].legend(fontsize=8)
    axes[0].tick_params(axis="x", rotation=15)
    coverage = [[counter.get(bucket, 0) for bucket in buckets] for _, counter, _ in distance_sets]
    image = axes[1].imshow(np.array(coverage), cmap="Greens", aspect="auto")
    axes[1].set_xticks(range(len(buckets)), buckets, rotation=15)
    axes[1].set_yticks(range(4), [name for name, _, _ in distance_sets], fontsize=8)
    for i, row in enumerate(coverage):
        for j, value in enumerate(row):
            axes[1].text(j, i, str(value), ha="center", va="center", fontsize=9)
    axes[1].set_title("Число событий по расстояниям")
    fig.colorbar(image, ax=axes[1], shrink=0.8)
    plt.tight_layout()
    plt.show()

    fig, ax = plt.subplots(figsize=(9, 4.6))
    mapped = [fork_events - fork_distance.get("нет сопоставления", 0),
              cite_events - cite_distance.get("нет сопоставления", 0), 0, 0]
    ax.bar([name for name, _, _ in distance_sets], mapped, label="сопоставлено с персоной PAUK")
    ax.bar([name for name, _, _ in distance_sets],
           [total - value for (_, _, total), value in zip(distance_sets, mapped)],
           bottom=mapped, alpha=0.45, label="без сопоставления")
    ax.set_title("Покрытие сопоставления акторов, набор 8")
    ax.set_ylabel("событий")
    ax.legend()
    ax.tick_params(axis="x", rotation=15)
    plt.tight_layout()
    plt.show()

    show_table(
        "Числа набора 8",
        ["Способ", "Событий", "Расстояние 0", "1", "2", "более 2", "нет сопоставления"],
        [
            [name, str(total)] + [str(counter.get(bucket, 0)) for bucket in buckets]
            for name, counter, total in distance_sets
        ],
    )
    """),
    code("""\
    display(Markdown("### Набор 9. Динамика первых научных следов и изменений форков"))

    year_fields = ["fork_created_year", "own_commit_year", "pr_created_year", "pr_merged_year", "change_year"]
    filled = Counter()
    for row in matrix["forks"]:
        for field in year_fields:
            if row.get(field):
                filled[field] += 1

    fig, axes = plt.subplots(2, 2, figsize=(15, 9))
    years = sorted({row["fork_created_year"] for row in matrix["forks"] if row.get("fork_created_year")})
    created = Counter(row["fork_created_year"] for row in matrix["forks"] if row.get("fork_created_year"))
    changed_year = Counter(row["change_year"] for row in matrix["forks"] if row.get("change_year"))
    merged_year = Counter(row["pr_merged_year"] for row in matrix["forks"] if row.get("pr_merged_year"))
    width = 0.27
    x_years = np.arange(len(years))
    axes[0, 0].bar(x_years - width, [created.get(year, 0) for year in years], width, label="создан форк")
    axes[0, 0].bar(x_years, [changed_year.get(year, 0) for year in years], width, label="своя правка")
    axes[0, 0].bar(x_years + width, [merged_year.get(year, 0) for year in years], width, label="слитый pull request")
    axes[0, 0].set_xticks(x_years, years)
    axes[0, 0].set_title("События форков по годам")
    axes[0, 0].set_ylabel("форков")
    axes[0, 0].legend(fontsize=8)
    axes[0, 0].tick_params(axis="x", rotation=45)

    axes[0, 1].barh([field for field in year_fields], [filled.get(field, 0) for field in year_fields])
    axes[0, 1].set_title(f"Заполненность годовых полей из {len(matrix['forks'])} форков")
    axes[0, 1].set_xlabel("форков с датой")

    first_cite_year = {}
    for row in cited_scope:
        if not row.get("year"):
            continue
        for rid in set(row.get("source_repos") or []) & sel_ids:
            value = int(row["year"])
            first_cite_year[rid] = min(first_cite_year.get(rid, value), value)
    per_year_new = Counter(first_cite_year.values())
    axis = axes[1, 0]
    axis.bar(sorted(per_year_new), [per_year_new[year] for year in sorted(per_year_new)])
    axis.plot(sorted(per_year_new), np.cumsum([per_year_new[year] for year in sorted(per_year_new)]),
              color="crimson", marker="o", label="накопленно")
    axis.set_title("Год первого обратного цитирования по репозиторию")
    axis.set_ylabel("репозиториев")
    axis.legend(fontsize=8)
    axis.tick_params(axis="x", rotation=45)

    created_repo_year = []
    for rid, year in sorted(first_cite_year.items()):
        repo_year = str(repos.get(rid, {}).get("created_at") or "")[:4]
        if repo_year.isdigit():
            created_repo_year.append((int(repo_year), year))
    axes[1, 1].scatter([pair[0] for pair in created_repo_year], [pair[1] for pair in created_repo_year], alpha=0.7, s=34)
    limits = [min(x for x, _ in created_repo_year), max(y for _, y in created_repo_year)]
    axes[1, 1].plot(limits, limits, linestyle="--", color="grey")
    axes[1, 1].set_title("Год создания репозитория и год первого цитирования")
    axes[1, 1].set_xlabel("год создания")
    axes[1, 1].set_ylabel("год цитирования")
    plt.tight_layout()
    plt.show()

    months = sorted({date[:7] for _, _, _, date in commit_rows if date})
    monthly = Counter(date[:7] for _, _, _, date in commit_rows if date)
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.6))
    axes[0].plot(months, [monthly[month] for month in months], marker="o")
    axes[0].set_title("Коммиты в форках по месяцам")
    axes[0].set_ylabel("коммитов")
    axes[0].tick_params(axis="x", rotation=60, labelsize=7)
    axes[1].scatter([created.get(year, 0) for year in years], [changed_year.get(year, 0) for year in years], alpha=0.75, s=34)
    for year in years:
        axes[1].annotate(str(year), (created.get(year, 0), changed_year.get(year, 0)), fontsize=7)
    axes[1].set_xlabel("созданные форки")
    axes[1].set_ylabel("форки с правками")
    axes[1].set_title("Связка создания форка и правки по годам")
    plt.tight_layout()
    plt.show()

    show_table(
        "Надёжность дат, набор 9",
        ["Поле", "Заполнено", "Доля"],
        [[field, str(filled.get(field, 0)), pct(filled.get(field, 0), len(matrix["forks"]))] for field in year_fields]
        + [["год первого цитирования", str(len(first_cite_year)), pct(len(first_cite_year), len(sel_ids))]],
    )
    """),
    md("""\
    ## Чувствительность выборки

    Проверка строгого правила отбора против широкого исключает 13 репозиториев с основанием `login_or_profile`. Непроверенные совпадения поиска кода остаются верхней границей. Таблица показывает, что основные доли меняются мало.
    """),
    code("""\
    strict_ids = {rid for rid in sel_ids if owner_basis.get(rid) != "login_or_profile"}
    weak_ids = sel_ids - strict_ids
    sensitivity_rows = []
    for name, ids in [
        ("вся выборка (broad)", sel_ids),
        ("strict", strict_ids),
        ("только login_or_profile", weak_ids),
    ]:
        n = len(ids)
        sensitivity_rows.append([
            name, str(n),
            f"{len(ids & repos_changed_forks)} / {pct(len(ids & repos_changed_forks), n)}",
            f"{len(ids & mention_repos)} / {pct(len(ids & mention_repos), n)}",
            f"{len(ids & set(citing_by_repo))} / {pct(len(ids & set(citing_by_repo)), n)}",
            f"{len(ids & hit_repos)} / {pct(len(ids & hit_repos), n)}",
        ])

    show_table(
        "Чувствительность к правилу отбора",
        ["Выборка", "Репозиториев", "Форки с правками", "URL в тексте", "Цитирования", "Совпадения поиска кода"],
        sensitivity_rows,
    )

    fig, ax = plt.subplots(figsize=(11, 5))
    categories = ["форки с правками", "URL в тексте", "цитирования", "поиск кода"]
    x_positions = np.arange(len(categories))
    width = 0.25
    for offset, row in zip([-1.5, -0.5, 0.5], sensitivity_rows):
        values = [float(row[column].split("/")[1].strip().rstrip("%")) for column in (2, 3, 4, 5)]
        ax.bar(x_positions + offset * width, values, width, label=row[0])
    ax.set_xticks(x_positions, categories)
    ax.set_ylabel("доля репозиториев, %")
    ax.set_title("Чувствительность к правилу отбора")
    ax.legend()
    plt.tight_layout()
    plt.show()
    """),
    md("""\
    ## Семь итоговых аналитических таблиц

    Все семь витрин собраны из уже посчитанных переменных блокнота. Единица строки и поля соответствуют разделу 4 файла вопросов. PageRank, посредничество, внешние организации цитирующих и даты применений кода ещё не вычислены: в соответствующих колонках это отмечено отдельно.
    Все счётчики считают только объекты с нужным свойством: пары репозиториев существуют лишь при общих авторах статей, подразделения видны только у привязанных к ним людей, задержка цитирования только при известных годах, сопоставление людей только по GitHub-логину. Числа меньше полного объёма выборки не из-за потери данных, а потому что свойство есть не у всех; знаменатели подписаны в каждой таблице.
    """),
    code("""\
    show_table(
        "Таблица 1. Состав графа",
        ["Сущность или связь", "Число", "В выборке ИТМО", "Пропуски и границы"],
        [
            ["узлы: репозитории", str(len(repos)), str(len(sel_ids)), "выборка задана отбором владельца"],
            ["узлы: персоны", str(len(persons)), str(len(author_ids)), "привязка к выбору только через статьи"],
            ["узлы: публикации", str(len(publications)), str(len(set().union(*pubs_by_repo.values()))), "в выборке только IMPLEMENTS"],
            ["связь IMPLEMENTS", str(len(implements)), str(sum(len(v) for v in pubs_by_repo.values())), f"репозиториев без связей: {len(sel_ids - set(pubs_by_repo))}"],
            ["связь авторства статей", str(len(authored)), "по авторам публикаций выборки", "связывает персону и публикацию"],
            ["персоны с GitHub-логином", str(len(github_person_ids)), str(len(author_ids & github_person_ids)), "без логина сопоставление невозможно"],
            ["привязки людей к подразделениям", str(len(person_departments)), "по авторам выборки", "не все авторы есть в каталоге"],
            ["релевантные URL на репозитории выборки", str(mention_pairs), str(len(mention_repos & sel_ids)), "текстовый поиск, не факт запуска кода"],
            ["связки цитирований в охвате", str(len(cited_scope)), str(len(citing_works)), "OpenAlex, без внешних организаций"],
            ["форки в сборе", str(len(forks)), str(len(repos_with_forks)), f"из них с правками: {len(repos_changed_forks)}"],
            ["репозиториев с совпадением поиска кода", str(len(hit_repos)), str(len(hit_repos)), "непроверенные совпадения, верхняя граница"],
        ],
    )

    ranked_profile = sorted(
        sel_ids,
        key=lambda rid: (-len(pubs_by_repo.get(rid, set())), -len(authors_by_repo.get(rid, set()))),
    )
    show_table(
        "Таблица 2. Научный профиль репозиториев, первые 15",
        ["Репозиторий", "Публикации", "Авторы", "Разработчики", "Подразделения", "URL", "Звёзды", "Форки"],
        [
            [
                rid.split("/")[-1],
                str(len(pubs_by_repo.get(rid, set()))),
                str(len(authors_by_repo.get(rid, set()))),
                str(len(developers_by_repo.get(rid, set()))),
                str(len(depts_by_repo.get(rid, set()))),
                str(mention_by_repo.get(rid, 0)),
                str(int(repos.get(rid, {}).get("stars_num") or 0)),
                str(int(repos.get(rid, {}).get("forks_num") or 0)),
            ]
            for rid in ranked_profile[:15]
        ] + [
            ["все 126 репозитория: медиана", f"{statistics.median(pub_counts):.0f}", f"{statistics.median(author_counts):.0f}",
             f"{statistics.median(dev_counts):.0f}", f"{statistics.median(dept_counts):.0f}", "-",
             f"{statistics.median(stars):.0f}", f"{statistics.median(fork_nums):.0f}"],
        ],
    )

    struct_rank = sorted(sel_ids, key=lambda rid: -repo_degree.get(rid, 0))
    show_table(
        "Таблица 3. Структурные метрики проекции репозиториев по общим авторам, первые 15",
        ["Репозиторий", "Рёбер", "Взвешенная степень", "Компонента", "Сообщество (номер на шкале рисунка)", "PageRank", "Посредничество"],
        [
            [
                rid.split("/")[-1],
                str(sum(1 for (left, right) in all_repo_edges if rid in (left, right))),
                str(repo_degree.get(rid, 0)),
                str(component_sizes.get(find(rid), 1)),
                str(community_rank[communities[rid]]) if rid in communities else "нет рёбер",
                "не посчитано",
                "не посчитано",
            ]
            for rid in struct_rank[:15]
        ],
    )

    def team_density(rid: str) -> str:
        team = sorted(authors_by_repo.get(rid, set()))
        if not team:
            return "нет авторов статей"
        if len(team) < 2:
            return "команда из одного автора"
        pairs = sum(1 for left, right in combinations(team, 2) if coauthor_edges.get((left, right)) or coauthor_edges.get((right, left)))
        return f"{pairs / (len(team) * (len(team) - 1) / 2):.2f}"

    team_rank = sorted(sel_ids, key=lambda rid: -len(authors_by_repo.get(rid, set())))
    show_table(
        "Таблица 4. Связи научных коллективов, первые 15 (плотность = доля пар авторов, состоящих в соавторстве по статьям выборки)",
        ["Репозиторий", "Команда", "Подразделений", "Плотность соавторства", "Авторы и разработчики одновременно"],
        [
            [
                rid.split("/")[-1],
                str(len(authors_by_repo.get(rid, set()))),
                str(len(depts_by_repo.get(rid, set()))),
                team_density(rid),
                str(len(authors_by_repo.get(rid, set()) & developers_by_repo.get(rid, set()))),
            ]
            for rid in team_rank[:15]
        ],
    )

    spread_rank = sorted(sel_ids, key=lambda rid: -len(citing_by_repo.get(rid, set())))
    spread_rows = []
    for rid in spread_rank[:12]:
        citing = citing_by_repo.get(rid, set())
        if not citing:
            continue
        team = authors_by_repo.get(rid, set())
        citing_authors = set().union(*(authors_by_pub.get(cid, set()) for cid in citing))
        overlap = len(citing_authors & team)
        lag = min(lag_by_repo.get(rid, []), default=None)
        spread_rows.append([
            rid.split("/")[-1],
            str(len(citing)),
            f"{overlap} из {len(citing_authors)}",
            f"{lag}" if lag is not None else "нет годов",
            "не посчитано",
        ])
    show_table(
        "Таблица 5. Научное распространение, первые 12",
        ["Репозиторий", "Цитирующие работы", "Авторы цитирований из команды", "Задержка до первого цитирования, лет", "Внешние организации"],
        spread_rows,
    )

    pair_rows = []
    for row in sorted(changed_forks, key=lambda r: -(r.get("own_commits") or 0))[:10]:
        pair_rows.append([
            row["repo_id"].split("/")[-1],
            f"{row.get('fork_owner', '')}/{row.get('fork_name', '')}",
            "правки в форке",
            str(row.get("event_year") or "нет года"),
            row.get("independence", "unknown"),
            "forks_classified и коммиты форка",
        ])
    for rid in sorted(hit_repos, key=lambda r: -len(hits_by_repo[r]))[:6]:
        external = sorted(hits_by_repo[rid])[0]
        pair_rows.append([
            rid.split("/")[-1],
            external,
            "импорт из поиска кода",
            "нет даты",
            "не сопоставлен",
            "непроверенное совпадение поиска кода",
        ])
    for row in linked_packages[:4]:
        pair_rows.append([
            row["repo_id"].split("/")[-1],
            row.get("package", ""),
            "зависимость на PyPI",
            "нет даты",
            "не сопоставлен",
            "pypi_names, имя пакета связано с репозиторием",
        ])
    show_table(
        "Таблица 6. Способы переиспользования по парам, примеры",
        ["Источник ИТМО", "Заимствующий проект", "Способ", "Год события", "Принадлежность", "Источник проверки"],
        pair_rows,
    )

    dist_rows = []
    for name, counter, total in distance_sets:
        def share(bucket: str) -> str:
            return pct(counter.get(bucket, 0), total) if total else "-"
        dist_rows.append([
            name,
            str(total),
            share("0"),
            share("1"),
            share("2"),
            share("более 2"),
            share("нет сопоставления"),
            "сопоставимы по способам, пары пока не нормализованы",
        ])
    show_table(
        "Таблица 7. Социальные расстояния по способам",
        ["Способ", "Пар", "Дистанция 0", "Дистанция 1", "Дистанция 2", "Дистанция >2", "Без сопоставления", "Достоверность"],
        dist_rows,
    )

    show_table(
        "Проверки качества данных",
        ["Проверка", "Статус", "Комментарий"],
        [
            ["IMPLEMENTS и URL в тексте", "учтено", "считаются раздельно"],
            ["Неизвестные даты не заменяются нулями", "учтено", "пропуски показаны строкой без года"],
            ["unknown не считается внешним или внутренним", "учтено", "показано отдельной категорией"],
            ["Разные даты fork, commit и PR", "учтено", "год события взят из отдельного поля forks_classified"],
            ["Исторические признаки не должны знать будущее", "не проверялось", "проверить перед моделированием"],
            ["KMeans по агрегатам", "учтено", "не назван сообществами графа"],
        ],
    )
    """),
    md("""\
    ## Итог и приоритеты

    Выборка из 126 репозиториев даёт ясную картину научного следа, но слабо покрывает переиспользование через GitHub: типичный проект имеет одну публикацию и несколько авторов, медианы звёзд и форков равны нулю. Форки с правками встречаются редко, а научный след без таких правок есть у большинства проектов.

    Главные разрывы: проверенные импорты и зависимости, контекст цитирований, графовые проекции и социальные расстояния. Пока эти данные не собраны, вопросы 23, 33-37 остаются открытыми, а вопросы 28-32 имеют статус `частично`.

    Порядок работ:

    1. Проверить вручную совпадения поиска кода GitHub и убрать случайные.
    2. Собрать единую таблицу пар источник-заимствующий проект без двойного счёта.
    3. Сопоставить акторов цитирований и форков с людьми и организациями.
    4. Построить графовые проекции и посчитать центральности, компоненты и сообщества.
    5. Повторить корреляции и проверить устойчивость на strict и broad выборках.

    Воспроизводимость: блокнот читает только локальные файлы. Генератор находится в `analysis/08_research_paper/report/10_notebook.py`, команда запуска приведена в его заголовке.
    """),
]


def main() -> None:
    notebook = nbformat.v4.new_notebook(cells=CELLS)
    notebook.metadata = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
    }
    client = NotebookClient(
        notebook,
        timeout=600,
        kernel_name="python3",
        resources={"metadata": {"path": str(NB.parent)}},
    )
    client.execute()
    NB.write_text(nbformat.writes(notebook), encoding="utf-8")
    print("written:", NB)


if __name__ == "__main__":
    main()
