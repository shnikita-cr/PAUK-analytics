MATCH ()-[ct:CONTRIBUTED_TO]->()
UNWIND keys(ct) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
