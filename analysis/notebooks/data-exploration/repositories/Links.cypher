MATCH (r:Repository)
OPTIONAL MATCH (r)<-[c:CONTRIBUTED_TO]-()
WITH r, count(c) AS contributions
OPTIONAL MATCH (r)-[i:IMPLEMENTS]->()
WITH r, contributions, count(i) AS implementations
OPTIONAL MATCH ()-[m:MENTIONS_LINK]->(r)
WITH r, contributions, implementations, count(m) AS mentions
RETURN
  count(r) AS repositories,
  count(CASE WHEN contributions > 0 THEN 1 END) AS with_contributions,
  count(CASE WHEN implementations > 0 THEN 1 END) AS with_implementations,
  count(CASE WHEN mentions > 0 THEN 1 END) AS with_mentions,
  count(CASE WHEN contributions + implementations + mentions > 0 THEN 1 END) AS with_any;

MATCH (r:Repository)
OPTIONAL MATCH (r)<-[c:CONTRIBUTED_TO]-()
WITH r, count(c) AS contributions
OPTIONAL MATCH (r)-[i:IMPLEMENTS]->()
WITH r, contributions, count(i) AS implementations
OPTIONAL MATCH ()-[m:MENTIONS_LINK]->(r)
WITH r, contributions, implementations, count(m) AS mentions
RETURN
  r.name AS name,
  r.stars_num AS stars,
  r.forks_num AS github_forks,
  contributions,
  implementations,
  mentions,
  contributions + implementations + mentions AS links
ORDER BY links DESC, stars DESC
