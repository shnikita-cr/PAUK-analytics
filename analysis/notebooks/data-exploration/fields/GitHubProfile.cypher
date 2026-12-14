MATCH (n:GitHubProfile)
UNWIND keys(n) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (n:GitHubProfile)
RETURN
  n.id AS id,
  n.login AS login,
  n.name AS name,
  n.html_url AS html_url,
  n.description AS description,
  n.location AS location,
  n.company AS company,
  n.type AS type,
  n.created_at AS created_at,
  n.updated_at AS updated_at;
