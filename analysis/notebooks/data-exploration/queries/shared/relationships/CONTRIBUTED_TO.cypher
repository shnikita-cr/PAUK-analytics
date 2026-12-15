MATCH ()-[ct:CONTRIBUTED_TO]->()
UNWIND keys(ct) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (pe:Person)-[ct:CONTRIBUTED_TO]->(r:Repository)
RETURN
  labels(pe) AS from_type,
  pe.id AS from_id,
  labels(r) AS to_type,
  ct.id AS to_id,
  ct.role AS role,
  ct.created_at AS created_at,
  ct.updated_at AS updated_at;
