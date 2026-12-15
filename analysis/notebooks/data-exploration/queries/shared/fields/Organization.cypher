MATCH (org:Organization)
UNWIND keys(org) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (org:Organization)
RETURN
  org.id AS id,
  org.name_en AS name_en,
  org.name_ru AS name_ru,
  org.ror_id AS ror_id,
  org.country AS country,
  org.type AS type,
  org.created_at AS created_at,
  org.updated_at AS updated_at;
