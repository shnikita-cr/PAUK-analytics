MATCH (n:LinkCandidate)
UNWIND keys(n) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (n:LinkCandidate)
RETURN
  n.id AS id,
  n.url AS url,
  n.host AS host,
  n.created_at AS created_at,
  n.updated_at AS updated_at;
