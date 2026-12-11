// queries/01_tonight.cypher
// Tonight (2026-12-11): free traditional music or exhibitions, plus a restaurant
// licensed 30+ years ago within a 7-minute walk, with the source of every fact.
// Runs without an embedding model: the entry point is the Kind node.
MATCH (k:Kind)<-[:OF_KIND]-(e:Event)-[:HELD_AT]->(v:Venue)
WHERE k.name IN ['Korean traditional music', 'exhibition']
  AND e.free AND e.startDate <= date('2026-12-11') AND e.endDate >= date('2026-12-11')
MATCH (e)-[n:NEAR]->(p:Restaurant)
WHERE p.yearsInBusiness >= 30 AND n.walkMin <= 7
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
MATCH (p)-[psf:SOURCED_FROM]->(ps:Source)
WHERE psf.fields CONTAINS 'license_date'
RETURN e.id AS eventId, e.name AS eventName, e.nameKo AS event, k.name AS kind,
       v.id AS venueId, v.name AS venueName, v.nameKo AS venue,
       p.id AS placeId, p.name AS restaurant, p.nameKo AS restaurantKo, p.yearsInBusiness AS years,
       toString(p.licensedSince) AS licensedSince, n.meters AS meters, n.walkMin AS walkMin,
       es.id AS eventSourceId, es.url AS eventSource, es.publisher AS eventPublisher,
       toString(esf.retrievedOn) AS eventRetrievedOn, esf.fields AS eventFields,
       ps.id AS placeSourceId, ps.url AS placeSource, ps.publisher AS placePublisher,
       toString(psf.retrievedOn) AS placeRetrievedOn, psf.fields AS placeFields
ORDER BY walkMin, years DESC
LIMIT 10;
