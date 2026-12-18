MATCH ()-[au:AUTHORED]->()
UNWIND keys(au) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
