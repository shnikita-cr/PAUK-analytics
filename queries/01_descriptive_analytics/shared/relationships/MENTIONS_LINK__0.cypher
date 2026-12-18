MATCH ()-[ml:MENTIONS_LINK]->()
UNWIND keys(ml) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
