CALL db.schema.relTypeProperties()
YIELD relType, propertyName, propertyTypes, mandatory
RETURN
  relType AS relationship,
  propertyName AS field,
  propertyTypes AS types,
  mandatory AS is_required
ORDER BY relationship, field
