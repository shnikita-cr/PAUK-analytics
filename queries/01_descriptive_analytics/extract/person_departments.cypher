MATCH (p:Person)-[:BELONGS_TO]->(d:Department) RETURN p.id AS person_id, d.id AS department_id, coalesce(d.name_en, d.name_ru) AS department, d.name_en AS department_en, d.name_ru AS department_ru
