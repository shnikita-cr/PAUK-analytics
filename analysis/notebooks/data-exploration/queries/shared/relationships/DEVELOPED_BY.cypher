MATCH ()-[db:DEVELOPED_BY]->()
UNWIND keys(db) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (src)-[db:DEVELOPED_BY]->(dst)
RETURN
  labels(src) AS from_type,
  src.id AS from_id,
  labels(dst) AS to_type,
  dst.id AS to_id,
  db.created_at AS created_at,
  db.updated_at AS updated_at,
  properties(db) AS extra_props;
