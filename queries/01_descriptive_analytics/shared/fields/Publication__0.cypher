MATCH (p:Publication)
UNWIND keys(p) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
