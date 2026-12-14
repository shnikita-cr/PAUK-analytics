MATCH (a:Person)-[:AUTHORED]->(p:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r:Repository)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  a.id AS person_id,
  a.is_itmo AS is_itmo,
  a.degree AS degree,
  a.github AS github,
  a.h_index AS h_index,
  a.works_count AS works_count,
  count(DISTINCT p) AS linked_papers
ORDER BY stars DESC, repo
