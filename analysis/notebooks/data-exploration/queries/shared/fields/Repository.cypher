MATCH (r:Repository)
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (r:Repository)
RETURN
  r.id AS id,
  r.name AS name,
  r.url AS url,
  r.github_id AS github_id,
  r.cited_urls AS cited_urls,
  r.description AS description,
  r.access_date AS access_date,
  r.has_readme AS has_readme,
  r.stars_num AS stars_num,
  r.last_updated AS last_updated,
  r.license AS license,
  r.topics AS topics,
  r.language AS language,
  r.forks_num AS forks_num,
  r.archived AS archived,
  r.is_fork AS is_fork,
  r.contributors AS contributors,
  r.merged_ids AS merged_ids,
  r.created_at AS created_at,
  r.updated_at AS updated_at;
