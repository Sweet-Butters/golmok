# Using the golmok MCP server (notes for AI agents)

`data/golmok.rl` is a Relate graph of Seoul events, long-running restaurants, attractions, and the public record
behind each fact. The `golmok` MCP server (`.mcp.json`) serves it read-only with `--safe`.

1. Call `get_schema` first. Labels: Event, Venue, District, Kind, Place (also `:Restaurant` / `:Attraction`), Area,
   Heritage, Course, Source. Relationships: HELD_AT, IN_DISTRICT, OF_KIND, NEAR {meters, walkMin}, IN_AREA,
   PART_OF, HAS_HERITAGE, HAS_STOP {order}, SOURCED_FROM {retrievedOn, fields}, SIMILAR_TO {score}.
2. `--safe` refuses any `MATCH … RETURN` without `LIMIT` or an aggregate, even from a known node. Always add `LIMIT`.
3. The data is a snapshot. Use `date('2026-12-11')` as today, never `date()`. An event is on when
   `e.startDate <= day AND day <= e.endDate`. `NEAR` holds straight-line metres and a rough `walkMin`.
4. There is no embedding model behind MCP. For "something like X", follow `SIMILAR_TO`, or run vector `SEARCH` with
   a stored embedding: `MATCH (a:Event {id: '…'}) MATCH (e:Event) SEARCH e IN (VECTOR INDEX event_embedding FOR
   a.embedding WHERE e.endDate >= date('2026-12-11') LIMIT 5) SCORE AS score RETURN …`.
   Full-text: `CALL db.index.fulltext.queryNodes('event_text', 'exhibition') YIELD node, score RETURN … LIMIT 10`.
5. **Only state facts you can reach through `SOURCED_FROM`.** For every fact you give, cite `Source.url` and the
   `retrievedOn` date of that `SOURCED_FROM`; `SOURCED_FROM.fields` lists which facts that source supplied.
6. **If a fact is not in the graph (opening hours, menu, prices, reservations, English menus), say it is unknown**
   and give the official URL to check: `Event.officialUrl` for events, the `Source.url` of the place otherwise.
   Do not fill gaps from memory.
7. Event titles are Korean (`nameKo`); `name` is an English label ("<kind> at <venue>"). Give both, plus the English
   `kind`. Restaurants have `name` (English or romanized), `nameKo`, `licensedSince`, `yearsInBusiness`.
