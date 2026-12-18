MATCH (p:Person) WHERE p.github IS NOT NULL RETURN p.id AS id, p.github AS github
