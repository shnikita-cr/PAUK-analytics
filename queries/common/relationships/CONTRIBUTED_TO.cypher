MATCH (s)-[r:CONTRIBUTED_TO]->(t)
RETURN elementId(r) AS relationship_id, elementId(s) AS source_id, elementId(t) AS target_id, labels(s) AS source_labels, labels(t) AS target_labels, type(r) AS relationship_type, properties(r) AS properties
