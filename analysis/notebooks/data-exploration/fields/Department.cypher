MATCH (n:Department)
UNWIND keys(n) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (n:Department)
RETURN
  n.id AS id,
  n.name_en AS name_en,
  n.name_ru AS name_ru,
  n.name_variants AS name_variants,
  n.context_aliases AS context_aliases,
  n.kind AS kind,
  n.parent_id AS parent_id,
  n.organization_id AS organization_id,
  n.created_at AS created_at,
  n.updated_at AS updated_at;
