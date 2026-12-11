// queries/04_more_like_this.cypher
// More like this: vector SEARCH and graph traversal in one statement, with no
// embedding model. The query vector is the stored embedding of an anchor event
// (the Seoul Museum of Art exhibition from 01_tonight). Filters run inside SEARCH,
// so LIMIT is applied after the free/date filter, not before.
MATCH (a:Event {id: 'seoul-159756'})
MATCH (e:Event)
  SEARCH e IN (VECTOR INDEX event_embedding FOR a.embedding
               WHERE e.free = true AND e.endDate >= date('2026-12-11') AND e.startDate <= date('2026-12-11')
               LIMIT 6) SCORE AS score
WITH e, score WHERE e.id <> 'seoul-159756'
MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
MATCH (e)-[sf:SOURCED_FROM]->(s:Source)
RETURN e.id AS eventId, e.nameKo AS event, e.kind AS kind, round(score, 3) AS score,
       v.nameKo AS venue, d.name AS district, toString(e.endDate) AS until,
       s.url AS source, toString(sf.retrievedOn) AS retrievedOn
ORDER BY score DESC
LIMIT 5;
