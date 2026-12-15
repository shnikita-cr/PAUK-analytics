MATCH (lc:LinkCandidate)
UNWIND keys(lc) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (lc:LinkCandidate)
RETURN
  lc.id AS id,
  lc.url AS url,
  lc.host AS host,
  lc.created_at AS created_at,
  lc.updated_at AS updated_at;
