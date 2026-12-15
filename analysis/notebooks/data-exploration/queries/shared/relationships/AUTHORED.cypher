MATCH ()-[au:AUTHORED]->()
UNWIND keys(au) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (pe:Person)-[au:AUTHORED]->(p:Publication)
RETURN
  labels(pe) AS from_type,
  pe.id AS from_id,
  labels(p) AS to_type,
  p.id AS to_id,
  au.position AS position,
  au.affiliation AS affiliation,
  au.affiliation_source AS affiliation_source,
  au.is_corresponding AS is_corresponding,
  au.institution_rors AS institution_rors,
  au.institution_source_person_id AS institution_source_person_id,
  au.institution_source_id AS institution_source_id,
  au.created_at AS created_at,
  au.updated_at AS updated_at;
