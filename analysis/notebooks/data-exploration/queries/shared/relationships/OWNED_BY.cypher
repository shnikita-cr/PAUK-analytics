MATCH ()-[ob:OWNED_BY]->()
UNWIND keys(ob) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (r:Repository)-[ob:OWNED_BY]->(gp:GitHubProfile)
RETURN
  labels(r) AS from_type,
  ob.id AS from_id,
  labels(gp) AS to_type,
  gp.id AS to_id,
  ob.created_at AS created_at,
  ob.updated_at AS updated_at,
  properties(ob) AS extra_props;
