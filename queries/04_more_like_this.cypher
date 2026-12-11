// queries/04_more_like_this.cypher
// More like this: vector SEARCH and graph traversal in one statement, with no
// embedding model. The query vector is the stored embedding of an anchor event ($eventId,
// e.g. the Seoul Museum of Art exhibition from 01_tonight). Filters run inside SEARCH,
// so LIMIT is applied after the free/date filter, not before.
WITH date($date) AS day
MATCH (a:Event {id: $eventId})
MATCH (e:Event)
  SEARCH e IN (VECTOR INDEX event_embedding FOR a.embedding
               WHERE e.free = true AND e.endDate >= day AND e.startDate <= day
               LIMIT 6) SCORE AS score
WITH e, score WHERE e.id <> $eventId
MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
MATCH (e)-[sf:SOURCED_FROM]->(s:Source)
RETURN e.id AS eventId, e.name AS eventName, e.nameKo AS event, e.kind AS kind, round(score, 3) AS score,
       v.name AS venueName, v.nameKo AS venue, d.name AS district, toString(e.endDate) AS until,
       s.url AS source, toString(sf.retrievedOn) AS retrievedOn
ORDER BY score DESC
LIMIT 5;
