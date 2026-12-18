MATCH (d:Department) RETURN d.id AS id, coalesce(d.name_en, d.name_ru) AS name, d.name_en AS name_en, d.name_ru AS name_ru
