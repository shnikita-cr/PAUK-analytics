MATCH ()-[bt:BELONGS_TO]->()
UNWIND keys(bt) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (pe:Person)-[bt:BELONGS_TO]->(d:Department)
RETURN
  labels(pe) AS from_type,
  pe.id AS from_id,
  labels(d) AS to_type,
  d.id AS to_id,
  bt.created_at AS created_at,
  bt.updated_at AS updated_at,
  properties(bt) AS extra_props;
