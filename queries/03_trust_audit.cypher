// Trust audit: which facts have not been re-checked in the 30 days before
// 2026-12-11, and which source do they rest on? Provenance is a relationship
// (SOURCED_FROM {retrievedOn, fields}), so this is one aggregate query.
MATCH (o)-[r:SOURCED_FROM]->(s:Source)
WHERE r.retrievedOn < date('2026-12-11') - duration('P30D')
WITH s, r, o ORDER BY r.retrievedOn
WITH s, count(r) AS staleFacts, min(r.retrievedOn) AS oldest, max(r.retrievedOn) AS newest,
     collect(DISTINCT labels(o)[0]) AS kinds,
     collect({id: o.id, label: labels(o)[0], name: o.name, fields: r.fields})[0..3] AS examples
RETURN s.id AS sourceId, s.publisher AS publisher, s.url AS url, staleFacts,
       toString(oldest) AS oldestRetrieval, toString(newest) AS newestRetrieval,
       duration.inDays(oldest, date('2026-12-11')).days AS daysSinceOldest, kinds, examples
ORDER BY staleFacts DESC, oldestRetrieval
LIMIT 10;
