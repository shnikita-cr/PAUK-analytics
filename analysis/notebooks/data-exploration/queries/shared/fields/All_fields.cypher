CALL db.schema.nodeTypeProperties()
YIELD nodeType, propertyName, propertyTypes, mandatory
RETURN
  // db.schema reports a quoted label, the query files are named without the quotes.
  replace(replace(nodeType, ':`', ''), '`', '') AS label,
  propertyName AS field,
  propertyTypes AS types,
  mandatory AS is_required
ORDER BY label, field
