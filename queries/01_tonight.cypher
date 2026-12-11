// Recommendation policy: latest changed/unreachable receipts exclude events; original facts stay unchanged.
// queries/01_tonight.cypher
// Tonight: free events on the evening of $date (e.g. "2026-12-11"), checked against each event's own
// weekly schedule, plus the nearest restaurants licensed 30+ years before $date within a 10-minute walk,
// with the source of every fact. At most 2 restaurants per event, so each answer is a different pairing
// and events stay distinct. Data: Seoul Open Data event listing retrieved 2026-11-04 (a snapshot).
// latestTimeByDay = latest time the schedule lists per weekday (Mon..Sun), "-" not listed/closed, "?" no time.
// eventCheck: the latest re-check receipt of the event on or before $date (a Verification written by
// `python -m golmok recheck` or the verifier agent), or [] when it was never re-checked.
WITH date($date) AS day
WITH day, COLLECT {
  MATCH (cv:Verification)-[:VERIFIES]->(fact:Event)
  WHERE cv.checkedOn <= day
  WITH fact, cv ORDER BY cv.checkedAt DESC, cv.id DESC
  WITH fact, collect(cv)[0] AS latest
  WHERE latest.outcome IN ['changed', 'unreachable']
  RETURN fact.id LIMIT 10000
} AS excluded
MATCH (k:Kind)<-[:OF_KIND]-(e:Event)-[:HELD_AT]->(v:Venue)
WHERE NOT e.id IN excluded AND e.free AND e.startDate <= day AND day <= e.endDate
WITH day, k, e, v, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime
WHERE lastTime <> '-' AND (lastTime = '?' OR lastTime > '18:00')
MATCH (e)-[n:NEAR]->(p:Restaurant)
WHERE n.walkMin <= 10 AND duration.between(p.licensedSince, day).years >= 30
WITH day, k, e, v, lastTime, n, p ORDER BY n.meters
WITH day, k, e, v, lastTime, collect({n: n, p: p})[0..2] AS nearest
WITH day, k, e, v, lastTime, nearest, nearest[0].n.meters AS closest
UNWIND nearest AS x
WITH day, k, e, v, lastTime, closest, x.n AS n, x.p AS p
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
MATCH (p)-[psf:SOURCED_FROM]->(ps:Source)
WHERE psf.fields CONTAINS 'license_date'
RETURN e.id AS eventId, e.name AS eventName, e.nameKo AS event, k.name AS kind,
       e.schedule AS schedule, lastTime AS runsUntil,
       v.id AS venueId, v.name AS venueName, v.nameKo AS venue,
       p.id AS placeId, p.name AS restaurant, p.nameKo AS restaurantKo, p.nameEnSource AS restaurantNameSource,
       duration.between(p.licensedSince, day).years AS years,
       toString(p.licensedSince) AS licensedSince, n.meters AS meters, n.walkMin AS walkMin,
       es.id AS eventSourceId, es.url AS eventSource, es.publisher AS eventPublisher,
       toString(esf.retrievedOn) AS eventRetrievedOn, esf.fields AS eventFields,
       ps.id AS placeSourceId, ps.url AS placeSource, ps.publisher AS placePublisher,
       toString(psf.retrievedOn) AS placeRetrievedOn, psf.fields AS placeFields,
       COLLECT { MATCH (cv:Verification)-[:VERIFIES]->(e) WHERE cv.checkedOn <= day
                 RETURN {id: cv.id, outcome: cv.outcome, checkedAt: toString(cv.checkedAt), checker: cv.checker,
                         httpStatus: cv.httpStatus, note: cv.note, url: cv.url, fieldsChecked: cv.fieldsChecked}
                 ORDER BY cv.checkedAt DESC, cv.id DESC LIMIT 1 } AS eventCheck
ORDER BY closest, eventId, meters
LIMIT 10;
