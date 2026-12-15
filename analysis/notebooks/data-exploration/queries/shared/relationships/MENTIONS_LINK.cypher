MATCH ()-[e:MENTIONS_LINK]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)-[e:MENTIONS_LINK]->(dst)
RETURN
  labels(p) AS from_type,
  p.id AS from_id,
  labels(dst) AS to_type,
  dst.id AS to_id,
  e.context AS context,
  e.page_number AS page_number,
  e.pdf_id AS pdf_id,
  e.context_source AS context_source,
  e.reference_label AS reference_label,
  e.classification_status AS classification_status,
  e.is_relevant AS is_relevant,
  e.llm_confidence AS llm_confidence,
  e.llm_reason AS llm_reason,
  e.url_ambiguous AS url_ambiguous,
  e.candidate_urls AS candidate_urls,
  e.availability AS availability,
  e.created_at AS created_at,
  e.updated_at AS updated_at;
