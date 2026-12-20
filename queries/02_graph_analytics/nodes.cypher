MATCH (n)
RETURN elementId(n) AS node_id, labels(n) AS labels,
       {id: n.id, name_en: n.name_en, name_ru: n.name_ru, name: n.name,
        title: n.title, is_itmo: n.is_itmo, github: n.github, login: n.login,
        type: n.type, year: n.year, publication_date: n.publication_date,
        fields: n.fields, organization_id: n.organization_id,
        ror_id: n.ror_id, stars_num: n.stars_num, forks_num: n.forks_num} AS properties
