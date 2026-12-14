MATCH ()-[r:MENTIONS_LINK]->()
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (a)-[r:MENTIONS_LINK]->(b)
RETURN
  labels(a) AS from_type,
  a.id AS from_id,
  labels(b) AS to_type,
  b.id AS to_id,
  r.context AS context,
  r.page_number AS page_number,
  r.pdf_id AS pdf_id,
  r.context_source AS context_source,
  r.reference_label AS reference_label,
  r.classification_status AS classification_status,
  r.is_relevant AS is_relevant,
  r.llm_confidence AS llm_confidence,
  r.llm_reason AS llm_reason,
  r.url_ambiguous AS url_ambiguous,
  r.candidate_urls AS candidate_urls,
  r.availability AS availability,
  r.created_at AS created_at,
  r.updated_at AS updated_at;
