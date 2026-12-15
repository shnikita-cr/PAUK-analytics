MATCH ()-[e:IS_VERSION]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)-[e:IS_VERSION]->(p2:Publication)
RETURN
  labels(p) AS from_type,
  p.id AS from_id,
  labels(p2) AS to_type,
  p2.id AS to_id,
  e.bucket AS bucket,
  e.mergeable AS mergeable,
  e.status AS status,
  e.title_sim AS title_sim,
  e.llm_verdict AS llm_verdict,
  e.llm_reason AS llm_reason,
  e.confirmation_source AS confirmation_source,
  e.confirmation_policy AS confirmation_policy,
  e.created_at AS created_at,
  e.updated_at AS updated_at;
