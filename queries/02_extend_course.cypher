// Extend a course: what is on this week (2026-12-11 .. 2026-12-17) that fits the
// Sinchon walking course? No event this week sits next to its stops, so we follow
// SIMILAR_TO from events that were held next to the stops to similar events that
// are open this week. SIMILAR_TO was materialised at build time from vector
// search, so this runs without an embedding model.
MATCH (c:Course {id: 'sinchon-college-student'})-[st:HAS_STOP]->(p:Place)<-[n:NEAR]-(past:Event)
MATCH (past)-[s:SIMILAR_TO]->(now:Event)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
WHERE now.startDate <= date('2026-12-17') AND now.endDate >= date('2026-12-11')
MATCH (now)-[nsf:SOURCED_FROM]->(src:Source)
WITH c, now, v, d, src, nsf, s, past, p, st, n
ORDER BY s.score DESC, n.meters
WITH c, now, v, d, src, nsf, collect({score: s.score, past: past, place: p, stop: st.order, meters: n.meters})[0] AS best
RETURN c.id AS courseId, c.name AS course, best.stop AS stopOrder, best.place.id AS placeId,
       best.place.name AS stopPlace, best.meters AS pastMeters, best.past.id AS pastEventId,
       best.past.nameKo AS pastEvent, round(best.score, 3) AS similarity,
       now.id AS eventId, now.nameKo AS event, now.kind AS kind, now.free AS free,
       toString(now.startDate) AS startDate, toString(now.endDate) AS endDate,
       v.id AS venueId, v.nameKo AS venue, d.name AS district,
       src.id AS sourceId, src.url AS source, toString(nsf.retrievedOn) AS retrievedOn
ORDER BY similarity DESC
LIMIT 5;
