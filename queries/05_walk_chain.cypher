// queries/05_walk_chain.cypher
// Evening walk: from one event ($eventId), hop on foot through decades-old restaurants to other events that
// are on the evening of $date. One leg = Event -NEAR-> Restaurant <-NEAR- Event, each walk <= $maxWalkMin
// minutes; 1 to 3 legs, found by a Cypher 25 quantified path pattern (variable length). Every node on the
// path carries its own receipts: the sources it is SOURCED_FROM, with the retrieval date and the fields.
// Shortest chain per destination. In SQL this is a recursive CTE over an event-place-event table with a
// visited list, a depth bound and a weekday check on every step, then a join to sources for every hop.
WITH date($date) AS day
MATCH (start:Event {id: $eventId})
MATCH p = (start)
      ((a:Event)-[n1:NEAR]->(r:Restaurant)<-[n2:NEAR]-(b:Event)
         WHERE n1.walkMin <= $maxWalkMin AND n2.walkMin <= $maxWalkMin
           AND duration.between(r.licensedSince, day).years >= 30
           AND b.startDate <= day AND day <= b.endDate
           AND split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] <> '-'
           AND point.distance(a.location, b.location) > 150){1,3}
      (end:Event)
WHERE none(i IN range(0, size(b) - 1) WHERE b[i] = start OR b[i] IN b[i + 1..])
WITH day, end, p ORDER BY length(p), reduce(m = 0, x IN relationships(p) | m + x.walkMin)
WITH day, end, collect(p)[0] AS p
RETURN end.id AS eventId, end.name AS eventName, end.nameKo AS event, end.schedule AS schedule,
       length(p) / 2 AS legs, reduce(m = 0, x IN relationships(p) | m + x.walkMin) AS walkMin,
       [x IN nodes(p) | x.id] AS nodeIds,
       [x IN relationships(p) | x.walkMin] AS legMinutes,
       [x IN nodes(p) | {id: x.id, label: labels(x)[0], name: x.name, nameKo: x.nameKo,
          receipts: COLLECT { MATCH (x)-[sf:SOURCED_FROM]->(s:Source)
                              RETURN {sourceId: s.id, url: s.url, publisher: s.publisher,
                                      retrievedOn: toString(sf.retrievedOn), fields: sf.fields} LIMIT 5 }}] AS hops
ORDER BY legs, walkMin
LIMIT 8;
