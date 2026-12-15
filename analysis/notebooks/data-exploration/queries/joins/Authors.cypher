MATCH (pe:Person)-[:AUTHORED]->(p:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r:Repository)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  pe.id AS person_id,
  pe.is_itmo AS is_itmo,
  pe.degree AS degree,
  pe.github AS github,
  pe.h_index AS h_index,
  pe.works_count AS works_count,
  pe.cited_by_count AS cited_by_count,
  count(DISTINCT p) AS linked_papers
ORDER BY stars DESC, repo
