MATCH ()-[bt:BELONGS_TO]->()
UNWIND keys(bt) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
