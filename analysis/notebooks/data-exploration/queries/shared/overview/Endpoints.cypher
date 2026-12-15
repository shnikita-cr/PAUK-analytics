MATCH (src)-[rel]->(dst)
RETURN
  head(labels(src)) AS from_type,
  type(rel) AS relationship,
  head(labels(dst)) AS to_type,
  count(*) AS count
ORDER BY from_type, relationship, count DESC
