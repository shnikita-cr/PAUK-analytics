MATCH (p:Publication)-[ml:MENTIONS_LINK]->(r:Repository)
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  p.id AS publication_id,
  p.type AS publication_type,
  p.year AS year,
  ml.is_relevant AS is_relevant,
  ml.classification_status AS classification_status,
  ml.llm_confidence AS llm_confidence
ORDER BY stars DESC, year DESC, repo
