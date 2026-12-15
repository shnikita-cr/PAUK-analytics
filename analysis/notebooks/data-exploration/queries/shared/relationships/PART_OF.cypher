MATCH ()-[e:PART_OF]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (d:Department)-[e:PART_OF]->(d2:Department)
RETURN
  labels(d) AS from_type,
  d.id AS from_id,
  labels(d2) AS to_type,
  d2.id AS to_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at,
  properties(e) AS extra_props;
