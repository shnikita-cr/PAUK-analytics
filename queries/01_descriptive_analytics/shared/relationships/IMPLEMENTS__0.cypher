MATCH ()-[im:IMPLEMENTS]->()
UNWIND keys(im) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
