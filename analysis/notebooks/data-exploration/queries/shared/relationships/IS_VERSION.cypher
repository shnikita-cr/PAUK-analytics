MATCH ()-[r:IS_VERSION]->()
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (a)-[r:IS_VERSION]->(b)
RETURN
  labels(a) AS from_type,
  a.id AS from_id,
  labels(b) AS to_type,
  b.id AS to_id,
  r.bucket AS bucket,
  r.mergeable AS mergeable,
  r.status AS status,
  r.title_sim AS title_sim,
  r.llm_verdict AS llm_verdict,
  r.llm_reason AS llm_reason,
  r.confirmation_source AS confirmation_source,
  r.confirmation_policy AS confirmation_policy,
  r.created_at AS created_at,
  r.updated_at AS updated_at;
