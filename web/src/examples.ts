// Example queries for "Try your own Cypher". Pure data: no DOM, so they can be tested in Node.
// All take $date (the demo date is a parameter, not "today").

export interface Example {
  id: string;
  label: string;
  hint: string;
  query: string;
  /** only offered when the store has vector indexes */
  needsVectors?: boolean;
  /** Cypher parameters bound with the query ($date always comes from the date input) */
  params?: Record<string, unknown>;
}

export const EXAMPLES: Example[] = [
  {
    id: "walk_between",
    label: "Walk A → B (shortest)",
    hint: "SHORTEST path over NEAR walks: from one old restaurant to another, only through events that are on the evening of $date, each walk 10 minutes or less, with the receipts of every stop",
    params: { from: "cheongsongok-namdaemun", to: "nampo-myeonok-euljiro" },
    query: `// Shortest walk between two decades-old restaurants ($from → $to), stepping only through
// events that are on that evening ($date, by their own weekly schedule) and walks of 10 min or less.
// Cypher 25 SHORTEST + quantified path pattern: the per-hop rule sits inside the pattern.
// Try other ids, e.g. $to = 'myeongdonggyoja-myeongdong' or 'hadongkwan-myeongdong'.
WITH date($date) AS day
WITH day, COLLECT {
  MATCH (cv:Verification)-[:VERIFIES]->(fact:Event)
  WHERE cv.checkedOn <= day
  WITH fact, cv ORDER BY cv.checkedAt DESC, cv.id DESC
  WITH fact, collect(cv)[0] AS latest
  WHERE latest.outcome IN ['changed', 'unreachable']
  RETURN fact.id LIMIT 10000
} AS excluded
MATCH p = SHORTEST 1 (a:Place {id: $from})
      ((x)-[n:NEAR]-(y) WHERE n.walkMin <= 10
         AND (y:Place OR (y.startDate <= day AND day <= y.endDate
                          AND NOT y.id IN excluded
                          AND split(y.latestTimeByDay, ',')[day.dayOfWeek - 1] <> '-'
                          AND (split(y.latestTimeByDay, ',')[day.dayOfWeek - 1] = '?'
                               OR split(y.latestTimeByDay, ',')[day.dayOfWeek - 1] > '18:00')))){1,4}
      (b:Place {id: $to})
RETURN p, [x IN nodes(p) | x.name] AS stops,
       [r IN relationships(p) | r.walkMin] AS legMinutes,
       reduce(m = 0, r IN relationships(p) | m + r.walkMin) AS walkMin,
       [x IN nodes(p) | COLLECT { MATCH (x)-[sf:SOURCED_FROM]->(s:Source)
                                  RETURN s.publisher + ' · ' + toString(sf.retrievedOn) }] AS receipts,
       [x IN nodes(p) | COLLECT { MATCH (v:Verification)-[:VERIFIES]->(x) WHERE v.checkedOn <= day
          RETURN {outcome: v.outcome, checkedAt: toString(v.checkedAt), fieldsChecked: v.fieldsChecked}
          ORDER BY v.checkedAt DESC, v.id DESC LIMIT 1 }] AS latestChecks`,
  },
  {
    id: "keyword",
    label: "Full-text keyword",
    hint: "queries/06_keyword.cypher: full-text index event_text (titles, English titles, kind, venue, schedule), then the nearest old restaurant",
    params: { keyword: "축제" },
    query: `// queries/06_keyword.cypher
// Keyword entry: find events by a word in Korean or English ($keyword, e.g. "축제" or "lantern") through the
// full-text index event_text (titles, English titles, kind, venue, schedule), keep the ones on during $date,
// then walk to the nearest restaurant licensed 30+ years earlier within 10 minutes, if any.
// $keyword = "축제" (festival). To try another word, replace $keyword with a string, e.g. 'lantern'.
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
LIMIT 10;`,
  },
  {
    id: "near",
    label: "What's near X?",
    hint: "events within walking distance of a restaurant, with the source of each event",
    query: `// What's near X? Change the name (e.g. 'Nampo', 'Andongjang').
// NEAR carries the walk (meters, minutes); SOURCED_FROM carries the receipt.
MATCH (x:Place) WHERE x.name CONTAINS 'Cheongsongok'
MATCH p = (x)<-[n:NEAR]-(e:Event)-[sf:SOURCED_FROM]->(s:Source)
WHERE e.endDate >= date($date)
RETURN p, e.name AS event, n.walkMin AS walkMin, n.meters AS meters,
       s.publisher AS source, toString(sf.retrievedOn) AS retrievedOn
ORDER BY meters
LIMIT 10`,
  },
  {
    id: "vector",
    label: "Vector SEARCH",
    hint: "more like this: embeddings preserved in the native clone, filtered inside SEARCH",
    needsVectors: true,
    params: { eventId: "seoul-159756" },
    query: `// Vector SEARCH in your browser, with the embeddings stored in the graph
// (no model needed). "More like this" for the Seoul Museum of Art exhibition,
// filtered inside SEARCH to free events that are on $date.
MATCH (a:Event {id: $eventId})
MATCH (e:Event)
  SEARCH e IN (VECTOR INDEX event_embedding FOR a.embedding
               WHERE e.free = true AND e.startDate <= date($date) AND e.endDate >= date($date)
               LIMIT 6) SCORE AS score
WITH e, score WHERE e <> a
MATCH p = (e)-[:HELD_AT]->(:Venue)
RETURN p, e.name AS event, e.kind AS kind, round(score, 3) AS score
ORDER BY score DESC
LIMIT 5`,
  },
];
