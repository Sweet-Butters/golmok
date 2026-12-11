// queries/03_trust_audit.cypher
// Trust audit: how old is each fact, and which ones are due for a re-check on $date (e.g. "2026-12-11")?
// Provenance is a relationship (SOURCED_FROM {retrievedOn, fields}), and each Source carries
// its own re-check period (event listings 14 days, licence records 365, tourism data 180,
// the author's course curation 365).
WITH date($date) AS day
MATCH (o)-[r:SOURCED_FROM]->(s:Source)
WITH s, o, r, duration.inDays(r.retrievedOn, day).days AS ageDays
ORDER BY ageDays DESC
WITH s, count(r) AS facts,
     sum(CASE WHEN ageDays > s.recheckDays THEN 1 ELSE 0 END) AS staleFacts,
     max(ageDays) AS oldestDays, min(ageDays) AS newestDays,
     min(r.retrievedOn) AS oldest, max(r.retrievedOn) AS newest,
     collect(DISTINCT labels(o)[0]) AS kinds,
     collect({id: o.id, label: labels(o)[0], name: o.name, fields: r.fields,
              retrievedOn: toString(r.retrievedOn)})[0..3] AS examples
RETURN s.id AS sourceId, s.publisher AS publisher, s.url AS url, s.kind AS sourceKind,
       s.recheckDays AS recheckDays, facts, staleFacts, oldestDays, newestDays,
       toString(oldest) AS oldestRetrieval, toString(newest) AS newestRetrieval,
       staleFacts > 0 AS needsRecheck, kinds, examples
ORDER BY needsRecheck DESC, facts DESC
LIMIT 10;
