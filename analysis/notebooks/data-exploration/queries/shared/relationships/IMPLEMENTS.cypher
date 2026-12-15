MATCH ()-[e:IMPLEMENTS]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (r:Repository)-[e:IMPLEMENTS]->(p:Publication)
RETURN
  labels(r) AS from_type,
  e.id AS from_id,
  labels(p) AS to_type,
  p.id AS to_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at,
  properties(e) AS extra_props;
