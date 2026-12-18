MATCH (n:GitHubProfile)
RETURN elementId(n) AS node_id, labels(n) AS labels, properties(n) AS properties
