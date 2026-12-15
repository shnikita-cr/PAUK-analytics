MATCH (d:Department)
UNWIND keys(d) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (d:Department)
RETURN
  d.id AS id,
  d.name_en AS name_en,
  d.name_ru AS name_ru,
  d.name_variants AS name_variants,
  d.context_aliases AS context_aliases,
  d.kind AS kind,
  d.parent_id AS parent_id,
  d.organization_id AS organization_id,
  d.created_at AS created_at,
  d.updated_at AS updated_at;
