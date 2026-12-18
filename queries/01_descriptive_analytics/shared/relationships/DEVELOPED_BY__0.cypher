MATCH ()-[db:DEVELOPED_BY]->()
UNWIND keys(db) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
