MATCH (r:Repository)-[:OWNED_BY]->(o:GitHubProfile)
RETURN
  o.login AS owner,
  count(*) AS repositories,
  sum(r.stars_num) AS stars,
  sum(r.forks_num) AS github_forks
ORDER BY repositories DESC, stars DESC
