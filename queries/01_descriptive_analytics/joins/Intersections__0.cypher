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
ORDER BY stars DESC, repo
