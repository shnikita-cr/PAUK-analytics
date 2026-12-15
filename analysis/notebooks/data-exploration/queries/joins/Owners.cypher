MATCH (r:Repository)-[:OWNED_BY]->(o:GitHubProfile)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  o.login AS owner_login,
  o.name AS owner_name,
  o.type AS owner_type,
  o.company AS owner_company,
  o.location AS owner_location
ORDER BY stars DESC, repo
