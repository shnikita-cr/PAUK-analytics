MATCH (r:Repository)
OPTIONAL MATCH (r)-[:OWNED_BY]->(g:GitHubProfile)
RETURN r.id AS id, r.url AS url, r.created_at AS created_at,
       r.last_updated AS last_updated, r.forks_num AS forks_num,
       r.stars_num AS stars_num, r.is_fork AS is_fork, r.language AS language,
       r.archived AS archived, g.login AS owner_login, g.type AS owner_type
