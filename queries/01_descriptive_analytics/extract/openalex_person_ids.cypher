MATCH (p:Person) WHERE p.openalex_id IS NOT NULL RETURN p.id AS person_id, p.openalex_id AS openalex_id
