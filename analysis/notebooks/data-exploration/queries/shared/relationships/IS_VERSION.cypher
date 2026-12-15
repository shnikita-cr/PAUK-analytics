MATCH ()-[iv:IS_VERSION]->()
UNWIND keys(iv) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)-[iv:IS_VERSION]->(p2:Publication)
RETURN
  labels(p) AS from_type,
  p.id AS from_id,
  labels(p2) AS to_type,
  p2.id AS to_id,
  iv.bucket AS bucket,
  iv.mergeable AS mergeable,
  iv.status AS status,
  iv.title_sim AS title_sim,
  iv.llm_verdict AS llm_verdict,
  iv.llm_reason AS llm_reason,
  iv.confirmation_source AS confirmation_source,
  iv.confirmation_policy AS confirmation_policy,
  iv.created_at AS created_at,
  iv.updated_at AS updated_at;
