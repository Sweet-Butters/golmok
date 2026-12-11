// queries/06_keyword.cypher
// Keyword entry: find events by a word in Korean or English ($keyword, e.g. "축제" or "lantern") through the
// full-text index event_text (titles, English titles, kind, venue, schedule), keep the ones on during $date,
// then walk to the nearest restaurant licensed 30+ years earlier within 10 minutes, if any.
WITH date($date) AS day
MATCH (e:Event)
  SEARCH e IN (FULLTEXT INDEX event_text FOR $keyword LIMIT 50) SCORE AS score
WITH day, e, score WHERE e.startDate <= day AND day <= e.endDate
MATCH (e)-[:HELD_AT]->(v:Venue)
MATCH (e)-[sf:SOURCED_FROM]->(s:Source)
OPTIONAL CALL (e, day) {
  MATCH (e)-[n:NEAR]->(p:Restaurant)
  WHERE n.walkMin <= 10 AND duration.between(p.licensedSince, day).years >= 30
  RETURN p, n ORDER BY n.meters LIMIT 1
}
RETURN e.id AS eventId, e.name AS eventName, e.nameKo AS event, e.kind AS kind, round(score, 3) AS score,
       e.schedule AS schedule, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS runsUntil,
       v.name AS venueName, v.nameKo AS venue, p.name AS restaurant, p.nameKo AS restaurantKo,
       toString(p.licensedSince) AS licensedSince, n.walkMin AS walkMin,
       s.url AS source, toString(sf.retrievedOn) AS retrievedOn
ORDER BY score DESC
LIMIT 10;
