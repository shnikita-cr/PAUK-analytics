"""Build and run the notebooks of the descriptive analytics stage.

Each notebook covers one part of the stage assignment and is executed here, so
the committed file carries its tables and figures as they came out. The numbers
themselves live in `stage.py`; a cell only displays and saves them.

Figures use linear axes only. A heavy tail is clipped at a stated percentile
inside the same chart, next to the unclipped version, so a reader cannot mistake
a scale change for a data change. Value labels and headroom keep the numbers
inside the canvas.

Run: uv run python analysis/01_descriptive_analytics/build_notebooks.py
"""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import nbformat
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent

PRELUDE = r"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import Image, display
from matplotlib.patches import Patch

import stage

stage.style()

BAR_COLOR = stage.MONO(0.6)
OPTIONAL_ALPHA = 0.35


def show(name, folder="graph"):
    "Display a figure saved under the stage's data folder."
    display(Image(filename=str(stage.OUT / folder / f"{name}.png"), width=1100))


def value_labels(ax, fmt="%d", fontsize=9, headroom=0.2):
    "Number on every bar plus headroom, so the text stays inside the axes."
    for container in ax.containers:
        ax.bar_label(container, fmt=fmt, padding=3, fontsize=fontsize)
    ax.margins(x=headroom)


def capped(values, quantile=0.99):
    "Values, an axis cap at a percentile, and the share of values above the cap."
    clean = pd.to_numeric(values, errors="coerce").dropna()
    cap = max(float(clean.quantile(quantile)) if clean.size else 1.0, 1.0)
    over = float((clean > cap).mean()) if clean.size else 0.0
    return clean, cap, over


def coverage_plot(ax, frame, title):
    "Filled share per field, percent on the axis and the bar; optional fields faded."
    order = frame.sort_values("share").reset_index(drop=True)
    ax.barh(order["field"], order["share"] * 100, color=BAR_COLOR)
    if "required" in order.columns:
        for patch, flag in zip(ax.patches, order["required"]):
            patch.set_alpha(1.0 if flag else OPTIONAL_ALPHA)
    for patch, row in zip(ax.patches, order.itertuples()):
        ax.text(patch.get_width() + 2, patch.get_y() + patch.get_height() / 2,
                f"{row.share:.0%} {row.filled}/{row.total}", va="center", fontsize=8)
    ax.set_xlim(0, 135)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel("доля заполненных, %")
    ax.set_title(title)
    handles = [Patch(facecolor=BAR_COLOR, label="обязательное"),
               Patch(facecolor=BAR_COLOR, alpha=OPTIONAL_ALPHA, label="необязательное")]
    ax.legend(handles=handles, loc="lower right", fontsize=8)


def hist_full_and_clipped(values, unit, title, selection_name, color=BAR_COLOR):
    "Two linear histograms: full range and axis clipped at the 99th percentile."
    clean, cap, over = capped(values)
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    ranges = ((np.linspace(0, max(float(clean.max()), 1.0), 30), "весь диапазон"),
              (np.linspace(0, cap, 30), "обрезка оси по 99-му процентилю"))
    for ax, (bins, note) in zip(axes, ranges, strict=True):
        ax.hist(clean, bins=bins, color=color)
        zeros = 100 * float((clean == 0).mean()) if clean.size else 0.0
        over_note = f", точек выше обрезки {100 * over:.1f}%" if note.startswith("обрезка") else ""
        ax.set_title(f"{selection_name}, {note}: нулей {zeros:.0f}%{over_note}", fontsize=10)
        ax.set_xlabel(unit)
        ax.set_ylabel("объектов, штук")
    fig.suptitle(title, fontsize=13)
    fig.tight_layout()
    return fig
"""

BUILDERS: dict[str, object] = {}


def md(text: str) -> nbformat.NotebookNode:
    return nbformat.v4.new_markdown_cell(dedent(text).strip("\n") + "\n")


def code(text: str) -> nbformat.NotebookNode:
    return nbformat.v4.new_code_cell(dedent(text).strip("\n") + "\n")


def notebook(name):
    def register(builder):
        BUILDERS[name] = builder
        return builder
    return register

@notebook("00_scope.ipynb")
def cells_scope():
    return [md("""
# 00. Область, даты и знаменатели

