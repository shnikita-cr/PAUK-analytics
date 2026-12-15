MATCH ()-[r:DEVELOPED_BY]->()
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (a)-[r:DEVELOPED_BY]->(b)
RETURN
  labels(a) AS from_type,
  a.id AS from_id,
  labels(b) AS to_type,
  b.id AS to_id,
  r.created_at AS created_at,
  r.updated_at AS updated_at,
  properties(r) AS extra_props;
