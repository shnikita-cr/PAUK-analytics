MATCH (r:Repository)-[:IMPLEMENTS]->(p:Publication)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  p.id AS publication_id,
  p.type AS publication_type,
  p.year AS year,
  p.venue_type AS venue_type,
  p.has_code AS has_code
ORDER BY stars DESC, year DESC, repo
