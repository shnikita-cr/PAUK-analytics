MATCH (p:Person)-[:AUTHORED]->(pub:Publication) RETURN p.id AS person_id, pub.id AS publication_id
