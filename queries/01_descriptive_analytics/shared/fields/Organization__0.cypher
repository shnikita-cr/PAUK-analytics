MATCH (org:Organization)
UNWIND keys(org) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
