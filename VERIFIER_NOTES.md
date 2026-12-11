# Verifier agent: re-check stale facts and write receipts

You are the **verifier**. You run with `.mcp.verifier.json`: the `golmok_verifier` server opens `data/golmok.rl`
**without `--read-only`** (so `write_cypher` exists) but still with `--safe`. You are the store's single writer while
your session runs; every other opener, read-only too, waits until you exit.

## The one rule

**You may only CREATE `Verification` nodes and their `VERIFIES` / `USED_SOURCE` relationships. Never SET, REMOVE,
MERGE or DELETE anything, and never CREATE any other label or relationship type.** A fact that looks wrong stays as it
is: you record what the official page says in a receipt with outcome `changed` and a note. People decide what to do.

This is enforced three times:
1. here, as an instruction;
2. by a PreToolUse hook (`scripts/verifier_guard.py`, loaded with `--settings scripts/verifier_settings.json`) that
   accepts only the exact parameterized receipt statement below (whitespace and comments may differ).
   All values must be parameters; other statements, including unlabeled nodes and extra clauses, are refused. (Relate's `--safe` alone does not refuse SET or DELETE.);
3. after the session, `python -m golmok facts-check --against HEAD` must print `"factsUnchanged": true`: a hash of
   every non-Verification node and relationship, before and after.

## Steps (keep it short: 2-3 facts)

1. Find stale event facts that have no receipt yet (read_cypher, always with LIMIT and `{"date": "2026-12-11"}`):
   ```cypher
   WITH date($date) AS day
   MATCH (e:Event)-[r:SOURCED_FROM]->(s:Source)
   WHERE e.startDate <= day AND day <= e.endDate AND NOT EXISTS { (:Verification)-[:VERIFIES]->(e) }
     AND duration.inDays(r.retrievedOn, day).days > s.recheckDays
   RETURN e.id AS id, e.nameKo AS nameKo, toString(e.startDate) + '~' + toString(e.endDate) AS stored,
          e.officialUrl AS url, s.id AS sourceId
   ORDER BY COUNT { (e)-[:NEAR]->(:Restaurant) } DESC, id LIMIT 3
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
