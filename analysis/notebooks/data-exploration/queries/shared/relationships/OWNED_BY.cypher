MATCH ()-[e:OWNED_BY]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (r:Repository)-[e:OWNED_BY]->(gp:GitHubProfile)
RETURN
  labels(r) AS from_type,
  e.id AS from_id,
  labels(gp) AS to_type,
  gp.id AS to_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at,
  properties(e) AS extra_props;
