MATCH ()-[e:DEVELOPED_BY]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (src)-[e:DEVELOPED_BY]->(dst)
RETURN
  labels(src) AS from_type,
  src.id AS from_id,
  labels(dst) AS to_type,
  dst.id AS to_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at,
  properties(e) AS extra_props;
