MATCH (r:Repository)
WHERE r.language IS NOT NULL
RETURN
  r.language AS language,
  count(*) AS repositories,
  sum(r.forks_num) AS github_forks,
  max(r.stars_num) AS max_stars,
  sum(CASE WHEN r.archived THEN 1 ELSE 0 END) AS archived
ORDER BY repositories DESC
