// Per-repository graph profile: one row per repository with every numeric, boolean and categorical signal around it.
MATCH (r:Repository)
CALL (r) {
  OPTIONAL MATCH (r)-[:OWNED_BY]->(gp:GitHubProfile)
  RETURN count(DISTINCT gp) AS owners,
         head(collect(DISTINCT gp.type)) AS owner_type,
         count(DISTINCT CASE WHEN gp.type = 'Organization' THEN gp END) AS owner_orgs,
         count(DISTINCT CASE WHEN gp.type = 'User' THEN gp END) AS owner_users,
         count(DISTINCT CASE WHEN gp.company IS NOT NULL THEN gp END) AS owners_with_company,
         count(DISTINCT CASE WHEN gp.location IS NOT NULL THEN gp END) AS owners_with_location
}
CALL (r) {
  OPTIONAL MATCH (r)-[:IMPLEMENTS]->(p:Publication)
  RETURN count(DISTINCT p) AS implements,
         min(p.year) AS implements_year_min,
         max(p.year) AS implements_year_max,
         count(DISTINCT CASE WHEN p.has_code THEN p END) AS implements_with_code
}
CALL (r) {
  OPTIONAL MATCH (p:Publication)-[ml:MENTIONS_LINK]->(r)
  WITH DISTINCT r, p, ml
  RETURN count(DISTINCT p) AS mentions,
         count(DISTINCT CASE WHEN ml.is_relevant THEN p END) AS mentions_relevant,
         count(DISTINCT CASE WHEN ml.is_relevant = false THEN p END) AS mentions_irrelevant,
         avg(ml.llm_confidence) AS mentions_confidence_mean,
         min(p.year) AS mentions_year_min,
         max(p.year) AS mentions_year_max
}
CALL (r) {
  OPTIONAL MATCH (pe:Person)-[ct:CONTRIBUTED_TO]->(r)
  WITH DISTINCT r, pe, ct
  RETURN count(DISTINCT pe) AS contributors,
         count(DISTINCT CASE WHEN ct.role = 'owner' THEN pe END) AS contributor_owners,
         count(DISTINCT CASE WHEN pe.is_itmo THEN pe END) AS contributors_itmo,
         max(pe.h_index) AS contributors_h_index_max,
         avg(pe.h_index) AS contributors_h_index_mean,
         max(pe.works_count) AS contributors_works_max,
         avg(pe.works_count) AS contributors_works_mean,
         max(pe.cited_by_count) AS contributors_cited_max
}
CALL (r) {
  OPTIONAL MATCH (pe:Person)-[:AUTHORED]->(p:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r)
  WITH DISTINCT r, pe
  RETURN count(pe) AS authors,
         count(CASE WHEN pe.is_itmo THEN pe END) AS authors_itmo,
         max(pe.h_index) AS authors_h_index_max,
         avg(pe.h_index) AS authors_h_index_mean,
         max(pe.works_count) AS authors_works_max,
         max(pe.cited_by_count) AS authors_cited_max
}
CALL (r) {
  OPTIONAL MATCH (p:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r)
  RETURN count(DISTINCT p) AS papers
}
CALL (r) {
  OPTIONAL MATCH (p:Publication)-[:IMPLEMENTS|MENTIONS_LINK]-(r)
  OPTIONAL MATCH (p)-[:PRODUCED_BY]->(d:Department)
  RETURN count(DISTINCT d) AS departments
}
RETURN
  r.id AS repo_id,
  coalesce(r.name, r.url) AS repo,
  r.language AS language,
  r.license AS license,
  r.stars_num AS stars_num,
  r.forks_num AS forks_num,
  size(coalesce(r.topics, [])) AS topics_count,
  size(coalesce(r.contributors, [])) AS contributors_prop_count,
  r.has_readme AS has_readme,
  r.archived AS archived,
  r.is_fork AS is_fork,
  r.last_updated AS last_updated,
  owners,
  owner_type,
  owner_orgs,
  owner_users,
  owners_with_company,
  owners_with_location,
  implements,
  implements_year_min,
  implements_year_max,
  implements_with_code,
  mentions,
  mentions_relevant,
  mentions_irrelevant,
  mentions_confidence_mean,
  mentions_year_min,
  mentions_year_max,
  contributors,
  contributor_owners,
  contributors_itmo,
  contributors_h_index_max,
  contributors_h_index_mean,
  contributors_works_max,
  contributors_works_mean,
  contributors_cited_max,
  authors,
  authors_itmo,
  authors_h_index_max,
  authors_h_index_mean,
  authors_works_max,
  authors_cited_max,
  papers,
  departments
ORDER BY stars_num DESC, repo
