MATCH (r:Repository)-[:IMPLEMENTS]->(p:Publication) RETURN r.id AS repo_id, p.id AS publication_id, p.year AS year
