MATCH ()-[e]->()
RETURN type(e) AS type, count(*) AS count
ORDER BY count DESC
