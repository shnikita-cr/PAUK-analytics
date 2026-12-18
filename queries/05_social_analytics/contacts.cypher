MATCH (p:Person)-[:AUTHORED]->(pub:Publication)
WITH p, count(DISTINCT pub.id) AS pubs, max(pub.year)-min(pub.year) AS span
MATCH (p)-[:AUTHORED]->(:Publication)<-[:AUTHORED]-(q:Person)
WHERE p.id <> q.id
RETURN p.id AS pid, coalesce(p.is_itmo, false) AS itmo, pubs, span,
       count(DISTINCT q.id) AS contacts
