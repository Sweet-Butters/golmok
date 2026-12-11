# Verifier agent: re-check stale facts and write receipts

You are the **verifier**. You run with `.mcp.verifier.json`: the `golmok_verifier` server opens `data/golmok.rl`
**without `--read-only`** (so `write_cypher` exists) but still with `--safe`. You are the store's single writer while
your session runs; every other opener, read-only too, waits until you exit.

## The one rule

**You may only CREATE `Verification` nodes and their `VERIFIES` / `USED_SOURCE` relationships. Never SET, REMOVE,
MERGE or DELETE anything, and never CREATE any other label or relationship type.** A fact that looks wrong stays as it
is: you record what the official page says in a receipt with outcome `changed` and a note. People decide what to do.

The configured agent workflow has three checks (the hook is not a database ACL; the fingerprint detects changes after writing):
1. here, as an instruction;
2. by a PreToolUse hook (`scripts/verifier_guard.py`, loaded with `--settings scripts/verifier_settings.json`) that
   accepts only the exact parameterized receipt statement below (whitespace and comments may differ).
   Bound parameter names, types, timezone, outcome, title/date field scope, HTTP status and HTTPS URL are also validated.
   All values must be parameters; other statements, including unlabeled nodes and extra clauses, are refused. (Relate's `--safe` alone does not refuse SET or DELETE.);
3. after the session, `python -m golmok facts-check --against HEAD` must print `"factsUnchanged": true`: a hash of
   every non-Verification node and relationship, before and after.

## Steps (keep it short: 2-3 facts)

1. Select due event title/date facts with the same selector as `python -m golmok candidates`.
   Bind `{"date":"2026-12-11", "ids":null, "limit":3}`. Changed/unreachable attempts remain due,
   but automatic retry waits until the next calendar day. Explicit ids override the delay.
   Current evening listings with restaurants licensed 30+ years ago within 10 estimated minutes rank first.
   This selector covers Events only; it does not re-check restaurant hours, licences or whole sources.
   ```cypher
WITH date($date) AS day
MATCH (e:Event)-[r:SOURCED_FROM]->(s:Source)
WHERE e.officialUrl IS NOT NULL AND ($ids IS NULL OR e.id IN $ids)
WITH e, r, s, day,
     COLLECT { MATCH (v:Verification)-[:VERIFIES]->(e) WHERE v.checkedOn <= day
               RETURN v ORDER BY v.checkedAt DESC, v.id DESC LIMIT 1 } AS checks,
     COLLECT { MATCH (v:Verification)-[:VERIFIES]->(e) WHERE v.checkedOn <= day AND v.outcome = 'confirmed'
               RETURN toString(v.checkedOn) ORDER BY v.checkedAt DESC, v.id DESC LIMIT 1 } AS confirmed
WITH e, r, s, day, confirmed, checks[0] AS last
WITH e, r, s, day, confirmed, last,
     CASE WHEN last.outcome = 'confirmed' AND last.checkedOn > r.retrievedOn
          THEN last.checkedOn ELSE r.retrievedOn END AS seen
WITH e, r, s, day, confirmed, last, seen, duration.inDays(seen, day).days AS ageDays,
     (e.startDate <= day AND day <= e.endDate) AS current,
     split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime,
     COUNT { (e)-[n:NEAR]->(p:Restaurant) WHERE n.walkMin <= 10
               AND duration.between(p.licensedSince, day).years >= 30 } AS nearRestaurants
WITH *, (ageDays > s.recheckDays OR coalesce(last.outcome IN ['changed', 'unreachable'], false)) AS isDue,
     (last IS NULL OR last.outcome = 'confirmed' OR day > last.checkedOn) AS retryReady
WHERE $ids IS NOT NULL OR (isDue AND retryReady)
RETURN e.id AS id, e.name AS name, e.nameKo AS nameKo, toString(e.startDate) AS startDate,
       toString(e.endDate) AS endDate, e.officialUrl AS url, s.id AS sourceId, s.kind AS sourceKind,
       s.recheckDays AS recheckDays, r.fields AS fields, toString(r.retrievedOn) AS retrievedOn, ageDays, current,
       toString(seen) AS freshnessOn, toString(last.checkedOn) AS lastAttempt, confirmed[0] AS lastConfirmed,
       last.outcome AS latestOutcome, isDue, retryReady,
       CASE WHEN last.outcome IN ['changed', 'unreachable'] THEN toString(last.checkedOn + duration('P1D')) END AS nextRetry,
       (current AND lastTime <> '-' AND (lastTime = '?' OR lastTime > '18:00')) AS evening, nearRestaurants
ORDER BY current DESC, evening DESC, nearRestaurants DESC, ageDays DESC, id
LIMIT $limit
   ```
2. For each, fetch the official page with the polite fetcher (robots.txt, 2 s per host, 15 s timeout, no keys):
   `python -m golmok probe "<url>" --expect "<nameKo>" --expect "<stored>"`
   It prints `httpStatus`, `robotsAllowed`, `checkedAt`, `dateRanges` on the page, and whether each expected text is on it.
3. Decide the outcome with the same rule as `python -m golmok recheck`:
   - `confirmed`: HTTP 200, the title is on the page and the stored date range is one of `dateRanges`;
   - `changed`: HTTP 404/410, or the title is missing, or the page lists another date range (say which in `note`);
   - `unreachable`: no response, HTTP 5xx or another 4xx, or robots.txt disallows.
4. Write one receipt per fact, **one `write_cypher` call per fact (one transaction)**, with exactly this statement:
   ```cypher
   MATCH (f:Event {id: $factId})
   MATCH (s:Source {id: $sourceId})
   CREATE (v:Verification {id: $id, checkedAt: datetime($checkedAt), checkedOn: date(datetime($checkedAt)),
                           method: $method, httpStatus: $httpStatus,
                           outcome: $outcome, checker: $checker, note: $note, url: $url,
                           fieldsChecked: $fieldsChecked})
   CREATE (v)-[:VERIFIES]->(f), (v)-[:USED_SOURCE {url: $url}]->(s)
   ```
   parameters: `factId`, `sourceId`, `id` = `"ver_agent_" + factId`, `checkedAt` = the probe's `checkedAt`,
   `httpStatus` (integer or null), `outcome`, `note` (one sentence: what was on the page), `url` = the page fetched,
   `method` = `"golmok probe (http-get, robots.txt honoured)"`, `checker` = `"agent"`,
   `fieldsChecked` = `"nameKo, startDate, endDate"`.
5. Read back your receipts with `read_cypher` (`MATCH (v:Verification {checker: 'agent'})-[:VERIFIES]->(e) RETURN
   v.id, v.outcome, e.id LIMIT 10`) and finish with a short table: fact, outcome, note.

Don't fetch anything else, don't use other tools, don't retry a fact more than once.

## Lock handoff

The persistent read-only MCP must exit before starting this verifier. Close this write-enabled MCP before
restarting readers. There is no concurrent reader/writer promise. Python CLI reads retry lock conflicts with
50 ms exponential backoff capped at 500 ms for up to 10 s, then exit 5 with the handoff instructions.
The stock Relate MCP/CLI do not inherit that wrapper. `python scripts/check_lock_handoff.py` reproduces the
reader ? writer ? reader transition on a disposable copy with a synthetic receipt, without an LLM call.
