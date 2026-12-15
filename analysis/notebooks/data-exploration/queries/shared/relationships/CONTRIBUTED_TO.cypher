MATCH ()-[e:CONTRIBUTED_TO]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (pe:Person)-[e:CONTRIBUTED_TO]->(r:Repository)
RETURN
  labels(pe) AS from_type,
  pe.id AS from_id,
  labels(r) AS to_type,
  e.id AS to_id,
  e.role AS role,
  e.created_at AS created_at,
  e.updated_at AS updated_at;
