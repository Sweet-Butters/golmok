// Example queries for "Try your own Cypher". Pure data: no DOM, so they can be tested in Node.
// All take $date (the demo date is a parameter, not "today").

export interface Example {
  id: string;
  label: string;
  hint: string;
  query: string;
  /** only offered when vectors.json is present */
  needsVectors?: boolean;
}

export const EXAMPLES: Example[] = [
  {
    id: "multihop",
    label: "Multi-hop path",
    hint: "variable-length path: course stop → past event → 1–2 SIMILAR_TO hops → event on $date → old restaurant",
    query: `// Variable-length path (Cypher 25 quantified path pattern).
// Start at a walking-course stop, go back to an event once held next to it,
// follow 1-2 SIMILAR_TO hops to an event that is on $date, then walk to a
// restaurant open 30+ years next to that event. One pattern, up to 6 hops.
MATCH p = (c:Course)-[:HAS_STOP]->(:Place)<-[:NEAR]-(:Event)
          (()-[:SIMILAR_TO]->()){1,2}
          (e:Event)-[n:NEAR]->(r:Restaurant)
WHERE e.startDate <= date($date) AND e.endDate >= date($date)
  AND r.yearsInBusiness >= 30 AND n.walkMin <= 10
WITH c, e, r, n, collect(p)[0] AS p   // one path per (course, event, restaurant)
RETURN p, c.name AS course, e.name AS event, r.name AS restaurant, n.walkMin AS walkMin
ORDER BY walkMin
LIMIT 5`,
  },
  {
    id: "fulltext",
    label: "Full-text keyword",
    hint: "full-text index over English, Korean and romanized names; try 'concert', '국악', '전시'",
    query: `// Full-text keyword search on the event_text index (English, Korean and
// romanized names, kinds and venues), then hop to the venue and district.
// Change the keyword: 'concert', 'exhibition', '국악' (Korean traditional music), '전시'.
MATCH (e:Event)
  SEARCH e IN (FULLTEXT INDEX event_text FOR 'concert' LIMIT 25) SCORE AS score
WITH e, score WHERE e.endDate >= date($date)
MATCH p = (e)-[:HELD_AT]->(:Venue)-[:IN_DISTRICT]->(:District)
RETURN p, e.name AS event, toString(e.endDate) AS until, round(score, 3) AS score
ORDER BY score DESC
LIMIT 10`,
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
    hint: "more like this: stored embeddings from vectors.json, filtered inside SEARCH",
    needsVectors: true,
    query: `// Vector SEARCH in your browser, with the embeddings stored in the graph
// (no model needed). "More like this" for the Seoul Museum of Art exhibition,
// filtered inside SEARCH to free events that are on $date.
MATCH (a:Event {id: 'seoul-159756'})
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
