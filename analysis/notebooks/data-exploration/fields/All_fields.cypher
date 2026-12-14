CALL db.schema.nodeTypeProperties()
YIELD nodeType, propertyName, propertyTypes, mandatory
RETURN
  nodeType AS label,
  propertyName AS field,
  propertyTypes AS types,
  mandatory AS is_required
ORDER BY label, field
