MATCH ()-[e:PRODUCED_BY]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)-[e:PRODUCED_BY]->(d:Department)
RETURN
  labels(p) AS from_type,
  p.id AS from_id,
  labels(d) AS to_type,
  d.id AS to_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at,
  properties(e) AS extra_props;
