"""Entity-level measures from the local PAUK snapshot."""

import pandas as pd
from visuals import load

from config import NEO4J, stage_data
from neo4j_client import snapshot_directory  # noqa: E402

REPOSITORY_RULE = (
    "Связь владельца с ИТМО считается найденной, если сработал хотя бы один признак: логин владельца "
    "есть в каталоге analysis/itmo_github_orgs.json, владелец сопоставлен с Person.github при "
    "Person.is_itmo=True, ИТМО упомянут в логине владельца или в полях company, location, name его "
    "профиля GitHub. Остальные репозитории отнесены к группе без найденной связи, в неё же попадают "
    "владельцы с неизвестной принадлежностью. Сравнение описывает выборку, а не различие между ИТМО "
    "и всеми внешними репозиториями. Узкое правило и причины неопределённости остаются в полях "
    "«Аудит владельца» и «Причина». Подробности: docs/itmo-grouping.md."
)
PERSON_RULE = "Группы по Person.is_itmo: True, False и отсутствие значения."


SNAPSHOT = snapshot_directory()
EXPORTS = SNAPSHOT / "exports" / "01_descriptive_analytics"


def pairs(name, keys, reference):
    data = load(name)
    assert not data[keys].isna().any().any(), name
    assert not data.duplicated(keys).any(), name
    for key, ids in zip(keys, reference, strict=True):
        assert data[key].isin(ids).all(), (name, key)
    return data


def attach_counts(frame, key, links, field, suffix):
    counts = links.groupby(key)[field].nunique()
    frame[suffix] = frame[key].map(counts).fillna(0).astype(int)


def compute_scientific_tables():
    repo = load("RepositoryMatrix")
    person = load("Person")
    publication = load("Publication")
    for frame, key in [(repo, "repo_id"), (person, "id"), (publication, "id")]:
        assert frame[key].is_unique and frame[key].notna().all()
    refs = (repo.repo_id, publication.id)
    imp = pairs("Implements", ["repo_id", "publication_id"], refs)
    men = pairs("Mentions", ["repo_id", "publication_id"], refs)
    dev = pairs("RepoDevelopers", ["repo_id", "person_id"], (repo.repo_id, person.id))
    auth = pd.read_json(EXPORTS / "shared/relationships/AUTHORED__1.jsonl", lines=True)
    auth = auth.rename(columns={"from_id": "person_id", "to_id": "publication_id"})[["person_id", "publication_id"]]
    assert not auth.duplicated().any()
    assert auth.person_id.isin(person.id).all() and auth.publication_id.isin(publication.id).all()
    assert len(auth) == int(load("Relationships").set_index("type").loc["AUTHORED", "count"])
    assert person.id.map(auth.groupby("person_id").publication_id.nunique()).fillna(0).eq(person.papers_count).all()
    pub_flags = auth.merge(person[["id", "is_itmo"]], left_on="person_id", right_on="id", validate="many_to_one")
    assert (
        publication.id.map(pub_flags.groupby("publication_id").is_itmo.any())
        .fillna(False)
        .eq(publication.is_itmo)
        .all()
    )
    assert dev.person_id.map(person.set_index("id").is_itmo).eq(dev.is_itmo).all()
    department = load("Department")
    produced = pd.read_json(EXPORTS / "shared/relationships/PRODUCED_BY__1.jsonl", lines=True)
    produced = produced.rename(columns={"from_id": "publication_id", "to_id": "department_id"})[
        ["publication_id", "department_id"]
    ]
    assert produced.publication_id.isin(publication.id).all() and produced.department_id.isin(department.id).all()
    assert not produced.duplicated().any()
    men["is_relevant"] = men.is_relevant.astype("boolean")
    relevant = men[men.is_relevant.eq(True)]
    author_links = {}
    department_links = {}
    for name, links in [("implements", imp), ("mentions", men), ("relevant", relevant)]:
        a = links[["repo_id", "publication_id"]].merge(auth, on="publication_id", how="inner")
        a = a[["repo_id", "person_id"]].drop_duplicates()
        author_links[name] = a
        d = (
            links[["repo_id", "publication_id"]]
            .merge(produced, on="publication_id")[["repo_id", "department_id"]]
            .drop_duplicates()
        )
        department_links[name] = d
        attach_counts(repo, "repo_id", d, "department_id", f"departments_{name}")
        attach_counts(repo, "repo_id", a, "person_id", f"authors_{name}")
        attach_counts(repo, "repo_id", links, "publication_id", f"papers_{name}")
        counts = a.groupby("person_id").repo_id.nunique()
        person[f"repos_{name}"] = person.id.map(counts).fillna(0).astype(int)
    attach_counts(repo, "repo_id", dev, "person_id", "developers")
    person["repos_developed"] = person.id.map(dev.groupby("person_id").repo_id.nunique()).fillna(0).astype(int)
    overlap = author_links["implements"].merge(dev[["repo_id", "person_id"]], validate="one_to_one")
    attach_counts(repo, "repo_id", overlap, "person_id", "author_developers")
    person["repos_both"] = person.id.map(overlap.groupby("person_id").repo_id.nunique()).fillna(0).astype(int)
    for target, base in [
        ("papers_implements", "implements"),
        ("papers_mentions", "mentions"),
        ("papers_relevant", "mentions_relevant"),
        ("developers", "contributors"),
    ]:
        assert repo[target].eq(repo[base]).all(), target
    all_auth = pd.concat([author_links["implements"], author_links["mentions"]]).drop_duplicates()
    attach_counts(repo, "repo_id", all_auth, "person_id", "all_linked_authors")
    assert repo.all_linked_authors.eq(repo.authors).all()
    all_departments = pd.concat([department_links["implements"], department_links["mentions"]]).drop_duplicates()
    attach_counts(repo, "repo_id", all_departments, "department_id", "all_linked_departments")
    assert repo.all_linked_departments.eq(repo.departments).all()
    assert repo.author_developers.le(repo.authors_implements).all()
    assert repo.author_developers.le(repo.developers).all()
    assert repo.papers_relevant.le(repo.papers_mentions).all()
    return repo, person, publication, imp, men, auth, dev


