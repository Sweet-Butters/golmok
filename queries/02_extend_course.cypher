// Recommendation policy: latest changed/unreachable receipts exclude events; original facts stay unchanged.
// queries/02_extend_course.cypher
// Extend a course: events on between $date and $until whose venue is within a real walk of a stop on
// one of the two walking courses: point.distance(stop, venue) <= 1,200 m (about 17 minutes on foot).
// Sharing a district is not enough. Ongoing events first, then the nearest stop.
WITH date($date) AS day, date($until) AS until
WITH day, until, COLLECT {
  MATCH (cv:Verification)-[:VERIFIES]->(fact:Event)
  WHERE cv.checkedOn <= day
  WITH fact, cv ORDER BY cv.checkedAt DESC, cv.id DESC
  WITH fact, collect(cv)[0] AS latest
  WHERE latest.outcome IN ['changed', 'unreachable']
  RETURN fact.id LIMIT 10000
} AS excluded
MATCH (c:Course)-[st:HAS_STOP]->(stop:Place)
WHERE stop.location IS NOT NULL
MATCH (now:Event)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
WHERE NOT now.id IN excluded AND now.startDate <= until AND now.endDate >= day AND v.location IS NOT NULL
WITH day, c, st, stop, now, v, d, toInteger(round(point.distance(stop.location, v.location))) AS meters
WHERE meters <= 1200
WITH day, c, now, v, d, st, stop, meters ORDER BY meters
WITH day, c, now, v, d, collect({st: st, stop: stop, meters: meters})[0] AS best
WITH day, c, now, v, d, best.st AS st, best.stop AS stop, best.meters AS meters,
     CASE WHEN now.startDate <= day THEN 'ongoing' ELSE 'upcoming' END AS status
MATCH (now)-[nsf:SOURCED_FROM]->(src:Source)
RETURN c.id AS courseId, c.name AS course, st.order AS stopOrder, stop.id AS placeId, stop.name AS stopPlace,
       stop.nameKo AS stopPlaceKo, meters, toInteger(ceil(meters / 70.0)) AS walkMin, status,
       now.id AS eventId, now.name AS eventName, now.nameKo AS event, now.kind AS kind, now.free AS free,
       now.schedule AS schedule, toString(now.startDate) AS startDate, toString(now.endDate) AS endDate,
       v.id AS venueId, v.name AS venueName, v.nameKo AS venue, d.name AS district,
       src.id AS sourceId, src.url AS source, src.publisher AS publisher,
       toString(nsf.retrievedOn) AS retrievedOn, nsf.fields AS fields,
       COLLECT { MATCH (cv:Verification)-[:VERIFIES]->(now) WHERE cv.checkedOn <= day
                 RETURN {id: cv.id, outcome: cv.outcome, checkedAt: toString(cv.checkedAt), checker: cv.checker,
                         note: cv.note, url: cv.url, fieldsChecked: cv.fieldsChecked}
                 ORDER BY cv.checkedAt DESC, cv.id DESC LIMIT 1 } AS eventCheck
ORDER BY CASE status WHEN 'ongoing' THEN 0 ELSE 1 END, meters, courseId, eventId
LIMIT 8;
