# Graph sandbox

Stage 07.5 is an interactive, read-only view of the local Neo4j dump. It answers
search, node, neighbor and path queries from memory, serves a Sigma.js page and
writes nothing back. Confirmed relations appear by default; MENTIONS_LINK edges
stay hidden until the classifier marks them relevant and the page asks for
candidates.

```bash
uv run python analysis/07_5_graph_visualization/run.py               # check inputs, write the manifest
uv run python analysis/07_5_graph_visualization/test_graph_service.py
uv run python analysis/07_5_graph_visualization/server.py            # http://127.0.0.1:8765
```

The server binds to the loopback address; the page loads Sigma.js and Graphology
from the `esm.sh` CDN. Search needs at least two characters. Paths are
undirected, span at most five edges and stop at a step budget, so a hub node
returns a short list instead of the whole network. A short or empty list reflects
that budget and does not mean the dump lacks the relation.
