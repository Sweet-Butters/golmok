# Golmok — notes for AI agents

This repo ships a Relate graph, `data/golmok.rl`, and a read-only MCP server for it (`.mcp.json`, server name `golmok`).

When you answer questions about Seoul events, restaurants or sources through the `golmok` MCP server:

- Call `get_schema` first. Labels: Event, Venue, District, Kind, Place (also Restaurant/Attraction), Area, Heritage, Course, Source.
  Relationships: HELD_AT, IN_DISTRICT, OF_KIND, NEAR {meters, walkMin}, IN_AREA, PART_OF, HAS_HERITAGE, HAS_STOP {order},
  SOURCED_FROM {retrievedOn, fields}, SIMILAR_TO {score}.
- The server runs with `--safe`: **every `MATCH … RETURN` needs a `LIMIT` or an aggregate**, even when it starts from a known node.
- The data is a snapshot. Use `date('2026-12-11')` as "today", not `date()`. An event is on when `startDate <= day <= endDate`.
- There is no embedding model behind MCP. For "similar" questions follow `SIMILAR_TO`, or run vector `SEARCH` with a stored
  embedding as the query (`SEARCH e IN (VECTOR INDEX event_embedding FOR a.embedding WHERE … LIMIT 5) SCORE AS score`).
  Full-text indexes: `event_text`, `place_text` (`CALL db.index.fulltext.queryNodes('event_text', 'exhibition') YIELD node, score`).
- Cite sources: follow `SOURCED_FROM` and give `Source.url` with `retrievedOn`.
- Event names are Korean (`nameKo`); `name` is an English label. Restaurants have `yearsInBusiness` and `licensedSince`.