Задача 1. Фиксируем дату среза, область охвата и единицы счёта. Два знаменателя считаются
раздельно и не смешиваются: **весь граф** и **отбор ИТМО**. Отбор берётся из самого графа,
поле `Person.is_itmo`: репозиторий относится к отбору ИТМО, если с ним связан разработчик
ИТМО (`CONTRIBUTED_TO`) или работа, у которой есть автор ИТМО (`IMPLEMENTS`/`MENTIONS_LINK`).
"""), code(PRELUDE), md("## Даты и источник"), code(r"""
import json
manifest = json.loads((stage.ROOT / "data/graph-queries/pauk/manifest.json").read_text(encoding="utf-8"))
dumps = sorted((stage.ROOT / "tmp/dumps").glob("*/manifest.json"))
archive = json.loads(dumps[-1].read_text(encoding="utf-8")) if dumps else {}
print("набор запросов снят:", manifest["captured_at"])
print("архив дампа:", archive.get("created"), "| файлы:", ", ".join(archive.get("files", [])))
print("даты в графе: последний сдвиг репозитория", stage.matrix()["last_updated"].max())
"""), md("## Размеры знаменателей"), code(r"""
sizes = stage.selection_sizes()
stage.write(sizes, "selection_sizes", "graph")
display(sizes)

plot = sizes.dropna(subset=["publications"]).set_index("selection")[["repositories", "publications", "persons"]]
fig, ax = plt.subplots(figsize=(12, 5.5))
plot.plot.barh(ax=ax, color=[stage.MONO(0.8), stage.MONO(0.5), stage.MONO(0.25)])
value_labels(ax, fontsize=9)
ax.set_xlabel("объектов, штук")
ax.set_title("Знаменатели: весь граф и отбор ИТМО")
ax.legend(["репозитории", "работы", "люди"])
fig.tight_layout()
stage.save(fig, "selection_sizes", "graph")
show("selection_sizes", "graph")
"""), md("""
`itmo, developers only` это репозитории, где есть разработчик из ИТМО, без учёта авторов работ.
Разница между этой строкой и строкой `itmo` показывает, насколько отбор ИТМО держится на авторах
работ, а не только на разработчиках.
""")]


@notebook("01_graph_composition.ipynb")
def cells_graph():
    return [md("""
# 01. Состав графа: узлы, рёбра, переходы

Задача 2. Число уникальных узлов каждого типа и для каждого типа ребра: число связей, число
уникальных начальных узлов и число уникальных конечных узлов.
"""), code(PRELUDE), code(r"""
nodes = stage.node_table(); edges = stage.edge_table(); endpoints = stage.endpoint_table()
for frame, name in ((nodes, "nodes"), (edges, "edges"), (endpoints, "endpoints")):
    stage.write(frame, name, "graph")
    display(frame)
"""), code(r"""
fig, axes = plt.subplots(1, 2, figsize=(16, 6.5))
node_plot = nodes.sort_values("count")
axes[0].barh(node_plot["label"], node_plot["count"], color=stage.MONO(0.7))
value_labels(axes[0])
axes[0].set_xlabel("узлов, штук"); axes[0].set_title("Узлы по меткам")
edge_plot = edges.sort_values("links")
axes[1].barh(edge_plot["edge"], edge_plot["links"], color=stage.MONO(0.5))
value_labels(axes[1])
axes[1].set_xlabel("связей, штук"); axes[1].set_title("Связи по типам рёбер")
fig.tight_layout(); stage.save(fig, "composition", "graph"); show("composition", "graph")
"""), md("""
## Рёбра: связи и уникальные концы

Разница между числом связей и числом узлов показывает повторяемость: один человек с сотней работ
даёт сотню рёбер `AUTHORED`, но один начальный узел. Для `OWNED_BY`, `IMPLEMENTS` и
`CONTRIBUTED_TO` сторона типа `Repository` считается по таблицам соединений: готовые запросы
рёбер в этом месте берут `id` самого ребра, а не узла, и сторона приходит пустой.
"""), code(r"""
plot = edges.sort_values("links").iloc[::-1]
series = (("links", "связей", 0.5), ("start_nodes", "уникальных начальных узлов", 0.7),
          ("end_nodes", "уникальных конечных узлов", 0.3))
