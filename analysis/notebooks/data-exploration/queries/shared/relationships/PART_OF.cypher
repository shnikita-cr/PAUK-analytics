MATCH ()-[po:PART_OF]->()
UNWIND keys(po) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (d:Department)-[po:PART_OF]->(d2:Department)
RETURN
  labels(d) AS from_type,
  d.id AS from_id,
  labels(d2) AS to_type,
  d2.id AS to_id,
  po.created_at AS created_at,
  po.updated_at AS updated_at,
  properties(po) AS extra_props;
