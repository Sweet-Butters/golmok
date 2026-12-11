// Recommendation policy: latest changed/unreachable receipts exclude events; original facts stay unchanged.
// queries/05_walk_chain.cypher
// Evening walk: from one event ($eventId), hop on foot through restaurants licensed 30+ years before $date
// to other events that are still on in the evening of $date. One leg = Event -NEAR-> Restaurant <-NEAR- Event,
// each walk <= $maxWalkMin minutes; 1 to 3 legs, found by a Cypher 25 quantified path pattern (variable length).
// "On in the evening" uses the same rule as 01_tonight: $date is within the event's dates, and the latest time
// its own schedule lists for that weekday (latestTimeByDay, Mon..Sun) is after 18:00, or "?" (listed, no time).
// Every node on the path carries its own receipts: the sources it is SOURCED_FROM, with the retrieval date and
// the fields, plus lastCheck: its latest re-check receipt (Verification) on or before $date, if any. Shortest chain per destination; ties are broken by the node ids on the path, so the CLI, MCP and
// the browser (WASM) return the same rows in the same order. In SQL this is a recursive CTE over an
// event-place-event table with a visited list, a depth bound and a schedule check on every step, then a join
// to sources for every hop.
WITH date($date) AS day
WITH day, COLLECT {
  MATCH (cv:Verification)-[:VERIFIES]->(fact:Event)
  WHERE cv.checkedOn <= day
  WITH fact, cv ORDER BY cv.checkedAt DESC, cv.id DESC
  WITH fact, collect(cv)[0] AS latest
  WHERE latest.outcome IN ['changed', 'unreachable']
  RETURN fact.id LIMIT 10000
} AS excluded
MATCH (start:Event {id: $eventId})
WHERE NOT start.id IN excluded
MATCH p = (start)
      ((a:Event)-[n1:NEAR]->(r:Restaurant)<-[n2:NEAR]-(b:Event)
         WHERE n1.walkMin <= $maxWalkMin AND n2.walkMin <= $maxWalkMin
           AND duration.between(r.licensedSince, day).years >= 30
           AND NOT b.id IN excluded
           AND b.startDate <= day AND day <= b.endDate
           AND split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] <> '-'
           AND (split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] = '?'
                OR split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] > '18:00')
           AND point.distance(a.location, b.location) > 150){1,3}
      (end:Event)
WHERE none(i IN range(0, size(b) - 1) WHERE b[i] = start OR b[i] IN b[i + 1..])
WITH day, end, p, reduce(m = 0, x IN relationships(p) | m + x.walkMin) AS total, [x IN nodes(p) | x.id] AS ids
ORDER BY length(p), total, ids
WITH day, end, collect(p)[0] AS p
RETURN end.id AS eventId, end.name AS eventName, end.nameKo AS event, end.schedule AS schedule,
       split(end.latestTimeByDay, ',')[day.dayOfWeek - 1] AS runsUntil,
       length(p) / 2 AS legs, reduce(m = 0, x IN relationships(p) | m + x.walkMin) AS walkMin,
       [x IN nodes(p) | x.id] AS nodeIds,
       [x IN relationships(p) | x.walkMin] AS legMinutes,
       [x IN nodes(p) | {id: x.id, label: labels(x)[0], name: x.name, nameKo: x.nameKo,
          receipts: COLLECT { MATCH (x)-[sf:SOURCED_FROM]->(s:Source)
                              RETURN {sourceId: s.id, url: s.url, publisher: s.publisher,
                                      retrievedOn: toString(sf.retrievedOn), fields: sf.fields}
                              ORDER BY s.id LIMIT 5 },
          lastCheck: COLLECT { MATCH (cv:Verification)-[:VERIFIES]->(x) WHERE cv.checkedOn <= day
                               RETURN {id: cv.id, outcome: cv.outcome, checkedAt: toString(cv.checkedAt),
                                       checker: cv.checker, note: cv.note, url: cv.url, fieldsChecked: cv.fieldsChecked}
                               ORDER BY cv.checkedAt DESC, cv.id DESC LIMIT 1 }}] AS hops
ORDER BY legs, walkMin, eventId
LIMIT 8;
