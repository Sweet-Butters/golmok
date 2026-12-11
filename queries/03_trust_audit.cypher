// queries/03_trust_audit.cypher
// Trust audit: how old is each fact, and which ones are due for a re-check on $date (e.g. "2026-12-11")?
// Provenance is a relationship (SOURCED_FROM {retrievedOn, fields}), and each Source carries
// its own re-check period (event listings 14 days, licence records 365, tourism data 180,
// the author's course curation 365).
// Re-check receipts: when a fact has a Verification (written by `python -m golmok recheck` or the verifier
// agent) on or before $date, the latest one counts. 'confirmed' makes the fact as fresh as the check;
// 'changed' and 'unreachable' do not, so those facts stay due, and 'changed' ones are counted on their own.
WITH date($date) AS day
MATCH (o)-[r:SOURCED_FROM]->(s:Source)
WITH day, s, o, r,
     COLLECT { MATCH (cv:Verification)-[:VERIFIES]->(o) WHERE cv.checkedOn <= day
               RETURN cv ORDER BY cv.checkedAt DESC, cv.id DESC LIMIT 1 } AS checks
WITH day, s, o, r, CASE WHEN size(checks) > 0 THEN checks[0] END AS v
WITH day, s, o, r, v,
     CASE WHEN v.outcome = 'confirmed' AND v.checkedOn > r.retrievedOn THEN v.checkedOn ELSE r.retrievedOn END AS seenOn
WITH day, s, o, r, v, duration.inDays(seenOn, day).days AS ageDays
ORDER BY ageDays DESC, o.id   // ties by id, so CLI, MCP and WASM list the same examples
WITH s, count(r) AS facts,
     sum(CASE WHEN ageDays > s.recheckDays OR v.outcome IN ['changed', 'unreachable'] THEN 1 ELSE 0 END) AS staleFacts,
     sum(CASE WHEN v.outcome IN ['changed', 'unreachable'] AND v.checkedOn >= day THEN 1 ELSE 0 END) AS retryDeferredFacts,
     sum(CASE WHEN v IS NULL THEN 0 ELSE 1 END) AS checkedFacts,
     sum(CASE WHEN v.outcome = 'confirmed' THEN 1 ELSE 0 END) AS confirmedFacts,
     sum(CASE WHEN v.outcome = 'changed' THEN 1 ELSE 0 END) AS changedFacts,
     sum(CASE WHEN v.outcome = 'unreachable' THEN 1 ELSE 0 END) AS unreachableFacts,
     max(toString(v.checkedAt)) AS lastCheckedAt,
     max(ageDays) AS oldestDays, min(ageDays) AS newestDays,
     min(r.retrievedOn) AS oldest, max(r.retrievedOn) AS newest,
     collect(DISTINCT labels(o)[0]) AS kinds,
     collect({id: o.id, label: labels(o)[0], name: o.name, fields: r.fields,
              retrievedOn: toString(r.retrievedOn)})[0..3] AS examples,
     collect(CASE WHEN v IS NOT NULL THEN {factId: o.id, label: labels(o)[0], name: o.name, verificationId: v.id,
                                           outcome: v.outcome, checkedAt: toString(v.checkedAt),
                                           checker: v.checker, note: v.note, url: v.url,
                                           fieldsChecked: v.fieldsChecked} END)[0..10] AS receipts
RETURN s.id AS sourceId, s.publisher AS publisher, s.url AS url, s.kind AS sourceKind,
       s.recheckDays AS recheckDays, facts, staleFacts, oldestDays, newestDays,
       toString(oldest) AS oldestRetrieval, toString(newest) AS newestRetrieval,
       staleFacts > 0 OR changedFacts > 0 AS needsRecheck, kinds, examples,
       checkedFacts, confirmedFacts, changedFacts, unreachableFacts, retryDeferredFacts, lastCheckedAt, receipts
ORDER BY needsRecheck DESC, facts DESC
LIMIT 10;
