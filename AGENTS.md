# AGENTS.md

Rules for an agent, and for a human opening this repository for the first time.

## What this is

Analytics over the PAUK project data: MongoDB and Neo4j dumps. Kept in a separate
repository so PAUK stays a clean product repo. Runs on local dumps, issues no new
requests to the live server.

Several studies may live here, each with its own scripts and data.

## General rules

- Repository text is English: documentation, templates, comments, commit bodies.
- Chat answers to the user are literary Russian, without slang or jargon (not
  «влить», «влито», «мерж», «пуш»). Say "объединить" for a branch merge,
  "отправить" for a push, "включить" for getting changes into a branch.
- Keep calculation parameters, filters, dependencies and environment settings in
  code and repository config files. No one-off manual edits or tuning that
  bypasses the scripts.
- Automate graph processing, dumps and report building so a repeat run needs no
  manual steps.
- Do not reinvent the wheel: use existing libraries, helpers and platform
  features instead of writing their equivalents by hand. Add a dependency when
  the project needs one, rather than copying its behaviour into local code.
- Work through problems and hypotheses in the priority order the user sets. A
  conclusion about an error or a data anomaly names the exact source and the
  concrete fix.

## Wording

- The words «канал», «свидетельство», «вердикт», the participles «изменённые»
  and «подтверждённые», the participle «проверенная» in any form, and the word
  «проекция» do not appear in anything we write: chat answers, docstrings,
  comments, notebook text, report lines, issue drafts. The English equivalents
  "channel", "evidence", "verdict" and "projection" are out too, along with the
  long dashes «—» and «–». Say «способ», «проверка», «исходные записи», «label»,
  «check», «note». Call a graph built from selected edges a «граф» or «сеть», and
  a saved query result a «результат запроса». The words «потребитель»/"consumer"
  and «популяция»/"population" are out too (this is not biology): a project or
  paper that reuses code is «заимствующий проект» / downstream, the set of
  repositories under study is «выборка» / selection. The borrowed word
  «харнесс» and its English spelling "harness" are out, and so is «обвязка»:
  say «среда» or name the concrete component. Replace a long dash with a colon,
  a comma, a semicolon or a plain hyphen.
- Write in the active voice. A passive construction, such as «таблица
  записывается скриптом», becomes an active one: «скрипт пишет таблицу».
- Names taken from the source data stay as they are: `membership_evidence` and
  `llm_verdict` are graph field names, dumps and queries that print them keep
  the spelling.
- Before calling work done, check the changed files:
  `grep -niE "канал|channel|свидетельств|evidence|вердикт|verdict|потребит|consumer|популяц|population|харнесс|harness|обвязк|проекц|projection|—|–|изменённ|подтверждённ|проверенн"`
  must find nothing, this file excepted.
- Numeric comparisons go in tables, never in prose. Fill-rate tables use the
  columns МАКС, Текущее состояние, Можно добавить, % от макс; every slot is
  counted once.

## Figures

- Charts use linear axes. A logarithmic scale appears only when the user asks for
  it, and the axis label then names the scale.
- A heavy tail is handled by clipping the axis at a stated percentile, never by
  changing the scale. State the clip in the title or the axis label, and show the
  unclipped version next to the clipped one, so both are visible.
- Put the unit of count on the axis and a number next to every bar or group. Keep
  the labels and numbers inside the canvas: headroom on the value axis, a figure
  height that grows with the number of categories.
- Fill-rate charts follow the exploration notebooks: percent on the axis and on
  every bar, a solid bar for a required field and a faded bar for an optional one,
  with a legend.

## Layout

- `analysis/common/`: shared configuration and database/API helpers.
- `analysis/01_descriptive_analytics/` through `analysis/09_research_paper/`: numbered research stages, including `07_5_graph_visualization/`.
- `config.toml`: locations, Neo4j profiles and cross-stage artifacts.
- `data/source/`: raw exports and caches; `data/tables/`: shared extracted tables; `data/<stage>/`: stage results. All data stays out of git.
- `local-instructions/`: research instructions, out of git. Start with `00_Порядок_работы.md`.

## Working with code and data

- Rely only on the current state of files on disk. Do not describe how the code
  was structured before, and leave no notes in code or docstrings like "was here
  before" or "legacy".
- Before you mention a function, class, variable, CLI flag or path, read it with
  the tools. If a file is missing, say so instead of guessing.
- Before an analysis script, check the real schema and headers of the local files
  or collections in `pauk-analytics-mongo` / `pauk-analytics-neo4j`, do not take
  fields from memory.
- Collect new features from the existing local dumps, with no new GitHub
  requests.

## Repository rules

- Keep scripts in git, data and notes out of it. CSV and datasets sit next to the
  data and land in `.gitignore`.
- Never cite explicit paths to files outside the repository (absolute paths, sibling
  helper folders, local instructions) in notebooks, code, docs, presentations or
  reports. Name tracked repository files by their path from the repository root.
- Notebook outputs stay in the file. Commit a notebook as it ran, results and
  images included, so the counts can be read without running the kernel again.
- Code comments in English. Prefer docstrings to inline comments and explain
  "why", not "what".
- Run human-facing text (README, docs, notes, issue drafts) through the
  `no-ai-slop` and `humanizer` skills before calling it done.
- Linter: `ruff`, config in `pyproject.toml`. Before done:
  `uv run ruff check <changed files>`.
- Run through `uv run`. Scripts using the GitHub API in `analysis/03_reuse_methods/` need `GITHUB_TOKEN`.
- Docker only inside Docker, no host-side npm.

## Data and server

- Do not touch the live server. Local containers: `pauk-analytics-mongo`,
  `pauk-analytics-neo4j`, started by `compose.yml`.
- Refresh local data with `docs/local-data.md`.
- In issue drafts, state the graph capture date and the archive date.

## Git

- Make intermediate commits during work: after each coherent piece of code,
  documentation or executed notebooks, commit it before moving on. Do not leave
  a long run of unrelated edits uncommitted.
- Commits and local operations (fetch, pull) are allowed as you work. Warn before
  state-changing ones.
- Commits: Conventional Commits, `type: short description`, atomic by meaning.
- `main` is protected. Work happens only on separate branches (`feat/...`,
  `fix/...`), no direct push to `main`.
- Push and any changes on GitHub, including PRs, only on a direct request or clear
  permission.
