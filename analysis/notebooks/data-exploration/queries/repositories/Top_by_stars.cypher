MATCH (r:Repository)
WHERE r.stars_num IS NOT NULL
RETURN
  r.name AS name,
  r.stars_num AS stars,
  r.forks_num AS github_forks,
  r.language AS language,
  r.license AS license
ORDER BY stars DESC, name
