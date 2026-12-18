MATCH (p:Publication)
UNWIND keys(p) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (p:Publication)
RETURN
  p.id AS id,
  p.title AS title,
  p.type AS type,
  p.fields AS fields,
  p.journal AS journal,
  p.venue_type AS venue_type,
  p.doi AS doi,
  p.publication_date AS publication_date,
  p.year AS year,
  p.has_code AS has_code,
  p.code_url AS code_url,
  p.funding AS funding,
  p.openalex_url AS openalex_url,
  p.pdf_urls AS pdf_urls,
  p.abstract AS abstract,
  p.abstract_provenance AS abstract_provenance,
  p.full_text AS full_text,
  p.versions AS versions,
  p.merged_ids AS merged_ids,
  p.schema_version AS schema_version,
  p.identifiers AS identifiers,
  p.source_records AS source_records,
  p.sources AS sources,
  p.source_keys AS source_keys,
  p.created_at AS created_at,
  p.updated_at AS updated_at;
