MATCH ()-[po:PART_OF]->()
UNWIND keys(po) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
