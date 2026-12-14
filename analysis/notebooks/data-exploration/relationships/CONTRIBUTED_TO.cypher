MATCH ()-[r:CONTRIBUTED_TO]->()
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (a)-[r:CONTRIBUTED_TO]->(b)
RETURN
  labels(a) AS from_type,
  a.id AS from_id,
  labels(b) AS to_type,
  b.id AS to_id,
  r.role AS role,
  r.created_at AS created_at,
  r.updated_at AS updated_at;
