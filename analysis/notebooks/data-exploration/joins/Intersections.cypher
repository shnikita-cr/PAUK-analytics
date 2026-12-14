// Which relationships each repository sits in, one row per repository.
MATCH (r:Repository)
CALL (r) {
  OPTIONAL MATCH (m:Publication)-[:MENTIONS_LINK]->(r)
  RETURN count(DISTINCT m) AS mentions
}
CALL (r) {
  OPTIONAL MATCH (r)-[:IMPLEMENTS]->(p:Publication)
  RETURN count(DISTINCT p) AS implements
}
CALL (r) {
  OPTIONAL MATCH (c:Person)-[:CONTRIBUTED_TO]->(r)
  RETURN count(DISTINCT c) AS contributors
}
CALL (r) {
  OPTIONAL MATCH (r)-[:OWNED_BY]->(o:GitHubProfile)
  RETURN count(DISTINCT o) AS owners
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
OPTIONAL MATCH (c:Person)-[:CONTRIBUTED_TO]->(r)
WITH r, count(DISTINCT c) AS edge_contributors
RETURN
  coalesce(r.name, r.url) AS repo,
  size(coalesce(r.contributors, [])) AS property_contributors,
  edge_contributors,
  size(coalesce(r.contributors, [])) - edge_contributors AS difference
ORDER BY abs(size(coalesce(r.contributors, [])) - edge_contributors) DESC, repo;

// The mentions that point at a LinkCandidate instead of a repository.
MATCH (:Publication)-[m:MENTIONS_LINK]->(lc:LinkCandidate)
RETURN
  lc.host AS host,
  m.is_relevant AS is_relevant,
  m.classification_status AS classification_status,
  count(*) AS edges
ORDER BY edges DESC
