MATCH (n:Publication)
UNWIND keys(n) AS key
RETURN key, count(*) AS count
ORDER BY count DESC;

MATCH (n:Publication)
RETURN
  n.id AS id,
  n.title AS title,
  n.type AS type,
  n.fields AS fields,
  n.journal AS journal,
  n.venue_type AS venue_type,
  n.doi AS doi,
  n.publication_date AS publication_date,
  n.year AS year,
  n.has_code AS has_code,
  n.code_url AS code_url,
  n.funding AS funding,
  n.openalex_url AS openalex_url,
  n.pdf_urls AS pdf_urls,
  n.abstract AS abstract,
  n.abstract_provenance AS abstract_provenance,
  n.full_text AS full_text,
  n.versions AS versions,
  n.merged_ids AS merged_ids,
  n.schema_version AS schema_version,
  n.identifiers AS identifiers,
  n.source_records AS source_records,
  n.sources AS sources,
  n.source_keys AS source_keys,
  n.created_at AS created_at,
  n.updated_at AS updated_at;
