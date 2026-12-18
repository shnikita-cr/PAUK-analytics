MATCH (r:Repository)
OPTIONAL MATCH (r)<-[ct:CONTRIBUTED_TO]-()
WITH r, count(ct) AS contributions
OPTIONAL MATCH (r)-[im:IMPLEMENTS]->()
WITH r, contributions, count(im) AS implementations
OPTIONAL MATCH ()-[ml:MENTIONS_LINK]->(r)
WITH r, contributions, implementations, count(ml) AS mentions
RETURN
  count(r) AS repositories,
  count(CASE WHEN contributions > 0 THEN 1 END) AS with_contributions,
  count(CASE WHEN implementations > 0 THEN 1 END) AS with_implementations,
  count(CASE WHEN mentions > 0 THEN 1 END) AS with_mentions,
  count(CASE WHEN contributions + implementations + mentions > 0 THEN 1 END) AS with_any