fig, axes = plt.subplots(1, 3, figsize=(17, 7), sharey=True)
for ax, (column, name, shade) in zip(axes, series, strict=True):
    ax.barh(plot["edge"], plot[column], color=stage.MONO(shade))
    value_labels(ax, fontsize=9)
    ax.set_xlabel(f"{name}, штук"); ax.set_title(name)
fig.suptitle("Связи и уникальные узлы по типам рёбер")
fig.tight_layout(); stage.save(fig, "edge_nodes", "graph"); show("edge_nodes", "graph")
"""), md("""
## Переходы между метками

Один тип ребра может связывать разные пары меток. Таблица показывает каждую тройку
начало, ребро, конец отдельно.
"""), code(r"""
labels = endpoints["relationship"] + ": " + endpoints["from_type"] + " -> " + endpoints["to_type"]
order = endpoints.assign(label=labels).sort_values("count")
fig, ax = plt.subplots(figsize=(13, 6))
ax.barh(order["label"], order["count"], color=stage.MONO(0.55))
value_labels(ax)
ax.set_xlabel("связей, штук"); ax.set_title("Переходы между метками")
fig.tight_layout(); stage.save(fig, "endpoint_triples", "graph"); show("endpoint_triples", "graph")
""")]


def main() -> None:
    for name, builder in BUILDERS.items():
        notebook_file = HERE / name
        notebook_node = nbformat.v4.new_notebook(cells=builder())
        notebook_node.metadata = {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        }
        client = NotebookClient(notebook_node, timeout=1800, kernel_name="python3",
                               resources={"metadata": {"path": str(HERE)}})
        client.execute()
        notebook_file.write_text(nbformat.writes(notebook_node), encoding="utf-8")
        print("written:", name)


if __name__ == "__main__":
    main()


@notebook("02_repository_profile.ipynb")
def cells_repo_profile():
    return [md('''
# 02. Репозитории: профиль и полнота полей

Задачи 3 и 8 (часть про поля). Репозиторий это один узел `Repository`. Здесь описан состав
репозиториев по языку, лицензии, владельцу и состоянию, а также полнота полей узла.
'''), code(PRELUDE), md("## Полнота полей репозитория"), code(r'''
coverage = stage.field_coverage("Repository")
stage.write(coverage, "coverage_repository", "graph")
display(coverage)
fig, ax = plt.subplots(figsize=(12, max(4.5, 0.34 * len(coverage))))
coverage_plot(ax, coverage, "Repository: заполненность полей")
fig.tight_layout(); stage.save(fig, "coverage_repository", "graph"); show("coverage_repository", "graph")
'''), md("## Язык, лицензия, тип владельца, архивирование"), code(r'''
profiles = stage.repository_profile_counts("all")
for name, frame in profiles.items():
    stage.write(frame, f"repository_{name}", "graph")
    display(frame.head(15))
'''), code(r'''
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
items = [("language", "Языки, 12 крупнейших", "language", 12),
         ("license", "Лицензии, 12 крупнейших", "license", 12),
         ("owner_type", "Тип владельца", "owner_type", 12),
         ("archived", "Архивирован ли репозиторий", "archived", 4)]
for ax, (name, title, column, n) in zip(axes.flat, items, strict=True):
    frame = profiles[name].head(n).iloc[::-1]
    labels = frame.iloc[:, 0].astype(str)
    ax.barh(labels, frame["count"], color=stage.MONO(0.6))
    for label, (_, row) in zip(labels, frame.iterrows()):
        ax.text(row["count"] + 1, label, f"{int(row['count'])} ({row['share']:.0%})", va="center", fontsize=8)
    ax.margins(x=0.35)
    ax.set_xlabel("репозиториев, штук"); ax.set_title(title)
fig.suptitle("Профиль репозиториев, весь граф", fontsize=14)
fig.tight_layout(); stage.save(fig, "repository_profile", "graph"); show("repository_profile", "graph")
'''), md("## Крупнейшие репозитории"), code(r'''
for metric, name in (("stars_num", "top_by_stars"), ("papers", "top_by_papers"), ("authors", "top_by_authors")):
    top = stage.top_repositories(metric)
    stage.write(top, name, "graph")
    print(name); display(top.head(10))
''')]


@notebook("03_repository_metrics.ipynb")
def cells_repo_metrics():
    return [md('''
# 03. Репозитории: метрики, выбросы и неравномерность

Задачи 3 и 5. Для каждого репозитория считаются: работы по `IMPLEMENTS`, работы по
`MENTIONS_LINK`, работы по любой из этих связей, авторы исходных работ, разработчики
(`CONTRIBUTED_TO`), подразделения, звёзды, форки, темы. Разработчики и авторы работ считаются
раздельно.

Чистка не трогает нули: она убирает редкие значения из разреженного хвоста и оставляет точки,
плотность распределения вокруг которых не ниже 5% от пика. Боксилотное правило (границы
квартилей) здесь не годится: у большинства репозиториев метрика равна нулю.
'''), code(PRELUDE), code(r'''
metrics = {k: stage.METRIC_UNITS[k] for k in ["stars_num","forks_num","implements","mentions","papers","authors","contributors","departments","topics_count"]}
repos = stage.repository_flags()
for selection in stage.SELECTIONS:
    part = stage.describe_metrics(repos, metrics, stage.mask_for(repos, selection))
    stage.write(part, "metrics", selection)
    shown = part.copy()
    shown["metric"] = shown["metric"].map(stage.METRIC_NAMES).fillna(shown["metric"])
    print(f"{selection}: репозиториев {int(stage.mask_for(repos, selection).sum())}")
    display(shown)
'''), md('''
`available` это строки с числом, `missing_share` доля пропусков, `zero_share` доля нулей среди
доступных значений. Пропуск и ноль это разные состояния.
'''), md("## Неравномерность: сколько берут верхние 5% и 10%"), code(r'''
for selection in stage.SELECTIONS:
    part = stage.concentration(repos, metrics, stage.mask_for(repos, selection))
    stage.write(part, "concentration", selection)
    shown = part.copy(); shown["metric"] = shown["metric"].map(stage.METRIC_NAMES).fillna(shown["metric"])
    display(shown)

fig, axes = plt.subplots(1, 2, figsize=(16, 6.5), sharey=True)
for ax, metric in zip(axes, ["stars_num", "papers"], strict=True):
    for selection, shade in zip(stage.SELECTIONS, (0.8, 0.4), strict=True):
        part = repos.loc[stage.mask_for(repos, selection)]
        values = pd.to_numeric(part[metric], errors="coerce").dropna().sort_values(ascending=False)
        if not len(values) or values.sum() == 0:
            continue
        share = values.cumsum() / values.sum() * 100
        ax.plot(np.arange(1, len(share) + 1), share, color=stage.MONO(shade), label=selection)
    ax.set_xlabel("репозиториев от наибольшего значения, по порядку")
    ax.set_ylabel("накопленная доля показателя, %")
    ax.set_title(stage.METRIC_NAMES[metric]); ax.legend()
fig.suptitle("Концентрация показателя по репозиториям")
fig.tight_layout(); stage.save(fig, "concentration_curves", "graph"); show("concentration_curves", "graph")
'''), md('''
## До и после чистки выбросов

Две картинки на метрику: весь диапазон и обрезка только оси по 99-му процентилю. Обе шкалы
линейные. Точка за границей кадра не удалена из данных, только не помещается в правый кадр;
доля таких точек подписана. Серые столбцы это до чистки, контур это после чистки по плотности.
'''), code(r'''
for selection in stage.SELECTIONS:
    stage.write(stage.clean_table(repos, metrics, stage.mask_for(repos, selection)), "cleaned", selection)

def cleaning_panel(metric):
    unit = metrics[metric]; title = stage.METRIC_NAMES[metric]
    fig, axes = plt.subplots(2, 2, figsize=(16, 9.5))
    for row, selection in enumerate(stage.SELECTIONS):
        before, after = stage.clean_pair(repos, metric, stage.mask_for(repos, selection))
        cap = max(float(np.percentile(before, 99)) if before.size else 1.0, 1.0)
        ranges = ((np.linspace(0, max(float(before.max()), 1.0), 26), "весь диапазон"),
                  (np.linspace(0, cap, 26), "обрезка оси по 99-му процентилю"))
        for col, (bins, note) in enumerate(ranges):
            ax = axes[row, col]
            inside = int((before <= bins.max()).sum())
            ax.hist(before, bins=bins, color=stage.MONO(0.4), alpha=0.65, label=f"до чистки, в кадре {inside}")
            ax.hist(after, bins=bins, histtype="step", color=stage.MONO(0.85), linewidth=2, label=f"после чистки, {after.size}")
            zeros = 100 * float((before == 0).mean()) if before.size else 0.0
            above = 100 * float((before > cap).mean()) if before.size else 0.0
            note_text = f"нулей {zeros:.0f}%" + (f", точек за границей кадра {above:.1f}%" if col == 1 else "")
            ax.set_title(f"{selection}: {note}\n{note_text}", fontsize=10)
            ax.set_xlabel(f"{title}, {unit}"); ax.set_ylabel("репозиториев, штук")
            ax.legend(fontsize=8, loc="upper right")
    fig.suptitle(title, fontsize=13); fig.tight_layout(); return fig

for metric in ["stars_num", "forks_num", "papers", "authors", "contributors"]:
    fig = cleaning_panel(metric)
    stage.save(fig, f"cleaning_{metric}", "graph"); show(f"cleaning_{metric}", "graph")
''')]


@notebook("04_repository_intersections.ipynb")
def cells_repo_intersections():
    return [md('''
# 04. Репозитории: пересечения признаков

Задача 4. Для репозиториев считаются признаки: есть научная работа по `IMPLEMENTS`,
есть упоминание по `MENTIONS_LINK`, есть разработчик по `CONTRIBUTED_TO`, есть владелец по
`OWNED_BY`. Таблица сочетаний показывает каждую комбинацию.
'''), code(PRELUDE), code(r'''
intersections = stage.intersection_table()
stage.write(intersections, "intersections", "graph")
display(intersections)

owners = stage.repository_owners()["repo_id"].nunique()
total = int(stage.repository_flags().shape[0])
summary = pd.DataFrame([
    {"признак": "есть научная работа (IMPLEMENTS)", "репозиториев": int(intersections.loc[intersections["implemented"], "repositories"].sum())},
    {"признак": "есть упоминание (MENTIONS_LINK)", "репозиториев": int(intersections.loc[intersections["mentioned"], "repositories"].sum())},
    {"признак": "есть разработчик (CONTRIBUTED_TO)", "репозиториев": int(intersections.loc[intersections["contributed"], "repositories"].sum())},
    {"признак": "есть владелец (OWNED_BY)", "репозиториев": int(owners)},
    {"признак": "нет IMPLEMENTS", "репозиториев": int(intersections.loc[~intersections["implemented"], "repositories"].sum())},
    {"признак": "нет MENTIONS_LINK", "репозиториев": int(intersections.loc[~intersections["mentioned"], "repositories"].sum())},
    {"признак": "нет CONTRIBUTED_TO", "репозиториев": int(intersections.loc[~intersections["contributed"], "repositories"].sum())},
    {"признак": "нет OWNED_BY", "репозиториев": total - int(owners)},
])
summary["доля от всех репозиториев"] = (summary["репозиториев"] / total).round(4)
stage.write(summary, "repository_signals", "graph")
display(summary)
'''), code(r'''
fig, ax = plt.subplots(figsize=(13, 6.5))
labels = intersections.apply(lambda row: f"научная работа: {'да' if row.implemented else 'нет'}, "
    f"упоминание: {'да' if row.mentioned else 'нет'}, разработчики: {'да' if row.contributed else 'нет'}", axis=1)
order = intersections.assign(label=labels).sort_values("repositories")
ax.barh(order["label"], order["repositories"], color=stage.MONO(0.55))
value_labels(ax)
ax.set_xlabel("репозиториев, штук"); ax.set_title("Сочетания признаков репозитория")
fig.tight_layout(); stage.save(fig, "intersections", "graph"); show("intersections", "graph")
'''), md('''
Сочетание «научная работа есть, упоминания нет, разработчики есть» в этой выборке не встречается
(нулевая строка в таблице). Одновременно это значит, что такие репозитории не теряются: они
учтены в других строках.
''')]


@notebook("05_people.ipynb")
def cells_people():
    return [md('''
# 05. Люди: роли, активность и идентификаторы

Задача 6. Единица счёта: человек (`Person`). Считаются число работ на человека (`AUTHORED`),
число научных репозиториев на человека как автора работ и как разработчика, пересечение ролей,
доля людей с идентификаторами и покрытие наукометрией.
'''), code(PRELUDE), md("## Роли: автор, разработчик, пересечение"), code(r'''
roles = stage.role_overlap()
stage.write(roles, "role_overlap", "graph")
display(roles)

plot = roles.assign(
    authors_only=roles["authors"] - roles["both"],
    developers_only=roles["developers"] - roles["both"],
).set_index("selection")[["authors_only", "developers_only", "both", "neither"]]
plot.columns = ["только автор работ", "только разработчик", "и автор, и разработчик", "ни то, ни другое"]
fig, ax = plt.subplots(figsize=(12, 5.8))
plot.plot.barh(stacked=True, ax=ax, color=[stage.MONO(0.85), stage.MONO(0.6), stage.MONO(0.4), stage.MONO(0.15)])
value_labels(ax, fontsize=9)
ax.set_xlabel("человек, штук"); ax.set_title("Роли людей в графе"); ax.set_ylabel("")
ax.legend(fontsize=9)
fig.tight_layout(); stage.save(fig, "role_overlap", "graph"); show("role_overlap", "graph")
'''), md("## Метрики на человека"), code(r'''
person_units = {k: "штук" for k in stage.PERSON_METRIC_NAMES}
people = stage.person_metrics()
for selection in stage.SELECTIONS:
    part = stage.describe_metrics(people, person_units, stage.mask_for(people, selection))
    stage.write(part, "person_metrics", selection)
    shown = part.copy(); shown["metric"] = shown["metric"].map(stage.PERSON_METRIC_NAMES).fillna(shown["metric"])
    print(selection); display(shown)
'''), md("## Крупнейшие авторы и разработчики"), code(r'''
for metric, name in (("papers", "top_authors_by_papers"), ("repos_by_developer", "top_developers")):
    top = stage.top_people(metric)
    stage.write(top, name, "graph")
    print(name); display(top.head(10))
'''), md("## Идентификаторы и наукометрия"), code(r'''
coverage = stage.identifier_coverage()
stage.write(coverage, "identifier_coverage", "graph")
display(coverage)
fig, ax = plt.subplots(figsize=(12, 6.5))
plot = coverage.set_index("field")[list(stage.SELECTIONS)].mul(100)
plot.plot.barh(ax=ax, color=[stage.MONO(0.8), stage.MONO(0.45)])
value_labels(ax, fmt="%.1f", fontsize=8)
ax.set_xlabel("доля людей с заполненным полем, %"); ax.set_title("Идентификаторы людей в графе")
fig.tight_layout(); stage.save(fig, "identifier_coverage", "graph"); show("identifier_coverage", "graph")
'''), code(r'''
research = stage.research_metrics_coverage()
stage.write(research, "research_metrics_coverage", "graph")
display(research)

h_all = pd.to_numeric(stage.openalex_metrics()["h_index"], errors="coerce").dropna()
fig = hist_full_and_clipped(h_all, "h_index (индекс Хирша)", "Наукометрия OpenAlex: h_index", f"людей {h_all.size}")
stage.save(fig, "h_index", "graph"); show("h_index", "graph")
'''), md('''
Наукометрия берётся из `data/openalex_people.jsonl` (OpenAlex, один идентификатор автора на
строку), потому что в графе поля `h_index`, `works_count`, `cited_by_count` у `Person` пусты.
Это граница данных, а не нулевое значение метрики.
''')]


@notebook("06_departments_publications.ipynb")
def cells_depts_pubs():
    return [md('''
# 06. Подразделения и работы

Задачи 6 и 8 (часть про годы). Здесь: состав подразделений и связи людей с подразделениями,
а также распределение работ по годам и по типам.
'''), code(PRELUDE), md("## Подразделения"), code(r'''
departments = stage.department_composition()
stage.write(departments, "departments", "graph")
display(departments.head(20))

kinds = stage.department_kinds()
stage.write(kinds, "department_kinds", "graph")
display(kinds)
'''), code(r'''
fig, axes = plt.subplots(1, 2, figsize=(16, 8))
top = departments.head(20).iloc[::-1]
labels = top["name_ru"].fillna(top["name_en"]).fillna(top["department_id"])
axes[0].barh(labels, top["persons"], color=stage.MONO(0.6))
value_labels(axes[0])
axes[0].set_xlabel("человек, штук"); axes[0].set_title("20 подразделений по числу людей")

kind_plot = kinds.sort_values("departments")
axes[1].barh(kind_plot["kind"], kind_plot["departments"], color=stage.MONO(0.35), label="всего узлов")
axes[1].barh(kind_plot["kind"], kind_plot["with_people"], color=stage.MONO(0.75), label="есть люди")
axes[1].legend(); axes[1].set_xlabel("подразделений, штук"); axes[1].set_title("Подразделения по типу")
fig.tight_layout(); stage.save(fig, "departments", "graph"); show("departments", "graph")
'''), md("## Работы: годы и типы"), code(r'''
years = stage.publication_years()
stage.write(years, "publication_years", "graph")
total = int(stage.publications().shape[0])
print("работ всего:", total, "| без года:", total - int(years["publications"].sum()))
display(years)

profiles = stage.publication_profile_counts()
for name, frame in profiles.items():
    stage.write(frame, f"publication_{name}", "graph")
    display(frame)
'''), code(r'''
fig, axes = plt.subplots(1, 2, figsize=(16, 6.5))
axes[0].bar(years["year"].astype(str), years["publications"], color=stage.MONO(0.55))
axes[0].bar_label(axes[0].containers[0], fmt="%d", padding=3, fontsize=9)
axes[0].margins(y=0.15)
axes[0].set_xlabel("год публикации"); axes[0].set_ylabel("работ, штук"); axes[0].set_title("Работы по годам")
ordered = years.sort_values("year")
cumulative = 100 * ordered["publications"].cumsum() / ordered["publications"].sum()
axes[1].plot(ordered["year"], cumulative, marker="o", color=stage.MONO(0.7))
for year, value in zip(ordered["year"], cumulative, strict=True):
    axes[1].annotate(f"{value:.0f}%", (year, value), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=9)
axes[1].set_ylim(0, 115); axes[1].set_xlabel("год публикации")
axes[1].set_ylabel("работ накопленным итогом, %"); axes[1].set_title("Накопленная доля работ")
fig.suptitle("Годы работ в графе"); fig.tight_layout(); stage.save(fig, "publication_years", "graph"); show("publication_years", "graph")
'''), md('''
Годы ограничены периодом выгрузки: крайние годы это границы среза, а не начало и конец публикаций.
Одна работа без года не попадает в годовую таблицу, поэтому сумма по годам на единицу меньше
общего числа работ.
''')]


@notebook("07_correlations.ipynb")
def cells_correlations():
    return [md('''
# 07. Связи метрик репозитория

Задача 7. Ранговая корреляция Спирмена между научной активностью и звёздами, форками, числом
авторов и числом работ. Спирмен выбран потому, что связь не обязана быть линейной, а хвосты у
звёзд тяжёлые. В таблице у каждой пары указано число репозиториев без пропусков по обеим метрикам.

Причинных выводов здесь нет: коэффициент показывает совместное изменение, а не влияние.
'''), code(PRELUDE), code(r'''
pairs = [
    ("papers", "stars_num"), ("papers", "forks_num"), ("papers", "authors"),
    ("papers", "contributors"), ("papers", "topics_count"),
    ("implements", "stars_num"), ("mentions", "stars_num"), ("contributors", "stars_num"),
    ("authors", "contributors"), ("implements", "mentions"),
]
repos = stage.repository_flags()
rows = []
for selection in stage.SELECTIONS:
    for left, right in pairs:
        row = stage.spearman(repos, left, right, stage.mask_for(repos, selection))
        row["selection"] = selection
        rows.append(row)
correlations = pd.DataFrame(rows)[["selection", "left", "right", "pairs", "rho", "p"]]
correlations["left_name"] = correlations["left"].map(stage.METRIC_NAMES)
correlations["right_name"] = correlations["right"].map(stage.METRIC_NAMES)
stage.write(correlations, "correlations", "graph")
display(correlations)
'''), code(r'''
columns = ["stars_num", "forks_num", "topics_count", "contributors", "authors",
           "implements", "mentions", "papers", "departments"]
labels = [stage.METRIC_NAMES[c] for c in columns]
fig, axes = plt.subplots(1, 2, figsize=(18, 8.5))
for ax, selection in zip(axes, stage.SELECTIONS, strict=True):
    part = repos.loc[stage.mask_for(repos, selection), columns].apply(pd.to_numeric, errors="coerce")
    corr = part.corr(method="spearman")
    image = ax.imshow(corr, cmap=stage.MONO, vmin=-1, vmax=1)
    ax.set_xticks(range(len(columns)), labels, rotation=35, ha="right")
    ax.set_yticks(range(len(columns)), labels)
    for i in range(len(columns)):
        for j in range(len(columns)):
            value = corr.iloc[i, j]
            ax.text(j, i, "" if pd.isna(value) else f"{value:.2f}", ha="center", va="center",
                    fontsize=7, color="white" if abs(value) > 0.6 else "black")
    ax.set_title(f"{selection}: репозиториев {int(stage.mask_for(repos, selection).sum())}")
    ax.grid(False)
bar = fig.colorbar(image, ax=axes, shrink=0.75)
bar.set_label("ранговая корреляция Спирмена, от -1 до 1")
fig.suptitle("Попарные связи метрик репозитория", fontsize=14)
stage.save(fig, "correlation_matrix", "graph"); show("correlation_matrix", "graph")
'''), md("## Работы и звёзды: точки"), code(r'''
part = repos.loc[stage.mask_for(repos, "all")]
x = pd.to_numeric(part["papers"], errors="coerce")
y = pd.to_numeric(part["stars_num"], errors="coerce")
keep = x.notna() & y.notna()
x, y = x[keep], y[keep]
caps = (max(float(x.quantile(0.99)), 1.0), max(float(y.quantile(0.99)), 1.0))
ranges = ((max(float(x.max()), 1.0), max(float(y.max()), 1.0), "весь диапазон"),
          (caps[0], caps[1], "обрезка осей по 99-му процентилю"))
fig, axes = plt.subplots(1, 2, figsize=(16, 7))
for ax, (xmax, ymax, note) in zip(axes, ranges, strict=True):
    ax.scatter(x, y, s=20, alpha=0.45, color=stage.MONO(0.75), edgecolors="none")
    ax.set_xlim(-0.5, xmax * 1.05); ax.set_ylim(-5, ymax * 1.05)
    ax.set_xlabel("работ по обеим связям у репозитория, штук")
    ax.set_ylabel("звёзд GitHub у репозитория, штук")
    above = 100 * float(((x > xmax) | (y > ymax)).mean())
    ax.set_title(f"{note}: точек {len(x)}, вне кадра {above:.1f}%")
fig.suptitle("Работы и звёзды по репозиториям, весь граф", fontsize=14)
fig.tight_layout(); stage.save(fig, "stars_vs_papers", "graph"); show("stars_vs_papers", "graph")
'''), md("## Научные и остальные репозитории"), code(r'''
scientific = stage.matrix()
scientific["group"] = np.where(scientific["scientific"], "есть научная связь", "нет научной связи")
grouped = scientific.groupby("group").agg(
    repositories=("repo_id", "size"),
    stars_median=("stars_num", "median"),
    forks_median=("forks_num", "median"),
    topics_median=("topics_count", "median"),
    contributors_median=("contributors", "median"),
    authors_median=("authors", "median"),
).reset_index()
stage.write(grouped, "scientific_groups", "graph")
display(grouped)

plot = grouped.set_index("group")[["stars_median", "forks_median", "topics_median", "authors_median", "contributors_median"]]
plot.columns = [stage.METRIC_NAMES[c.replace("_median", "")] for c in plot.columns]
fig, ax = plt.subplots(figsize=(12, 6.5))
plot.plot.barh(ax=ax, color=[stage.MONO(0.85), stage.MONO(0.65), stage.MONO(0.45), stage.MONO(0.25), stage.MONO(0.1)])
value_labels(ax, fmt="%.1f", fontsize=9)
ax.set_xlabel("медиана, штук"); ax.set_title("Медианы метрик: есть научная связь и нет")
fig.tight_layout(); stage.save(fig, "scientific_groups", "graph"); show("scientific_groups", "graph")
''')]
