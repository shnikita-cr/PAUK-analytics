MATCH (g:GitHubProfile) RETURN g.login AS login, g.type AS type, g.company AS company, g.location AS location, g.name AS name
