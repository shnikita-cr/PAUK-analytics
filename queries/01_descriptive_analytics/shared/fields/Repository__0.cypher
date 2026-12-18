MATCH (r:Repository)
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