REPO_METRICS = {
    "stars_num": "Звёзды GitHub",
    "forks_num": "Форки GitHub",
    "papers_implements": "Публикации IMPLEMENTS",
    "papers_mentions": "Публикации MENTIONS_LINK (все)",
    "papers_relevant": "Публикации MENTIONS_LINK (is_relevant=True)",
    "authors_implements": "Авторы публикаций IMPLEMENTS",
    "authors_mentions": "Авторы публикаций MENTIONS_LINK (все)",
    "authors_relevant": "Авторы публикаций MENTIONS_LINK (is_relevant=True)",
    "departments_implements": "Подразделения PRODUCED_BY публикаций IMPLEMENTS",
    "departments_relevant": "Подразделения PRODUCED_BY публикаций MENTIONS_LINK (is_relevant=True)",
    "developers": "Разработчики CONTRIBUTED_TO",
    "author_developers": "Авторы IMPLEMENTS и разработчики того же репозитория",
}


def compute_endpoint_coverage():
    """Count distinct endpoints only when the stored identifiers cover those edges."""
    edges = load("Endpoints")
    counts = load("Nodes").set_index("label")["count"]
    joined = {
        "IMPLEMENTS": ("Implements", "repo_id", "publication_id"),
        "CONTRIBUTED_TO": ("RepoDevelopers", "person_id", "repo_id"),
        "OWNED_BY": ("OwnerLinks", "repo_id", "owner_login"),
    }
    rows = []
    for row in edges.itertuples(index=False):
        relation = row.relationship
        raw = pd.read_json(EXPORTS / f"shared/relationships/{relation}__1.jsonl", lines=True)
        raw = raw[
            raw.from_type.map(lambda x, label=row.from_type: label in x)
            & raw.to_type.map(lambda x, label=row.to_type: label in x)
        ]
        if relation in joined:
            table, begin, end = joined[relation]
            data = load(table)
            assert len(data) == row.count
            a, b = data[begin].nunique(), data[end].nunique()
            source = table
            if relation == "OWNED_BY":
                assert raw.to_id.notna().all() and b == raw.to_id.nunique()
                b = raw.to_id.nunique()
                source = "OwnerLinks + OWNED_BY__1"
        elif len(raw) == row.count and raw[["from_id", "to_id"]].notna().all().all():
            a, b = raw.from_id.nunique(), raw.to_id.nunique()
            source = "shared/relationships"
        else:
            a = b = None
            source = "Только агрегат Endpoints: идентификаторы отсутствуют"
        rows.append(
            {
                "Начальный тип": row.from_type,
                "Отношение": relation,
                "Конечный тип": row.to_type,
                "Связей": row.count,
                "Уникальных начальных узлов": a,
                "Уникальных конечных узлов": b,
                "Охват начальных узлов, %": round(100 * a / counts[row.from_type], 2) if a is not None else None,
                "Охват конечных узлов, %": round(100 * b / counts[row.to_type], 2) if b is not None else None,
                "Источник": source,
            }
        )
    return pd.DataFrame(rows)


TABLE_NAMES = ("repositories", "persons", "publications", "implements", "mentions", "authors", "developers")


def results_directory():
    return stage_data("01_descriptive_analytics") / SNAPSHOT.relative_to(NEO4J) / "scientific"


def save_scientific_tables():
    out = results_directory()
    out.mkdir(parents=True, exist_ok=True)
    tables = dict(zip(TABLE_NAMES, compute_scientific_tables(), strict=True))
    tables["endpoint_coverage"] = compute_endpoint_coverage()
    for name, frame in tables.items():
        destination = out / f"{name}.parquet"
        temporary = destination.with_suffix(".tmp")
        frame.to_parquet(temporary, index=False)
        temporary.replace(destination)


OWNERSHIP_COLUMNS = ("is_itmo", "Группа владельца", "Аудит владельца", "Причина", "Признаки владельца")


def scientific_tables():
    frames = tuple(pd.read_parquet(results_directory() / f"{name}.parquet") for name in TABLE_NAMES)
    repo = frames[0]
    current = load("RepositoryMatrix").set_index("repo_id")
    for column in OWNERSHIP_COLUMNS:
        repo[column] = repo.repo_id.map(current[column])
    return frames


def endpoint_coverage():
    return pd.read_parquet(results_directory() / "endpoint_coverage.parquet")
