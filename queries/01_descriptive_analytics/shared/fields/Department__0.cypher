MATCH (d:Department)
UNWIND keys(d) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
