MATCH ()-[rel]->()
RETURN type(rel) AS type, count(*) AS count
ORDER BY count DESC
