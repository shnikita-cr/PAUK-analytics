MATCH (pe:Person)
UNWIND keys(pe) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
