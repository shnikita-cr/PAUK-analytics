MATCH (c:Person)-[ct:CONTRIBUTED_TO]->(r:Repository)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  c.id AS person_id,
  ct.role AS role,
  c.is_itmo AS is_itmo,
  c.degree AS degree,
  c.github AS github,
  c.h_index AS h_index,
  c.works_count AS works_count
ORDER BY stars DESC, repo
