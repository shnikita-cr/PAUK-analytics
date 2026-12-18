MATCH (gp:GitHubProfile)
UNWIND keys(gp) AS key
RETURN key, count(*) AS count
ORDER BY count DESC
