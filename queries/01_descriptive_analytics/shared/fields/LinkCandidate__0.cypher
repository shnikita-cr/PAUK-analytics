MATCH (lc:LinkCandidate)
UNWIND keys(lc) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
