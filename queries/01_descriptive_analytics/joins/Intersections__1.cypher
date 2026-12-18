// How the `contributors` property compares with the CONTRIBUTED_TO edges.
MATCH (r:Repository)
OPTIONAL MATCH (pe:Person)-[:CONTRIBUTED_TO]->(r)
WITH r, count(DISTINCT pe) AS edge_contributors
RETURN
  coalesce(r.name, r.url) AS repo,
  size(coalesce(r.contributors, [])) AS property_contributors,
  edge_contributors,
  size(coalesce(r.contributors, [])) - edge_contributors AS difference
ORDER BY abs(size(coalesce(r.contributors, [])) - edge_contributors) DESC, repo
