MATCH ()-[im:IMPLEMENTS]->()
UNWIND keys(im) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (r:Repository)-[im:IMPLEMENTS]->(p:Publication)
RETURN
  labels(r) AS from_type,
  im.id AS from_id,
  labels(p) AS to_type,
  p.id AS to_id,
  im.created_at AS created_at,
  im.updated_at AS updated_at,
  properties(im) AS extra_props;
