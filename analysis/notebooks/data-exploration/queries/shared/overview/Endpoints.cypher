MATCH (a)-[r]->(b)
RETURN
  head(labels(a)) AS from_type,
  type(r) AS relationship,
  head(labels(b)) AS to_type,
  count(*) AS count
ORDER BY from_type, relationship, count DESC
