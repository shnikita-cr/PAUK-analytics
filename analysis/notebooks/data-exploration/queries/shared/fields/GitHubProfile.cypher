MATCH (gp:GitHubProfile)
UNWIND keys(gp) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (gp:GitHubProfile)
RETURN
  gp.id AS id,
  gp.login AS login,
  gp.name AS name,
  gp.html_url AS html_url,
  gp.description AS description,
  gp.location AS location,
  gp.company AS company,
  gp.type AS type,
  gp.created_at AS created_at,
  gp.updated_at AS updated_at;
