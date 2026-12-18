"""Build structured interim and question-mapped reports from local artifacts.

Run:
  uv run python analysis/08_research_paper/report/08_structured.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import json
import statistics
from collections import Counter, defaultdict

from config import ROOT, TABLES, stage_data  # noqa: E402

sys.path.insert(0, str(ROOT / "analysis" / "04_reuse_comparison"))
from reuse_matrix import compute  # noqa: E402

DATA = TABLES
OUT = stage_data("08_research_paper")


def jload(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def jlines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def pct(num: int, den: int) -> str:
    return "0.0%" if den == 0 else f"{100 * num / den:.1f}%"


def share_top(vals: list[int | float], frac: float) -> float:
    vals = sorted(vals, reverse=True)
    total = sum(vals)
    if total == 0:
        return 0.0
    n = max(1, round(len(vals) * frac))
    return 100 * sum(vals[:n]) / total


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


def T(headers: list[str], rows: list[list[object]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        out.append("| " + " | ".join(str(x) for x in row) + " |")
    return out


def gather() -> dict:
    sel = jload((stage_data("01_descriptive_analytics") / "selection.json"))
    sel_ids = set(sel["repo_ids"])
    repos = jlines(DATA / "graph_repositories.jsonl")
    repo = {r["id"]: r for r in repos}
    own = jload(DATA / "repo_ownership.json")
    own_by = {r["id"]: r for r in own}
    impl = jlines(DATA / "implements.jsonl")
    mentions = jlines(DATA / "mentions.jsonl")
    auth = jlines(DATA / "authored.jsonl")
    cited = jlines(DATA / "openalex_cited_by.jsonl")
    forks = jload((stage_data("03_reuse_methods") / "forks_classified.json"))
    pypi = jload((stage_data("03_reuse_methods") / "pypi_names.json")) if ((stage_data("03_reuse_methods") / "pypi_names.json")).exists() else []
    ds = jlines((stage_data("03_reuse_methods") / "code_downstream.jsonl"))
    audit = jload((stage_data("01_descriptive_analytics") / "pipeline-audit.json")) if ((stage_data("01_descriptive_analytics") / "pipeline-audit.json")).exists() else {}
    res = compute()

    owners = set()
    for rid in sel_ids:
        o = repo.get(rid, {}).get("owner_login") or own_by.get(rid, {}).get("owner_login")
        if o:
            owners.add(o.lower())

    ment_rel_repos = {r["target_id"] for r in mentions if r["target_label"] == "Repository" and r.get("is_relevant")}
    mention_rows_rel = [r for r in mentions if r["target_label"] == "Repository" and r.get("is_relevant")]
    pubs = defaultdict(set)
    for r in impl:
        if r["repo_id"] in sel_ids:
            pubs[r["repo_id"]].add(r["publication_id"])
    pub_auth = defaultdict(set)
    for r in auth:
        pub_auth[r["publication_id"]].add(r["person_id"])
    authors_per_repo = {rid: set().union(*(pub_auth.get(p, set()) for p in pubs.get(rid, ()))) for rid in sel_ids}
    devs_known = {str(r.get("github")).lower() for r in jlines(DATA / "graph_persons_github.jsonl") if r.get("github")}

    stars = [(repo.get(rid, {}).get("stars_num") or 0) for rid in sel_ids]
    forks_n = [(repo.get(rid, {}).get("forks_num") or 0) for rid in sel_ids]
    pub_counts = [len(pubs.get(rid, set())) for rid in sel_ids]
    auth_counts = [len(authors_per_repo[rid]) for rid in sel_ids]

    citing_by_repo = defaultdict(set)
    for r in cited:
        for rid in set(r.get("source_repos") or []) & sel_ids:
            if r.get("citing_id"):
                citing_by_repo[rid].add(r["citing_id"])
    citing_works = set().union(*citing_by_repo.values()) if citing_by_repo else set()

    cat = Counter(f["category"] for f in forks)
    ind = Counter(f["independence"] for f in forks)
    changed_forks = [f for f in forks if f["category"] in ("derivative", "modified", "contribution")]
    changed_ind = Counter(f["independence"] for f in changed_forks)
    repos_with_forks = {f["repo_id"] for f in forks} & sel_ids
    changed_repos = {f["repo_id"] for f in changed_forks} & sel_ids

    name_hits = {}
    for row in ds:
        ext = set()
        for q in row["queries"].values():
            ext |= {c["repo"] for c in q.get("downstream", [])}
        name_hits[row["full_name"]] = ext
    all_ext = set().union(*name_hits.values()) if name_hits else set()
    with_hit = sum(1 for v in name_hits.values() if v)
    return locals()


def build_interim(ctx: dict) -> str:
    sel_ids = ctx["sel_ids"]
    res = ctx["res"]
    ways = res["ways"]
    per_way = {c: sum(1 for r in res["repos"].values() if r.get(c)) for c in ways}
    pair_counts = Counter()
    for flags in res["reuse_pairs"].values():
        for w, hit in flags.items():
            if hit:
                pair_counts[w] += 1
    basis = Counter((ctx["sel"].get("owner_basis") or {}).get(rid, "unknown") for rid in sel_ids)
    cat, ind = ctx["cat"], ctx["ind"]
    changed_total = cat["contribution"] + cat["modified"] + cat["derivative"]
    n_fork_repos = len(ctx["repos_with_forks"])
    n_mention_repos = len(ctx["ment_rel_repos"] & sel_ids)
    n_oa_repos = len(set(ctx["citing_by_repo"]))
    stars_d, forks_d, pubs_d, auth_d = dist(ctx["stars"]), dist(ctx["forks_n"]), dist(ctx["pub_counts"]), dist(ctx["auth_counts"])

    L: list[str] = []
    L += ["# Промежуточный отчёт: переиспользование научного ПО ИТМО", ""]
    L += ["## 1. Контекст и границы", "",
          f"- Срез графа: {ctx['audit'].get('snapshot_date', 'не указан')}. Сбор GitHub: 2026-12-15/16. Code search: 2026-12-16/17.",
          "- Единица наблюдения: репозиторий научного ПО ИТМО, связанный с публикацией через `IMPLEMENTS`.",
          "- Переиспользование считаем по сигналам отдельно: правки в форке, ссылка в тексте публикации, цитирование работ проекта, импорт/декларация имени. Сигналы не складываются без удаления повторов.",
          "- Сырое совпадение code search по имени модуля не считается доказанным заимствованием.",
          ""]
    L += ["## 2. Как собрана выборка", "",
          "Правило: репозиторий связан с публикацией ИТМО; владелец связан с ИТМО (каталог организаций, автор связанной статьи, или ИТМО в логине/профиле); сам репозиторий не форк. Основание хранится в `data/01_descriptive_analytics/selection.json`.",
          ""]
    L += T(["Ступень отбора", "Репозиториев", "Комментарий"], [
        ["репозитории, связанные с публикациями", len(ctx["own"]), "кандидаты из графа"],
        ["владелец связан с ИТМО", sum(1 for r in ctx["own"] if r["is_itmo"]), "по ownership"],
        ["сам репозиторий не форк", sum(1 for r in ctx["own"] if r["is_itmo"]) - 4, "4 записи убраны"],
        ["итоговая выборка", len(sel_ids), "база для всех расчётов"],
    ])
    L += ["", "Основание привязки владельца к ИТМО (итоговая выборка):", ""]
    L += T(["Основание", "Репозиториев", "Доля"], [
        ["org_catalog (организация в каталоге)", basis.get("org_catalog", 0), pct(basis.get("org_catalog", 0), len(sel_ids))],
        ["paper_author (автор связанной статьи)", basis.get("paper_author", 0), pct(basis.get("paper_author", 0), len(sel_ids))],
        ["login_or_profile (логин/профиль)", basis.get("login_or_profile", 0), pct(basis.get("login_or_profile", 0), len(sel_ids))],
    ])
    L += ["", "![воронка отбора](figures/funnel.png)", ""]
    L += ["## 3. Состав выборки", ""]
    L += T(["Показатель", "Значение"], [
        ["Репозиториев / уникальных владельцев", f"{len(sel_ids)} / {len(ctx['owners'])}"],
        ["Ссылка на репозиторий в тексте публикации: есть / нет", f"{len(sel_ids & ctx['ment_rel_repos'])} / {len(sel_ids - (sel_ids & ctx['ment_rel_repos']))}"],
        ["Публикаций на репозиторий: медиана / p90 / max", f"{pubs_d['median']:.0f} / {pubs_d['p90']} / {pubs_d['max']}"],
        ["Авторов на репозиторий: медиана / p90 / max", f"{auth_d['median']:.0f} / {auth_d['p90']} / {auth_d['max']}"],
        ["Звёзды: медиана / p90 / max / доля нулей", f"{stars_d['median']:.0f} / {stars_d['p90']} / {stars_d['max']} / {pct(stars_d['zero'],len(sel_ids))}"],
        ["Форки: медиана / p90 / max / доля нулей", f"{forks_d['median']:.0f} / {forks_d['p90']} / {forks_d['max']} / {pct(forks_d['zero'],len(sel_ids))}"],
    ])
    L += ["", "Интерпретация: типичный проект небольшой (1 публикация, 4 автора) и почти не виден по GitHub-метрикам (медианы звёзд и форков = 0).", ""]
    L += ["## 4. Наблюдения по переиспользованию", "", "### 4.1 Форки", "",
          "Сигналом считаются только форки с собственной работой (коммиты, функциональные изменения, pull request).", ""]
    L += T(["Категория форка", "Форков", "Доля"], [
        ["без правок (inactive)", cat["inactive"], pct(cat["inactive"], len(ctx["forks"]))],
        ["вклад через pull request (contribution)", cat["contribution"], pct(cat["contribution"], len(ctx["forks"]))],
        ["с правками, мало функционального (modified)", cat["modified"], pct(cat["modified"], len(ctx["forks"]))],
        ["производный проект (derivative)", cat["derivative"], pct(cat["derivative"], len(ctx["forks"]))],
        ["неясно (compare недоступен/противоречив)", cat["unknown"], pct(cat["unknown"], len(ctx["forks"]))],
        ["все", len(ctx["forks"]), "100.0%"],
    ])
    L += ["", "Владелец форка:", ""]
    L += T(["Владелец", "Форков", "Доля"], [[
        {"internal":"та же команда/организация ИТМО","itmo_other_team":"другая команда ИТМО","external":"внешний аккаунт","bot":"бот","unknown":"не определён"}.get(k,k),
        ind.get(k,0), pct(ind.get(k,0), len(ctx["forks"]))
    ] for k in ["internal","itmo_other_team","external","bot","unknown"]])
    L += ["", f"Итог: {changed_total} форков с собственной работой ({pct(changed_total,len(ctx['forks']))}) у {len(ctx['changed_repos'])} репозиториев. Среди них внешних владельцев {ctx['changed_ind'].get('external',0)}, неопределённых {ctx['changed_ind'].get('unknown',0)}, внутренних {ctx['changed_ind'].get('internal',0)}.", "",
          "![классификация форков](figures/forks.png)", ""]
    L += ["### 4.2 Научные следы", ""]
    L += T(["Сигнал", "Источник", "Репозиториев", "Пар репозиторий-публикация"], [
        ["IMPLEMENTS", "ребро графа публикация->репозиторий", per_way["implements"], pair_counts["implements"]],
        ["URL в тексте публикации", "извлечённый URL, помечен релевантным", per_way["mentions"], pair_counts["mentions"]],
        ["Цитирования работ проекта", "OpenAlex cited-by", per_way["cites"], pair_counts["cites"]],
    ])
    L += ["", f"IMPLEMENTS = основание выборки (100% тривиально). Цитирования: покрытие {n_oa_repos} из {len(sel_ids)} репозиториев; {len(sel_ids)-n_oa_repos} без найденных обратных цитирований в выгрузке.", ""]
    L += ["### 4.3 Импорты / декларации имени (code search)", ""]
    top_hits = sorted(ctx["name_hits"].items(), key=lambda kv: (-len(kv[1]), kv[0]))[:12]
    L += T(["Показатель", "Значение"], [
        ["Репозиториев проверено (Python)", len(ctx["ds"])],
        ["Запросов выполнено", 420],
        ["Репозиториев с >=1 сырым хитом", ctx["with_hit"]],
        ["Уникальных проектов с совпадением имени (сырое)", len(ctx["all_ext"])],
        ["Статус", "верхняя граница, не проверенное заимствование"],
    ])
    L += ["", "Топ по сырым совпадениям (ожидаемо шумные для общих имён):", ""]
    L += T(["Репозиторий", "Сырых совпадений"], [[name, len(repos)] for name, repos in top_hits if repos])
    L += ["", "Причина шума: строковый поиск; имена `S3M/GOLEM/TAGC/EMAC/REA` совпадают с чужими проектами. Нужна ручная проверка (README/pyproject/фактический импорт).", ""]
    L += ["### 4.4 Зависимости через пакетные реестры", "",
          "PyPI (`pypi_names.json`, 113 записей): 3 пакета связаны с репозиторием (`fedot`, `pararnn-torch`, `hamstest`), 16 имён найдено на PyPI, 97 без пакета. Надёжных данных по downstream-зависимым нет (endpoint dependents недоступен). Этот источник не оценён.", ""]
    L += ["## 5. Сводка и пересечения", ""]
    L += T(["Сигнал", "МАКС (потолок метода)", "Наблюдено", "Можно добавить", "% от макс"], [
        ["форки с правками", f"{n_fork_repos} (есть форк)", len(ctx["changed_repos"]), n_fork_repos - len(ctx["changed_repos"]), pct(len(ctx["changed_repos"]), n_fork_repos)],
        ["IMPLEMENTS (основание выборки)", len(sel_ids), per_way["implements"], 0, "100.0%"],
        ["URL в тексте публикации", f"{n_mention_repos} (есть ссылка)", per_way["mentions"], 0, "100.0%"],
        ["цитирования OpenAlex", f"{n_oa_repos} (есть в OpenAlex)", per_way["cites"], 0, "100.0%"],
        ["импорт/декларация имени (сырое)", f"{len(ctx['ds'])} (проверено)", f"{ctx['with_hit']} сырых", "ручная верификация", pct(ctx["with_hit"], len(ctx["ds"]))],
        ["зависимости PyPI", "3 пакета", "0 проверенных", "рабочий источник", "0.0%"],
    ])
    L += ["", "Пересечение сигналов (число репозиториев):", ""]
    labels = {"changed_forks":"форки с правками","implements":"IMPLEMENTS","mentions":"URL в тексте","cites":"цитирования","cites_in_graph":"цитирование в графе"}
    order = ["changed_forks","implements","mentions","cites","cites_in_graph"]
    rows = []
    for a in order:
        rows.append([labels[a]] + [res["overlap"][a][b] for b in order])
    L += T(["Сигнал"] + [labels[o] for o in order], rows)
    L += ["", f"Ключевое наблюдение: научный след без правок в форках у {res['science_only']} репозиториев; только форки без научного следа у {res['github_only']}. Для этой выборки GitHub-форки почти не ловят переиспользование.", "",
          "![пересечения сигналов](figures/overlap.png)", ""]
    L += ["## 6. Ограничения", "",
          "1. Code search по имени модуля: сырые числа завышены для общих имён; без ручной проверки это не заимствования.",
          "2. IMPLEMENTS = 100% по определению выборки.",
          "3. 42 репозитория без найденных обратных цитирований в выгрузке: причина не разложена (нет DOI/ID, нет цитирований, неполнота сопоставления).",
          "4. `unknown` в форках/владельцах не трактуется как внешнее или внутреннее.",
          "5. Зависимости через пакетные реестры не восстановлены.",
          "6. Социальная дистанция, центральности, прогнозы не считались.", ""]
    L += ["## 7. Следующие шаги (приоритет)", ""]
    L += T(["Приоритет", "Действие", "Результат"], [
        [1, "Ручная верификация code-search хитов (начать с общих имён)", "таблица verified/ambiguous/rejected"],
        [2, "Нормализовать пары источник-использование в одну таблицу", "reuse_pairs.csv без двойного счёта"],
        [3, "Посчитать социальную дистанцию для внешних форков и цитирующих", "ответ на RQ3/F"],
        [4, "Досчитать графовые метрики (центральности/компоненты)", "ответ на RQ1/RQ5 частично"],
        [5, "Сравнить strict vs broad выборку (login_or_profile)", "чувствительность выводов"],
    ])
    L += ["", "Источники: `data/01_descriptive_analytics/selection.json`, `data/03_reuse_methods/forks_classified.json`, `data/03_reuse_methods/code_downstream.jsonl`, `data/openalex_cited_by.jsonl`, `data/mentions.jsonl`, `data/01_descriptive_analytics/pipeline-audit.json`."]
    return "\n".join(L) + "\n"


def build_questions(ctx):
    sel_ids = ctx["sel_ids"]
    res = ctx["res"]
    per_way = {c: sum(1 for r in res["repos"].values() if r.get(c)) for c in res["ways"]}
    pair_counts = Counter()
    for flags in res["reuse_pairs"].values():
        for w, hit in flags.items():
            if hit:
                pair_counts[w] += 1
    stars_d, forks_d, pubs_d, auth_d = dist(ctx["stars"]), dist(ctx["forks_n"]), dist(ctx["pub_counts"]), dist(ctx["auth_counts"])
    cat = ctx["cat"]
    changed_total = cat["contribution"] + cat["modified"] + cat["derivative"]

    def row(no, question, status, have, missing, source):
        return [no, question, status, have, missing, source]

    L = ["# Отчёт по научным вопросам (PAUK-analytics)", "",
         "## 0. Как читать отчёт", "",
         f"- Дата среза графа: {ctx['audit'].get('snapshot_date', 'не указан')}. Сбор GitHub: 2026-12-15/16. Code search: 2026-12-16/17.",
         f"- Выборка анализа переиспользования: {len(sel_ids)} репозиториев (связь `IMPLEMENTS` + владелец связан с ИТМО + сам репозиторий не форк).",
         "- Статусы: `посчитано` (есть число/таблица), `частично` (есть proxy/часть данных), `не посчитано` (нужен новый расчёт или сбор).",
         "- Вопросы соответствуют номерам из `local-instructions/00_Порядок_работы.md`; формулировки сокращены.", ""]
    L += ["## A. Репозитории: масштаб и научный контекст", ""]
    rows = [
        row("1", "Сколько научных репозиториев в графе / доля ИТМО / владельцы", "частично",
            f"в графе репозиториев {len(ctx['repos'])}; в выборке ИТМО {len(sel_ids)}; уникальных владельцев {len(ctx['owners'])}",
            "доля ИТМО от полного графа всех научных репозиториев; владельцы по всему графу",
            "graph_repositories.jsonl, repo_ownership.json, selection.json"),
        row("2", "Связь репозиториев с публикациями (IMPLEMENTS/MENTIONS/обе/ни одной)", "частично",
            f"в выборке: IMPLEMENTS {len(sel_ids & set(r['repo_id'] for r in ctx['impl']))}, ссылка в тексте {len(sel_ids & ctx['ment_rel_repos'])}, обе {len(sel_ids & ctx['ment_rel_repos'])}, ни одной по ссылке в тексте {len(sel_ids - ctx['ment_rel_repos'])}",
            "полная матрица по всему графу; учёт нерелевантных mentions отдельно",
            "implements.jsonl, mentions.jsonl"),
        row("3", "Сколько публикаций на репозиторий (среднее/медиана/P90/P95/max)", "посчитано",
            f"mean {pubs_d['mean']}, median {pubs_d['median']:.0f}, p90 {pubs_d['p90']}, p95 {pubs_d['p95']}, max {pubs_d['max']}; группы 1/2/3+: {sum(v==1 for v in ctx['pub_counts'])}/{sum(v==2 for v in ctx['pub_counts'])}/{sum(v>=3 for v in ctx['pub_counts'])}",
            "распределение по всему графу, не только ИТМО",
            "implements.jsonl"),
        row("4", "Сколько исследователей связано с проектом (авторы/разработчики/общие)", "частично",
            f"авторы публикаций на репозиторий: mean {auth_d['mean']}, median {auth_d['median']:.0f}, p90 {auth_d['p90']}, max {auth_d['max']}",
            "разработчики (CONTRIBUTED_TO) и пересечение авторов/разработчиков не считались",
            "authored.jsonl, implements.jsonl"),
        row("5", "Проекты, объединяющие несколько подразделений", "не посчитано",
            "данных по подразделениям в локальных артефактах не использовали",
            "связь person->подразделение/организация и агрегация по репозиторию",
            "graph persons/org data"),
        row("6", "Корреляции GitHub-метрик с научным масштабом", "не посчитано",
            "есть распределения по отдельности (звёзды/форки/публикации/авторы)",
            "Spearman: звёзды/форки против публикаций, авторов, подразделений, упоминаний",
            "joined repo table"),
        row("7", "Неравномерность распределения", "посчитано",
            f"нули: звёзды {pct(stars_d['zero'],len(sel_ids))}, форки {pct(forks_d['zero'],len(sel_ids))}, публикации {pct(pubs_d['zero'],len(sel_ids))}, авторы {pct(auth_d['zero'],len(sel_ids))}; top-10%: звёзды {share_top(ctx['stars'],0.1):.1f}%, форки {share_top(ctx['forks_n'],0.1):.1f}%, публикации {share_top(ctx['pub_counts'],0.1):.1f}%, авторы {share_top(ctx['auth_counts'],0.1):.1f}%",
            "графики Лоренца/кумулятивная доля; расчёт по всему графу",
            "graph_repositories.jsonl"),
    ]
    L += T(["№", "Вопрос", "Статус", "Что уже есть", "Чего не хватает", "Источник/следующий шаг"], rows)
    L += ["", "## B. Структура графа: центральности, компоненты, сообщества", ""]
    rows = [
        row("8", "Наиболее центральные репозитории (degree/PageRank/betweenness)", "не посчитано", "проекция не строилась", "построить проекцию репозиторий-репозиторий, посчитать метрики", "Neo4j export + networkx/GDS"),
        row("9", "Проекты-мосты между научными коллективами", "не посчитано", "нет сообществ/centrality", "межсообщественные рёбра + betweenness", "graph projection"),
        row("10", "Фрагментированность сети", "не посчитано", "нет компонент", "компоненты связности, крупнейшая, изоляты", "graph projection"),
        row("11", "Сообщества репозиториев", "не посчитано", "был KMeans по агрегатам (не сообщества графа)", "Louvain/Leiden на рёбрах, модулярность", "graph projection"),
        row("12", "Связность соавторства внутри команды проекта", "не посчитано", "есть списки авторов по проекту", "плотность/компоненты в подграфе команды", "authored+implements"),
        row("13", "Проекты, связывающие удалённые группы", "не посчитано", "нет расстояний", "кратчайшие пути/мосты между группами", "coauthor network"),
        row("14", "Зависимость сети от отдельных участников", "не посчитано", "нет centrality людей", "доля проектов/рёбер у центральных людей, удар по связности", "people network"),
    ]
    L += T(["№", "Вопрос", "Статус", "Что уже есть", "Чего не хватает", "Источник/следующий шаг"], rows)
    L += ["", "Комментарий: раздел B целиком не начат (нужен расчёт по рёбрам).", ""]
    L += ["## C. Люди: авторы, разработчики, команды", ""]
    rows = [
        row("15", "Пересечение авторов статей и разработчиков кода (Жаккар)", "частично", f"известно {len(ctx['devs_known'])} GitHub-аккаунтов из графа людей; авторы публикаций посчитаны", "CONTRIBUTED_TO/фактические разработчики по репо; Jaccard по каждому репозиторию", "graph_persons_github + contributors"),
        row("16", "Люди, связывающие несколько проектов", "не посчитано", "есть authored/implements связи", "репозиториев на человека, betweenness в сети людей", "authored+implements+contributors"),
        row("17", "Связь научной активности с разработкой", "не посчитано", "нет метрики разработки на человека", "публикации/соавторы/репозитории на человека + корреляции", "authored+contributed"),
        row("18", "Совместное соавторство и совместная разработка", "не посчитано", "нет сети разработки", "пересечение пар в двух сетях", "две проекции"),
        row("19", "Структура команд репозиториев", "частично", f"размер команды по авторам: median {auth_d['median']:.0f}, max {auth_d['max']}", "подразделения, плотность соавторства, число сообществ", "authored + org links"),
        row("20", "Люди-мосты между научными направлениями", "не посчитано", "нет тематик/сообществ", "тематики/сообщества на человека, межсообщественные связи", "topic/community model"),
    ]
    L += T(["№", "Вопрос", "Статус", "Что уже есть", "Чего не хватает", "Источник/следующий шаг"], rows)
    L += ["", "## D. Научное распространение и обратные цитирования", ""]
    rows = [
        row("21", "Публикации, описывающие ПО, и публикации, ссылающиеся на него", "частично",
            f"IMPLEMENTS: {per_way['implements']} репозиториев / {pair_counts['implements']} пар; URL в тексте: {per_way['mentions']} репозиториев / {pair_counts['mentions']} пар (релевантные)",
            "разделить строго 'описывает' vs 'ссылается'; полный охват текстов", "implements.jsonl, mentions.jsonl"),
        row("22", "Сколько публикаций цитирует статьи об исходном ПО", "посчитано",
            f"цитирующих работ (уникальные OpenAlex ID): {len(ctx['citing_works'])}; репозиториев с цитированием: {len(set(ctx['citing_by_repo']))} из {len(sel_ids)}",
            "уникальные авторы/подразделения/организации цитирующих работ; причины отсутствия у 42 репозиториев", "openalex_cited_by.jsonl"),
        row("23", "Какая часть цитат означает реальное применение ПО", "не посчитано", "есть только факт цитирования", "ручная/модельная разметка контекста цитирования", "full texts + annotation schema"),
        row("24", "Как далеко ПО выходит за пределы авторской команды", "частично",
            "для форков есть proxy по владельцу (internal/external/unknown); для цитирований пока нет",
            "сопоставить авторов цитирующих работ с командой исходного проекта; доли team/org/external", "citing works + authorship"),
        row("25", "Как быстро возникает первое научное применение", "не посчитано", "даты есть не во всех цепочках", "дата исходной статьи и первого внешнего использования; медиана/P90/диапазон", "publication dates + citation/use events"),
        row("26", "Связь научного распространения с GitHub-метриками", "не посчитано", "распределения есть по отдельности", "корреляции цитирований/упоминаний со звёздами, форками, числом разработчиков", "joined table"),
    ]
    L += T(["№", "Вопрос", "Статус", "Что уже есть", "Чего не хватает", "Источник/следующий шаг"], rows)
    L += ["", "## E. Способы переиспользования (4 способа)", ""]
    rows = [
        row("27", "Сколько форков получили собственные изменения", "посчитано",
            f"всего форков {len(ctx['forks'])}; с правками {changed_total} ({pct(changed_total,len(ctx['forks']))}); inactive {cat['inactive']}, contribution {cat['contribution']}, modified {cat['modified']}, derivative {cat['derivative']}, unknown {cat['unknown']}",
            "доля активных по времени; ручная проверка unknown",
            "forks_classified.json"),
        row("28", "Сколько проектов импортирует научный код", "частично",
            f"code search: проверено {len(ctx['ds'])} репозиториев, с сырым хитом {ctx['with_hit']}, уникальных проектов-кандидатов {len(ctx['all_ext'])}; верхняя граница",
            "ручная верификация (verified/ambiguous/rejected), дедуп, только реальные импорты",
            "code_downstream.jsonl + manual review"),
        row("29", "Сколько проектов объявляет ПО зависимостью", "частично",
            "PyPI: имён найдено 16, связано с репозиторием 3 (fedot, pararnn-torch, hamstest), проверенных downstream 0",
            "рабочий источник зависимых и проверка реальных зависимых",
            "pypi_names.json + deps source"),
        row("30", "Сколько публикаций описывает научное применение ПО", "частично",
            f"proxy: цитирующие работы {len(ctx['citing_works'])} для {len(set(ctx['citing_by_repo']))} репозиториев; mentions {pair_counts['mentions']} пар",
            "классификация применения vs упоминания; авторы/организации цитирующих работ",
            "openalex_cited_by + mentions"),
        row("31", "Как пересекаются четыре способа", "частично",
            f"пересечения посчитаны для форков/IMPLEMENTS/mentions/citations; science_only={res['science_only']}, github_only={res['github_only']}",
            "добавить проверенные импорты/зависимости; считать уникальные пары источник-заимствующий проект",
            "reuse_matrix + verified imports/deps"),
        row("32", "Какие способы чаще выходят за пределы исходного коллектива", "частично",
            f"форки с правками по владельцу: internal {ctx['changed_ind'].get('internal',0)}, itmo_other_team {ctx['changed_ind'].get('itmo_other_team',0)}, external {ctx['changed_ind'].get('external',0)}, unknown {ctx['changed_ind'].get('unknown',0)}, bot {ctx['changed_ind'].get('bot',0)}",
            "то же для цитирований/импортов/зависимостей после сопоставления людей/организаций",
            "forks_classified + identity matching"),
    ]
    L += T(["№", "Вопрос", "Статус", "Что уже есть", "Чего не хватает", "Источник/следующий шаг"], rows)
    L += ["", "## F. Социальное распространение", ""]
    rows = [
        row("33", "Используют ли ПО знакомые по научной сети", "не посчитано", "есть граф соавторства потенциально в данных", "расстояние соавторства до заимствующего актора (1/2/3+/unknown)", "coauthorship graph + actor matching"),
        row("34", "Переход кода между сообществами", "не посчитано", "нет сообществ", "сообщества + межсообщественные события", "community + reuse events"),
        row("35", "Какие коллективы чаще используют чужое ПО", "не посчитано", "нет таблицы заимствующих коллективов", "агрегация по коллективу/организации заимствующего", "actor/org mapping"),
        row("36", "Связана ли центральность команды с распространением ПО", "не посчитано", "нет centrality команды", "центральности команды + внешние заимствования + корреляции/тесты", "graph metrics + reuse"),
        row("37", "Отличаются ли социальные пути четырёх способов", "не посчитано", "нет сопоставления акторов по способам", "сравнение расстояний/внутри-вне организации по способам", "normalized reuse pairs"),
    ]
    L += T(["№", "Вопрос", "Статус", "Что уже есть", "Чего не хватает", "Источник/следующий шаг"], rows)
    L += ["", "## 4. Статус семи итоговых таблиц", ""]
    L += T(["Таблица", "Статус", "Что есть сейчас", "Что нужно доделать"], [
        ["Состав графа", "частично", "счётчики по выборке и базовые выгрузки", "полная таблица по типам сущностей/связей, пропуски"],
        ["Научный профиль репозиториев", "частично", "публикации/авторы/звёзды/форки/упоминания для выборки", "собрать в одну repo-level таблицу с пропусками"],
        ["Структурные метрики", "не посчитано", "нет", "degree/PageRank/betweenness/component/community по проекциям"],
        ["Связи научных коллективов", "не посчитано", "только размер команды по авторам", "подразделения, плотность, пересечение автор/разработчик"],
        ["Научное распространение", "частично", "цитирования и mentions по репозиторию", "нормализовать события, внешние организации, задержка"],
        ["Способы переиспользования", "частично", "forks_classified + code_downstream + openalex_cited_by + mentions", "единая таблица пар источник-заимствующий с проверкой"],
        ["Социальные расстояния", "не посчитано", "нет", "сопоставление акторов, дистанция, принадлежность, достоверность"],
    ])
    L += ["", "## 5. Проверки качества данных", ""]
    L += T(["Проверка", "Статус", "Комментарий"], [
        ["Смешение IMPLEMENTS и MENTIONS", "учтено", "считаются раздельно"],
        ["Не подменять неизвестные даты нулями", "не проверялось в этом проходе", "проверить в 09_dataset.py/витринах"],
        ["`unknown` не считать external/internal", "учтено", "unknown показан отдельной категорией"],
        ["Разные даты fork/commit/PR", "частично", "в классификаторе есть поля, в отчёте не анализировались"],
        ["Исторические фичи не должны знать будущее", "не проверялось", "проверить перед моделированием"],
        ["KMeans по агрегатам не называть сообществами", "учтено", "графовые сообщества не заявляются"],
        ["Полнота `a.degree`/источник метрики", "не применялось", "в отчёте не используется"],
    ])
    L += ["", "## 6. Короткий итог", ""]
    basis = Counter((ctx["sel"].get("owner_basis") or {}).values())
    L += T(["Блок", "Главный факт"], [
        ["Выборка", f"{len(sel_ids)} репозиториев ИТМО с IMPLEMENTS; владельцы: org_catalog {basis.get('org_catalog',0)}, paper_author {basis.get('paper_author',0)}, login_or_profile {basis.get('login_or_profile',0)}"],
        ["GitHub-видимость", f"медиана звёзд {stars_d['median']:.0f}, медиана форков {forks_d['median']:.0f}, нулевые звёзды у {pct(stars_d['zero'],len(sel_ids))}"],
        ["Форки", f"{len(ctx['forks'])} форков, с правками {changed_total} ({pct(changed_total,len(ctx['forks']))}), внешних среди них {ctx['changed_ind'].get('external',0)}"],
        ["Научные следы", f"URL в тексте у {per_way['mentions']} репозиториев; цитирования у {len(set(ctx['citing_by_repo']))} репозиториев / {len(ctx['citing_works'])} работ"],
        ["Импорты (сырое)", f"{ctx['with_hit']} из {len(ctx['ds'])} репозиториев имеют хиты; {len(ctx['all_ext'])} уникальных проектов-кандидатов (шумно)"],
        ["Главный разрыв", f"научный след без правок в форках: {res['science_only']} репозиториев; только форки без науки: {res['github_only']}"],
    ])
    L += ["", "## 7. Приоритет работ", ""]
    L += T(["Приоритет", "Шаг", "Закрывает вопросы"], [
        [1, "Ручная верификация code-search (импорты/декларации)", "28, 31, 32"],
        [2, "Нормализованная таблица пар источник-заимствующий проект", "27-32"],
        [3, "Сопоставление акторов цитирующих/форков с людьми и орг.", "24, 32-35, 37"],
        [4, "Графовые метрики (проекции, centrality, components, communities)", "8-14, 16, 18, 20, 34, 36"],
        [5, "Корреляции и чувствительность выборки", "6, 26, 36, проверка strict/broad"],
    ])
    L += ["", "Источники: локальные выгрузки `data/` и артефакты `data/<stage>/`; живой сервер не использовался."]
    return "\n".join(L) + "\n"


def main():
    ctx = gather()
    interim = build_interim(ctx)
    questions = build_questions(ctx)
    ((stage_data("08_research_paper") / "report_interim.md")).write_text(interim, encoding="utf-8")
    ((stage_data("08_research_paper") / "report_questions.md")).write_text(questions, encoding="utf-8")
    print("written:", (stage_data("08_research_paper") / "report_interim.md"))
    print("written:", (stage_data("08_research_paper") / "report_questions.md"))


if __name__ == "__main__":
    main()
