MATCH (n:Organization)
UNWIND keys(n) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (n:Organization)
RETURN
  n.id AS id,
  n.name_en AS name_en,
  n.name_ru AS name_ru,
  n.ror_id AS ror_id,
  n.country AS country,
  n.type AS type,
  n.created_at AS created_at,
  n.updated_at AS updated_at;
