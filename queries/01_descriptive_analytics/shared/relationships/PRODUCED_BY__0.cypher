MATCH ()-[pb:PRODUCED_BY]->()
UNWIND keys(pb) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
