MATCH ()-[e:AUTHORED]->()
UNWIND keys(e) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (pe:Person)-[e:AUTHORED]->(p:Publication)
RETURN
  labels(pe) AS from_type,
  pe.id AS from_id,
  labels(p) AS to_type,
  p.id AS to_id,
  e.position AS position,
  e.affiliation AS affiliation,
  e.affiliation_source AS affiliation_source,
  e.is_corresponding AS is_corresponding,
  e.institution_rors AS institution_rors,
  e.institution_source_person_id AS institution_source_person_id,
  e.institution_source_id AS institution_source_id,
  e.created_at AS created_at,
  e.updated_at AS updated_at;
