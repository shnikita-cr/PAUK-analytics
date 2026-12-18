MATCH ()-[pb:PRODUCED_BY]->()
UNWIND keys(pb) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)-[pb:PRODUCED_BY]->(d:Department)
RETURN
  labels(p) AS from_type,
  p.id AS from_id,
  labels(d) AS to_type,
  d.id AS to_id,
  pb.created_at AS created_at,
  pb.updated_at AS updated_at,
  properties(pb) AS extra_props;
