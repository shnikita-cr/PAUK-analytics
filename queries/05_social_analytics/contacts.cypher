MATCH (p:Person)-[:AUTHORED]->(pub:Publication)
WITH p, count(DISTINCT pub.id) AS pubs, max(pub.year)-min(pub.year) AS span
OPTIONAL MATCH (p)-[:AUTHORED]->(:Publication)<-[:AUTHORED]-(q:Person)
WHERE p.id <> q.id
RETURN p.id AS pid, p.is_itmo AS itmo, pubs, span,
       count(DISTINCT q.id) AS contacts
