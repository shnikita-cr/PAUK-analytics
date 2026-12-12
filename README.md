# PAUK-analytics

Аналитика и исследования по переиспользованию открытого кода ИТМО.
Работает поверх данных проекта PAUK: выгрузок MongoDB и Neo4j.

## Раскладка

- `analysis/forks/` — скрипты `01`..`21` по форкам и производным репозиториям ИТМО,
  от классификации до таблицы датасета. Промежуточные данные (`data/`, `raw/`, `cache/`,
  `out/`) лежат рядом и в git не идут.
- `analysis/itmo_github_orgs.json` — список GitHub-организаций ИТМО, нужен скриптам `02` и `07`.
- `scripts/git_activity_to_csv.py` — выгрузка истории коммитов в CSV по веткам.
- `scripts/contact_analysis.py` — контакты против числа публикаций, читает Neo4j.

## Запуск

```bash
uv run python analysis/forks/02_itmo_repos.py
```

Скрипты с GitHub API (`03_forks.py`, `05_compare.py`, `06_prs.py`, `09_owners.py`,
`16_fedot_dependents.py`) требуют `GITHUB_TOKEN` и запускаются через `uv run`.
