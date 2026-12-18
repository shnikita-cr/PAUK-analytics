MATCH (r:Repository)-[:OWNED_BY]->(gp:GitHubProfile)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  gp.login AS owner_login,
  gp.name AS owner_name,
  gp.type AS owner_type,
  gp.company AS owner_company,
  gp.location AS owner_location
ORDER BY stars DESC, repo
