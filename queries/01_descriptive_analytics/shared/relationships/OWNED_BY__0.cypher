MATCH ()-[ob:OWNED_BY]->()
UNWIND keys(ob) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
