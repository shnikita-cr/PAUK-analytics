MATCH ()-[ml:MENTIONS_LINK]->()
UNWIND keys(ml) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)-[ml:MENTIONS_LINK]->(dst)
RETURN
  labels(p) AS from_type,
  p.id AS from_id,
  labels(dst) AS to_type,
  dst.id AS to_id,
  ml.context AS context,
  ml.page_number AS page_number,
  ml.pdf_id AS pdf_id,
  ml.context_source AS context_source,
  ml.reference_label AS reference_label,
  ml.classification_status AS classification_status,
  ml.is_relevant AS is_relevant,
  ml.llm_confidence AS llm_confidence,
  ml.llm_reason AS llm_reason,
  ml.url_ambiguous AS url_ambiguous,
  ml.candidate_urls AS candidate_urls,
  ml.availability AS availability,
  ml.created_at AS created_at,
  ml.updated_at AS updated_at;
