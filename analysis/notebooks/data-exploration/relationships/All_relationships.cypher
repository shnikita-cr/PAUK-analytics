CALL db.schema.relTypeProperties()
YIELD relType, propertyName, propertyTypes, mandatory
RETURN
  // db.schema reports a quoted type, the query files are named without the quotes.
  replace(replace(relType, ':`', ''), '`', '') AS relationship,
  propertyName AS field,
  propertyTypes AS types,
  mandatory AS is_required
ORDER BY relationship, field
