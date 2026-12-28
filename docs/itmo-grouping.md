# ITMO grouping

The stage 01 notebooks split people and repositories into ITMO and non-ITMO
groups. Two rules answer different questions and read different graph fields.
This analysis reads the stored graph property; it does not recompute ITMO
membership.

## Semantic definition in the PAUK pipeline

The main PAUK repository defines ITMO affiliation in the pipeline docs:

- [PAUK, `docs/diagrams/neo4j-schema-desc.md`](https://github.com/ITMO-NSS-team/PAUK/blob/main/docs/diagrams/neo4j-schema-desc.md):
  > A researcher or author, from ITMO or external, told apart by the `is_itmo`
  > property, not by the label.

  > `is_itmo` (`Boolean`): ITMO membership backed by authorship ROR or ORCID

- [PAUK, `docs/architecture/models.md`](https://github.com/ITMO-NSS-team/PAUK/blob/main/docs/architecture/models.md):
  > An explicit institution ROR for this author on a collected work or an
  > ORCID employment can support it; OpenAlex author-profile affiliation
  > alone cannot.

- [PAUK, `docs/architecture/neo4j-graph.md`](https://github.com/ITMO-NSS-team/PAUK/blob/main/docs/architecture/neo4j-graph.md) shows
  how the flag feeds the graph relations:

  ```cypher
  (:Person {is_itmo: true})  -[:BELONGS_TO]->     (:Department)
  (:Person {is_itmo: true})  -[:AUTHORED]->       (:Publication)
  (:Person {is_itmo: false}) -[:AUTHORED]->       (:Publication)
  (:Person {is_itmo: true})  -[:CONTRIBUTED_TO]-> (:Repository)
  ```

- [PAUK, `docs/architecture/scripts.md`](https://github.com/ITMO-NSS-team/PAUK/blob/main/docs/architecture/scripts.md) defines
  project-level qualification and the precedence of explicit institution ROR:

  > A project qualifies through `IMPLEMENTS` to an ITMO publication, a confirmed
  > ITMO `CONTRIBUTED_TO` owner, `DEVELOPED_BY` to an existing catalog department,
  > or a confirmed ITMO GitHub organization owner (`owner_type=organization` on a
  > GitHub URL).

  > Personal accounts (`owner_type=user`) and weak signals
  > (`possible`, e.g. city only) do not qualify.

  > For each publication author, an explicit `AUTHORED.institution_rors` list takes
  > precedence over `Person.is_itmo`. It must contain ITMO's ROR; an empty or
  > external-only list does not qualify.

In short, PAUK treats `Person.is_itmo` as a boolean node property backed by
authorship institution ROR or ORCID employment, never by the OpenAlex profile
affiliation alone. The same document ties the organization catalog and
`owner_type=organization` to project-level qualification, and excludes weak
signals such as a city name. The stage 01 rules below read the stored flag and
the owner links without rerunning that pipeline assessment.

## People: the `Person.is_itmo` property

`Person.is_itmo` is a node property in Neo4j. The query
`queries/01_descriptive_analytics/shared/fields/Person__1.cypher` reads it into
`data/tables/node_Person.parquet`. The groups in
`analysis/01_descriptive_analytics/visuals.py::groups` are:

- `ИТМО (is_itmo=True)`
- `Не ИТМО (is_itmo=False)`
- `Принадлежность не определена` when the property has no value

`Publication.is_itmo` is true when at least one `AUTHORED` author is ITMO;
`Department.is_itmo` is true when at least one `BELONGS_TO` member is ITMO.
Those derived flags come from the same node property. The query
`queries/01_descriptive_analytics/shared/fields/Department__1.cypher` computes
both `Department.is_itmo` and `itmo_people_count` from the same `BELONGS_TO`
count, so in the current capture the 63 departments with `is_itmo=False` also
have `itmo_people_count=0` and `people_count=0`.

## Repositories: `OWNED_BY`, the catalog and the owner profile

The `OWNED_BY` relationship goes from `Repository` to a GitHub account. The
query `queries/01_descriptive_analytics/joins/Owners.cypher` exports it to
`data/tables/OwnerLinks.parquet` with `repo_id`, `owner_login` and `owner_type`
(`user` or `organization`). `visuals.py::load` joins that table with
`Person.github`, the catalog at `analysis/itmo_github_orgs.json` and the
collected GitHub profile of the owner.

The descriptive groups compare repositories by an observed owner link to ITMO.
A repository joins `ИТМО (связь владельца найдена)` when any owner link fires at
least one of four signals:

- the login matches `Person.github` of a person with `Person.is_itmo=True`;
- the login appears in `organizations[].login` of
  `analysis/itmo_github_orgs.json`;
- the login contains `itmo`;
- the owner profile has `itmo` in `company`, `location` or `name`.

Every other repository joins `Не отмечены как ИТМО`. That group also holds
owners the graph never assessed, so its label marks an absent link and says
nothing about the owner being external. The comparison describes the corpus and
does not estimate the difference between ITMO and all external repositories.

The load keeps the narrow rule and the reason for an absent group in separate
columns, so the coverage table can be audited without rerunning the analysis:

- `is_itmo` and `Аудит владельца`: the narrow rule. A user link takes
  `Person.is_itmo` when all matching Person nodes agree; an organization link
  counts as ITMO only through the catalog; any other link stays undefined. The
  three values are `ИТМО (владелец из каталога или Person.is_itmo=True)`,
  `Не ИТМО (Person.is_itmo=False)` and `Принадлежность не определена`.
- `Признаки владельца`: the signals that fired, or `нет`.
- `Причина`: `организация вне каталога`, `пользователь не оценён` or
  `нет строки владения` for a repository without an `OWNED_BY` row.

`analysis/itmo_github_orgs.json` is tracked in git. It lists nine laboratory and
organization logins whose GitHub profile does not state ITMO affiliation on its
own.

## Wider selection rule for the reuse study

`analysis/01_descriptive_analytics/itmo_repos.py` uses a broader binary rule on
repositories with `IMPLEMENTS` and writes `data/tables/repo_ownership.json`.
A repository is ITMO when at least one signal fires: `person_github`
(`Person.github` match), `org_catalog` (`analysis/itmo_github_orgs.json`),
`itmo_in_login`, or `profile_itmo` (`company`, `location` or `name` on the
GitHub profile mentions ITMO). This rule has no separate non-ITMO group and no
undefined group. `analysis/03_reuse_methods/classify.py` reads
`data/tables/repo_ownership.json` to build the stage 03 selection.
