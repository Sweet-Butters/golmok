// queries/07_receipts.cypher
// Re-check receipts: every Verification written on or before $date, newest first, with the fact it checked,
// the page it fetched and the source record that fact came from. Written by `python -m golmok recheck`
// (checker 'script') or by the verifier agent over MCP (checker 'agent'); read here by any read-only opener.
// A Verification never changes a fact: it is a node of its own, (v)-[:VERIFIES]->(fact), (v)-[:USED_SOURCE]->(s).
WITH date($date) AS day
MATCH (v:Verification)-[:VERIFIES]->(f)
WHERE v.checkedOn <= day
MATCH (v)-[u:USED_SOURCE]->(s:Source)
OPTIONAL MATCH (f)-[sf:SOURCED_FROM]->(s)
RETURN v.id AS verificationId, toString(v.checkedAt) AS checkedAt, v.checker AS checker, v.outcome AS outcome,
       v.httpStatus AS httpStatus, v.method AS method, v.note AS note, v.fieldsChecked AS fieldsChecked,
       labels(f)[0] AS factLabel, f.id AS factId, f.name AS factName, f.nameKo AS factNameKo,
       toString(f.startDate) + '~' + toString(f.endDate) AS storedDates,
       u.url AS checkedUrl, s.id AS sourceId, s.publisher AS source, toString(sf.retrievedOn) AS retrievedOn
ORDER BY checkedAt DESC, verificationId DESC, factId
LIMIT 20;
