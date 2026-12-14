MATCH ()-[r:AUTHORED]->()
UNWIND keys(r) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (a)-[r:AUTHORED]->(b)
RETURN
  labels(a) AS from_type,
  a.id AS from_id,
  labels(b) AS to_type,
  b.id AS to_id,
  r.position AS position,
  r.affiliation AS affiliation,
  r.affiliation_source AS affiliation_source,
  r.is_corresponding AS is_corresponding,
  r.institution_rors AS institution_rors,
  r.institution_source_person_id AS institution_source_person_id,
  r.institution_source_id AS institution_source_id,
  r.created_at AS created_at,
  r.updated_at AS updated_at;
