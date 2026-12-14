MATCH (r:Repository)
CALL (r) {
  OPTIONAL MATCH (r)-[:OWNED_BY]->(o:GitHubProfile)
  RETURN count(DISTINCT o) AS owners, head(collect(DISTINCT o.type)) AS owner_type
}
CALL (r) {
  OPTIONAL MATCH (r)-[:IMPLEMENTS]->(p:Publication)
  RETURN count(DISTINCT p) AS implements
}
CALL (r) {
  OPTIONAL MATCH (m:Publication)-[ml:MENTIONS_LINK]->(r)
  RETURN count(DISTINCT m) AS mentions,
         count(DISTINCT CASE WHEN ml.is_relevant THEN m END) AS mentions_relevant
}
CALL (r) {
  OPTIONAL MATCH (c:Person)-[ct:CONTRIBUTED_TO]->(r)
  RETURN count(DISTINCT c) AS contributors,
         count(DISTINCT CASE WHEN ct.role = 'owner' THEN c END) AS contributor_owners
}
CALL (r) {
  OPTIONAL MATCH (a:Person)-[:AUTHORED]->(pa:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r)
  RETURN count(DISTINCT a) AS authors, count(DISTINCT pa) AS papers
}
CALL (r) {
  OPTIONAL MATCH (pd:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r)
  OPTIONAL MATCH (pd)-[:PRODUCED_BY]->(d:Department)
  RETURN count(DISTINCT d) AS departments
}
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.language AS language,
  r.license AS license,
  r.stars_num AS stars_num,
  r.forks_num AS forks_num,
  r.has_readme AS has_readme,
  r.archived AS archived,
  r.is_fork AS is_fork,
  r.last_updated AS last_updated,
  r.topics AS topics,
  owners,
  owner_type,
  implements,
  mentions,
  mentions_relevant,
  contributors,
  contributor_owners,
  authors,
  papers,
  departments
ORDER BY stars_num DESC, repo
