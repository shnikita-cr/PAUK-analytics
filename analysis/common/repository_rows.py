"""Keep one row per repository when the graph lists multiple owners."""


def unique_repositories(rows):
    result = {}
    for row in rows:
        rid = row["id"]
        if rid not in result:
            result[rid] = row.copy()
            continue
        previous = result[rid]
        keys = (set(previous) | set(row)) - {"owner_login", "owner_type"}
        if any(previous.get(key) != row.get(key) for key in keys):
            raise ValueError(f"Conflicting repository records: {rid}")
        def owner_key(record):
            return (str(record.get("owner_login") or "").casefold(), str(record.get("owner_type") or ""))

        if owner_key(row) < owner_key(previous):
            result[rid] = row.copy()
    return list(result.values())
