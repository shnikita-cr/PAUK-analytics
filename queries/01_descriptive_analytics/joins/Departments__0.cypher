MATCH (p:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r:Repository)
MATCH (p)-[:PRODUCED_BY]->(d:Department)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  d.id AS department_id,
  d.name_en AS department_en,
  d.name_ru AS department_ru,
  d.kind AS kind,
  count(DISTINCT p) AS linked_papers
ORDER BY stars DESC, repo
