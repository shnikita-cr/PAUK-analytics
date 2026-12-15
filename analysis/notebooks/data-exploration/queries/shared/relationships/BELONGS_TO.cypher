MATCH ()-[e:BELONGS_TO]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (pe:Person)-[e:BELONGS_TO]->(d:Department)
RETURN
  labels(pe) AS from_type,
  pe.id AS from_id,
  labels(d) AS to_type,
  d.id AS to_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at,
  properties(e) AS extra_props;
