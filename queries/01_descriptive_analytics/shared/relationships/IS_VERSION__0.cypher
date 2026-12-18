MATCH ()-[iv:IS_VERSION]->()
UNWIND keys(iv) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
