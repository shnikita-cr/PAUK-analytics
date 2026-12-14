MATCH (n:Repository)
UNWIND keys(n) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (n:Repository)
RETURN
  n.id AS id,
  n.name AS name,
  n.url AS url,
  n.github_id AS github_id,
  n.cited_urls AS cited_urls,
  n.description AS description,
  n.access_date AS access_date,
  n.has_readme AS has_readme,
  n.stars_num AS stars_num,
  n.last_updated AS last_updated,
  n.license AS license,
  n.topics AS topics,
  n.language AS language,
  n.forks_num AS forks_num,
  n.archived AS archived,
  n.is_fork AS is_fork,
  n.contributors AS contributors,
  n.merged_ids AS merged_ids,
  n.created_at AS created_at,
  n.updated_at AS updated_at;
