// The mentions that point at a LinkCandidate instead of a repository.
MATCH (p:Publication)-[ml:MENTIONS_LINK]->(lc:LinkCandidate)
RETURN
  lc.host AS host,
  ml.is_relevant AS is_relevant,
  ml.classification_status AS classification_status,
  count(*) AS edges
ORDER BY edges DESC
