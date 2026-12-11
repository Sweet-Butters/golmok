// queries/02_extend_course.cypher
// Extend a course: events that are on during the week of 2026-12-11 (ongoing first,
// then starting by 2026-12-17) and fit one of the two walking courses.
// Route 1: the event's venue is in the same district as a course stop.
// Route 2: an event once held next to a stop is SIMILAR_TO an event on this week.
// SIMILAR_TO was materialised at build time from vector search, so no model is needed.
CALL () {
  MATCH (c:Course)-[:HAS_STOP]->(p:Place)-[:IN_AREA]->(a:Area)-[:PART_OF]->(d:District)
        <-[:IN_DISTRICT]-(v:Venue)<-[:HELD_AT]-(now:Event)
  WHERE now.startDate <= date('2026-12-17') AND now.endDate >= date('2026-12-11')
  RETURN 1 AS routeRank, 'same district as a stop' AS route, c, p, a, null AS past, null AS similarity, now, v, d
  LIMIT 500
  UNION ALL
  MATCH (c:Course)-[:HAS_STOP]->(p:Place)<-[:NEAR]-(past:Event)-[s:SIMILAR_TO]->(now:Event)
        -[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
  WHERE now.startDate <= date('2026-12-17') AND now.endDate >= date('2026-12-11')
  RETURN 2 AS routeRank, 'similar to an event once held next to a stop' AS route, c, p, null AS a, past,
         s.score AS similarity, now, v, d
  LIMIT 500
}
WITH routeRank, route, c, p, a, past, similarity, now, v, d,
     CASE WHEN now.startDate <= date('2026-12-11') THEN 'ongoing' ELSE 'upcoming' END AS status
ORDER BY routeRank, similarity DESC
WITH c, now, v, d, status, collect({rank: routeRank, route: route, p: p, a: a, past: past, sim: similarity})[0] AS best
MATCH (now)-[nsf:SOURCED_FROM]->(src:Source)
WITH c, now, v, d, status, best, src, nsf, best.p AS stop
MATCH (c)-[st:HAS_STOP]->(stop)
RETURN c.id AS courseId, c.name AS course, st.order AS stopOrder, stop.id AS placeId, stop.name AS stopPlace,
       stop.nameKo AS stopPlaceKo, best.route AS route, best.a.id AS areaId, best.past.id AS pastEventId,
       best.past.nameKo AS pastEvent, round(best.sim, 3) AS similarity, status,
       now.id AS eventId, now.name AS eventName, now.nameKo AS event, now.kind AS kind, now.free AS free,
       toString(now.startDate) AS startDate, toString(now.endDate) AS endDate,
       v.id AS venueId, v.nameKo AS venue, d.name AS district,
       src.id AS sourceId, src.url AS source, src.publisher AS publisher,
       toString(nsf.retrievedOn) AS retrievedOn, nsf.fields AS fields
ORDER BY best.rank, CASE status WHEN 'ongoing' THEN 0 ELSE 1 END, similarity DESC
LIMIT 6;
