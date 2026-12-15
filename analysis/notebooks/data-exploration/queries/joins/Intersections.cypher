// Which relationships each repository sits in, one row per repository.
MATCH (r:Repository)
CALL (r) {
  OPTIONAL MATCH (p:Publication)-[:MENTIONS_LINK]->(r)
  RETURN count(DISTINCT p) AS mentions
}
CALL (r) {
  OPTIONAL MATCH (r)-[:IMPLEMENTS]->(p:Publication)
  RETURN count(DISTINCT p) AS implements
}
CALL (r) {
  OPTIONAL MATCH (pe:Person)-[:CONTRIBUTED_TO]->(r)
  RETURN count(DISTINCT pe) AS contributors
}
CALL (r) {
  OPTIONAL MATCH (r)-[:OWNED_BY]->(gp:GitHubProfile)
  RETURN count(DISTINCT gp) AS owners
}
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.stars_num AS stars,
  mentions > 0 AS mentioned,
  implements > 0 AS implemented,
  contributors > 0 AS contributed,
  owners > 0 AS owned
ORDER BY stars DESC, repo;

// How the `contributors` property compares with the CONTRIBUTED_TO edges.
MATCH (r:Repository)
OPTIONAL MATCH (pe:Person)-[:CONTRIBUTED_TO]->(r)
WITH r, count(DISTINCT pe) AS edge_contributors
RETURN
  coalesce(r.name, r.url) AS repo,
  size(coalesce(r.contributors, [])) AS property_contributors,
  edge_contributors,
  size(coalesce(r.contributors, [])) - edge_contributors AS difference
ORDER BY abs(size(coalesce(r.contributors, [])) - edge_contributors) DESC, repo;

// The mentions that point at a LinkCandidate instead of a repository.
MATCH (p:Publication)-[ml:MENTIONS_LINK]->(lc:LinkCandidate)
RETURN
  lc.host AS host,
  ml.is_relevant AS is_relevant,
  ml.classification_status AS classification_status,
  count(*) AS edges
ORDER BY edges DESC
