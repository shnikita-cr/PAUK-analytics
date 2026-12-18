MATCH (d:Department)
RETURN
  d.id AS id,
  EXISTS { (d)<-[:BELONGS_TO]-(pe:Person) WHERE pe.is_itmo } AS is_itmo,
  COUNT { (d)<-[:BELONGS_TO]-(:Person) } AS people_count,
  COUNT { (d)<-[:BELONGS_TO]-(pe:Person) WHERE pe.is_itmo } AS itmo_people_count,
  d.name_en AS name_en,
  d.name_ru AS name_ru,
  d.name_variants AS name_variants,
  d.context_aliases AS context_aliases,
  d.kind AS kind,
  d.parent_id AS parent_id,
  d.organization_id AS organization_id,
  d.created_at AS created_at,
  d.updated_at AS updated_at
