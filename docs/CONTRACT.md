# Golmok data contract (core → web UI)

The core (Python + Relate) writes these files; the web UI reads them. The answers it shows are **exported from
the real `data/golmok.rl`**. The browser opens a Relate-native clone of `data/golmok.rl` (made by `relate clone`,
same checkpoint LSN, sha256-locked to the committed file) from OPFS with `RelateDb.open`. Only when OPFS is
unavailable does the clearly labelled fallback rebuild `graph.json` plus `vectors.json` in memory.
Both sides must follow this file. Change it only by agreement, and bump `contractVersion`.

contractVersion: 1

## Files (all UTF-8 JSON, written by `python -m golmok export`)

| Path | Purpose |
|---|---|
| `web/public/data/graph.json` | Whole graph (small: ~600 nodes, ~2,000 edges) |
| `web/public/data/questions.json` | The 3 fixed questions with their Cypher, results and paths |
| `web/public/data/meta.json` | Build facts for the "How it uses Relate" panel |
| `web/public/data/mcp_session.json` | Optional: a recorded Claude Code ↔ Relate MCP session |
| `web/public/data/bench.json` | Optional: without / with / flat benchmark results (see below) |
| `web/public/data/vectors.json` | Optional: stored Event and Place embeddings, for vector `SEARCH` in WASM (see below) |
| `web/public/data/verify_session.json` | Optional: a recorded verifier-agent session that writes re-check receipts (same shape as `mcp_session.json`, see below) |

## IDs
- Node id: `"<Label>:<sourceId>"`, e.g. `"Event:evt_0123"`, `"Place:p_045"`, `"District:Jongno-gu"`.
- Edge id: `"<TYPE>:<sourceNodeId>-><targetNodeId>"`.

## Labels and relationship types
Labels: `Event, Venue, District, Kind, Place, Area, Heritage, Course, Source`.
Types: `HELD_AT, IN_DISTRICT, OF_KIND, NEAR, IN_AREA, PART_OF, HAS_HERITAGE, HAS_STOP, SOURCED_FROM, SIMILAR_TO`.

## graph.json
```json
{
  "contractVersion": 1,
  "nodes": [
    {"id": "Event:evt_0123", "label": "Event",
     "name": "Gugak Night Concert", "nameKo": "국악 야간 공연",
     "lat": 37.57, "lon": 126.98,
     "props": {"startDate": "2026-12-11", "endDate": "2026-12-20", "free": true, "kind": "traditional music"}}
  ],
  "edges": [
    {"id": "NEAR:Event:evt_0123->Place:p_045", "type": "NEAR",
     "source": "Event:evt_0123", "target": "Place:p_045",
     "props": {"meters": 380, "walkMin": 5}}
  ]
}
```
`name` is English (or romanized) and always present; `nameKo`, `lat`, `lon` are optional.
`props` holds only scalar values (string, number, boolean, null).

Node props added in round 2 (2026-12-11 afternoon):
- `props.nameEn` and `props.nameEnSource` on Event, Venue and Place. `nameEnSource` is `"public source"`
  (TourAPI / Visit Seoul), `"machine-translated"` (claude -p, see `data/source/names_en.json`) or
  `"romanized by Golmok"`. Show "machine-translated" next to such names. `Event.name` is now the English title
  (was "<Kind> at <venue>"). `Place.props.nameSource` is gone; use `nameEnSource`.
- Venue: one node per building (rooms sharing a coordinate are merged; 182 -> 143 venues, new ids);
  `props.rooms` lists the listing's room strings (`" | "`-separated).
- Event: `props.latestTimeByDay` — seven comma-separated values, Monday..Sunday: latest listed time `"HH:MM"`,
  `"?"` (day listed, no time) or `"-"` (not listed / closing day), parsed from `props.schedule`;
  `props.scheduleParsed` (false when the text names neither days nor times).
- Source: a Course now points to `Source` kind `"author curation"` (the committed course file).
- NEAR edges now go up to 1,000 m (was 700 m).

## questions.json
```json
{
  "contractVersion": 1,
  "questions": [
    {
      "id": "tonight",
      "title": "Tonight",
      "questionEn": "Free traditional music or exhibitions tonight, plus a 30+ year-old restaurant within a 10-minute walk, with sources",
      "questionKo": "오늘 무료 전통음악/전시 + 걸어서 7분 안의 30년 넘은 식당, 출처 포함",
      "cypher": "<exact text of queries/01_tonight.cypher>",
      "params": {"date": "2026-12-11"},
      "ranAt": "2026-12-11T15:00:00+09:00",
      "elapsedMs": 3.1,
      "answers": [
        {
          "rank": 1,
          "summaryEn": "Gugak Night Concert at X Hall → 5 min walk → Y Restaurant (since 1978)",
          "score": 0.82,
          "path": {
            "nodeIds": ["Event:evt_0123", "Venue:v_010", "Place:p_045", "Source:s_003"],
            "edgeIds": ["HELD_AT:Event:evt_0123->Venue:v_010", "NEAR:Event:evt_0123->Place:p_045", "SOURCED_FROM:Place:p_045->Source:s_003"]
          },
          "sources": [{"url": "https://...", "publisher": "Seoul Open Data", "retrievedOn": "2026-11-05"}]
        }
      ]
    }
  ]
}
```
Question ids: `tonight`, `extend_course`, `trust_audit`, `walk_chain` (new). Every id in `path` must exist in
`graph.json`. `path.nodeIds` are listed in hop order. `cypher` starts with a comment line naming its file
(`// queries/01_tonight.cypher`).

**`params` are the real Cypher parameters** (round 2): every query reads `$date` (a `"YYYY-MM-DD"` string, used as
`date($date)`), and some read more (`$until`, `$eventId`, `$maxWalkMin`). Bind `params` exactly as given when you
run `cypher` (WASM `execute(query, JSON.stringify(params))`); a missing parameter is an error. Defaults live in
`queries/params.json`. Each question also has `dataNote` (string): the snapshot/demo-date sentence to show.

The queries use, and a WASM store therefore needs: `location` points on nodes with lat/lon (`point.distance`),
the full-text index `event_text` ON `[name, nameKo, nameRomanized, kind, kindKo, venueKo, schedule]`,
`date` values for `startDate`, `endDate`, `licensedSince`, `retrievedOn`, Cypher 25 quantified path patterns and
`COLLECT {}` subqueries (`walk_chain`).

Optional answer fields (contractVersion stays 1; the UI hides what is missing):
- `sources[].fields` — which facts came from this source (comma-separated), `sources[].retrievedOn` — `YYYY-MM-DD`,
  `sources[].forNode` — the node the source backs, `sources[].recheckDays` — that source's re-check period in days.
- `labelsEn` — English/romanized labels (`kind`, `event`, `venue`, `place`, `course`) to show next to Korean titles.
- `route`, `status` (`ongoing`/`upcoming`) on `extend_course`; `audit {facts, staleFacts, oldestDays, newestDays,
  recheckDays, sourceKind, needsRecheck}` on `trust_audit`.
- `nameEnSource {event, venue, place}` (tonight) — where each English label came from.
- `schedule {text, runsUntil?}` (tonight, walk_chain) — the listing's schedule text, and the latest listed time on
  that weekday (`"HH:MM"` or `"?"`).
- `extend_course` (round 2): the route is now walking distance from a course stop to the event's venue
  (`point.distance <= 1,200 m`), computed at query time, so it is not an edge. `walk {fromNodeId, toNodeId, meters,
  walkMin, computed}` gives it; draw it as a dashed line between the stop and the venue. Path:
  `Course -HAS_STOP-> Place(stop)`, `Event -HELD_AT-> Venue`, `Event -SOURCED_FROM-> Source`.
  `nodeIds` order: Course, stop Place, Venue, Event, Source. (Round 3: the optional "similar to an event once held
  next to the stop" branch is gone. It never matched in this data, so the column was always null; `route` is
  always `"within a walk of a stop"` now.)
- `walk_chain` (new): `legs` (1-3), `legMinutes` (walk minutes per relationship, in path order). `path.nodeIds`
  alternate Event, Place, Event, … (start event first). `path.edgeIds` are the `NEAR` edges: for each Place,
  `NEAR:<event before>-><place>` then `NEAR:<event after>-><place>` (NEAR always points Event -> Place).
  `sources[]` has one entry per (hop, source) with `forNode` = that hop: the path-level receipts.
  Round 3: every event reached on the way (not the start) must be on in the evening of `$date`, by the same rule
  as `tonight` (the weekday's latest listed time is after 18:00, or `"?"`). `schedule {text, runsUntil}` is set on
  each answer. Ties are broken by the node ids on the path, so CLI, MCP and WASM return the same rows in the same
  order (2 rows on 2026-12-11 with receipts applied; the 18:00-closing museum and the receipt-excluded
  Seoul Plaza concert are gone).
- Staleness is per source: `Source.props.recheckDays` in `graph.json` (event listings 14, licence records 365,
  tourism data and official pages 180). A fact is stale when `retrievedOn` is older than that before the date.

## meta.json
```json
{
  "contractVersion": 1,
  "relateVersion": "1.6.0",
  "mode": "single file",
  "storePath": "data/golmok.rl",
  "builtAt": "2026-12-11T15:00:00+09:00",
  "counts": {"nodes": 612, "relationships": 1987, "byLabel": {"Event": 209}, "byType": {"NEAR": 233}},
  "indexes": [{"name": "event_embedding", "kind": "vector", "dims": 384}],
  "embeddingModel": "<model name>"
}
```

## meta.json additions (round 2)
`snapshotDate` (`"2026-11-04"`, when the event listing was retrieved), `demoDate` (`"2026-12-11"`; `asOfDate` stays
as an alias), `dataNote` (one sentence to show near the hero: "Event listings are a snapshot of Seoul Open Data
(OA-23041) retrieved 2026-11-04; the demo date is 2026-12-11. Every query takes the date as the $date parameter."),
`coverage {region, restaurantAreas, notInGraph, nearMaxMeters}`.

## vectors.json (optional)
```json
{"contractVersion": 1, "model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "dims": 384,
 "similarity": "cosine", "decimals": 4,
 "indexes": [{"name": "event_embedding", "label": "Event", "property": "embedding", "with": ["free", "startDate", "endDate"]},
             {"name": "place_embedding", "label": "Place", "property": "embedding", "with": ["type", "yearsInBusiness"]}],
 "vectors": {"Event:seoul-159756": [0.0123, -0.0456, ...], "Place:cheongsongok-namdaemun": [...]}}
```
Keys are `graph.json` node ids; each value is 384 floats rounded to 4 decimals (~0.85 MB). To run
`queries/04_more_like_this.cypher` in WASM: set `n.embedding = vector(v, 384, FLOAT32)` on each node, then
`CREATE VECTOR INDEX <name> FOR (n:<label>) ON (n.<property>) WITH [<with...>] OPTIONS {indexConfig:
{`vector.dimensions`: 384, `vector.similarity_function`: 'cosine'}}`. Rounding changes scores in the 4th decimal.

## bench.json (optional)
```json
{"contractVersion": 1, "ranAt": "...", "model": "...", "date": "2026-12-11",
 "questions": [{"id": "b01", "questionEn": "...",
   "without": {"answerText": "...", "score": 0.25, "checks": {"ongoing": false, "oldRestaurant": false, "publicSource": false, "verified": false}},
   "with":    {"answerText": "...", "score": 1.0,  "checks": {"ongoing": true, "oldRestaurant": true, "publicSource": true, "verified": true}}}],
 "summary": {"withoutAvg": 0.2, "withAvg": 0.9}}
```
`score` is the share of the four checks that pass (0..1). `checks` values are booleans, or `null` when a check
does not apply to that question.

Round 2 adds a third, optional arm and the honesty notes:
```json
{"arms": ["without", "with", "flat"],
 "armNames": {"without": "Without Golmok (no tools)", "with": "With Golmok (graph over MCP)",
              "flat": "Flat files (same data, Read/Grep)"},
 "questions": [{"id": "b01", "without": {...}, "with": {...}, "flat": {"answerText": "...", "score": 1.0, "checks": {...},
               "matched": {...}, "feasibleInGraph": 19, "mcpCalls": 4, "costUsd": 0.52, "seconds": 26.8}}],
 "summary": {"withoutAvg": 0.225, "withAvg": 0.9, "flatAvg": 0.0, "n": 10,
             "passCounts": {"without": {...}, "with": {...}, "flat": {...}},
             "notes": {"unanswerableInGraph": ["b06", "b07", "b08"],
                       "without": {"declined": [...], "abstentionCredit": [...], "overAnswered": [], "abstentionShareOfScore": 1.0},
                       "with": {...}, "flat": {...}}}}
```
`flat` (per question) and `summary.flatAvg` are present only when the flat arm ran; treat them as optional.
`questions[].feasibleInGraph` (boolean, per question) says whether the graph holds any answer that fits; inside each
arm, `feasibleInGraph` is the number of fitting event-restaurant pairs. `notes` is also copied to the top level
(`bench.notes` = `bench.summary.notes`). `flat` has the same shape as `with`.
`mcpCalls` counts tool calls (for `flat`: Read/Grep/Glob calls). `notes.<arm>.abstentionCredit` lists the questions
where declining was scored as correct; `overAnswered` lists unanswerable questions where the arm recommended
something anyway; `abstentionShareOfScore` is the share of that arm's total score that came from abstention credit.
`ongoing` is now weekday-aware (the day must be listed in the event's schedule).

Optional `summary.perArm` (efficiency, totals over all questions, from `bench/runs/*.json`):
```json
"perArm": {"without": {"costUsd": 1.99, "seconds": 157.5, "turns": 37, "n": 10,
                       "costUsdPerAnswer": 0.199, "secondsPerAnswer": 15.8, "turnsPerAnswer": 3.7},
           "with": {...}, "flat": {...}}
```
Each arm entry in `questions[]` also carries `turns`. Caveats to show with it: one run per question, the arms ran at
different times, the with arm took more turns.

Round 3 adds to each arm entry in `questions[]`: `ranAt` (ISO time of that run); and to `summary.perArm.<arm>`:
`ranFrom`, `ranTo` (ISO times) and `notesVersion` (string: which agent notes that arm ran under). The with arm was
re-run in round 3 under the current `AGENT_NOTES.md`; `bench.json` holds only the new run.

### bench.json `multihop` (optional, round 3)
A second, separate mini-bench: questions whose answer is one or more walking chains (event → restaurant → event,
repeated). Two arms only, keyed **`graph`** and **`flat`** (not `with`/`flat`). Absent when it has not been run.
```json
"multihop": {
  "date": "2026-12-11", "checks": ["hopsReal", "legsOk", "everyHopSourced", "answerCorrect"],
  "arms": ["graph", "flat"],
  "armNames": {"graph": "Graph (Golmok over MCP)", "flat": "Flat files (same data, Read/Grep)"},
  "ranFrom": "2026-12-11T15:00:00+0900", "ranAt": "2026-12-11T15:20:00+0900", "models": ["claude-opus-5-5"],
  "questions": [
    {"id": "b11", "questionEn": "...", "kind": "route",          // route | reach | shared
     "truth": 2,                                                  // route: fewest legs; reach: [eventId,...];
                                                                  // shared: [[eventId, eventId], ...]; [] / null = nothing fits
     "feasibleInGraph": true,
     "graph": {"score": 1.0, "nRuns": 2, "checks": {"hopsReal": 2, "legsOk": 2, "everyHopSourced": 2, "answerCorrect": 2},
               "answerText": "<first run's answer>",
               "runs": [{"answerText": "...", "score": 1.0,
                         "checks": {"hopsReal": true, "legsOk": true, "everyHopSourced": true, "answerCorrect": true},
                         "chains": [["seoul-159756", "yurim-myeon-namdaemun", "seoul-157652", "daewonjip-euljiro", "seoul-159960"]],
                         "problems": [], "truth": 2, "feasibleInGraph": true, "toolCalls": 7,
                         "costUsd": 0.47, "seconds": 43.6, "turns": 9, "ranAt": "...", "model": "claude-opus-5-5"}]},
     "flat": {...same shape...}}
  ],
  "summary": {"graphAvg": 1.0, "flatAvg": 1.0, "n": 4,
              "perArm": {"graph": {"avg": 1.0, "nRuns": 8, "passCounts": {"hopsReal": 8, ...},
                                   "costUsd": 3.1, "seconds": 270.0, "turns": 54,
                                   "costUsdPerAnswer": 0.39, "secondsPerAnswer": 34.1, "turnsPerAnswer": 6.8},
                         "flat": {...}}}
}
```
In `questions[].<arm>`, `score` is the mean over runs and `checks` counts passing runs (integers, out of `nRuns`);
inside `runs[]`, `checks` are booleans. `chains` are the stops the scorer matched, as source ids (prefix
`Event:` / `Place:` to get `graph.json` node ids: even positions are events, odd positions restaurants).
`problems` lists, in plain English, why a check failed (empty when all pass). Checks: `hopsReal` every stop is a real
record and stops alternate event/restaurant; `legsOk` every walk is within the question's limit by the graph's
`NEAR.walkMin` (stated minutes within 1), every restaurant is old enough, every event is on (that evening, where
asked); `everyHopSourced` every stop cites a source URL of that record; `answerCorrect` the route has the fewest legs /
all reachable events are listed / the pair is right / the agent declines when nothing fits.

## mcp_session.json (optional)
```json
{"contractVersion": 1, "client": "Claude Code", "steps": [
  {"role": "user", "text": "..."},
  {"role": "tool_call", "tool": "read_cypher", "input": {"query": "..."}},   // Cypher is in input.query
  {"role": "tool_result", "tool": "read_cypher", "output": "..."},
  {"role": "assistant", "text": "..."}
]}
```

## Re-check receipts (optional, round 4)

`python -m golmok recheck` and the verifier agent (`.mcp.verifier.json`) add **receipts** to `data/golmok.rl`; they
never change a fact. In the store:
`(:Verification {id, checkedAt, checkedOn, method, httpStatus, outcome, checker, note, url, fieldsChecked})`
`-[:VERIFIES]->(fact)` and `-[:USED_SOURCE {url}]->(:Source)`. `outcome` is `"confirmed" | "changed" | "unreachable"`,
`checker` is `"script" | "agent"`. All additions below are optional; contractVersion stays 1 and a UI that ignores them
shows exactly what it showed before.

**graph.json `verifications`** (present when the store holds receipts). `nodes` and `edges` are **not** mixed into the
top-level `nodes` / `edges`, so the fact graph is unchanged. Same node and edge shapes:
```json
"verifications": {
  "nodes": [{"id": "Verification:ver_f95c20ef178b", "label": "Verification", "name": "ver_f95c20ef178b",
             "props": {"checkedAt": "2026-12-11T15:20:54+09:00", "checkedOn": "2026-12-11", "checker": "script",
                       "outcome": "changed", "httpStatus": 200, "method": "...", "fieldsChecked": "nameKo, startDate, endDate",
                       "note": "title found, but the page lists 2026-05-06~2026-10-21; the graph has 2026-05-06~2026-12-31",
                       "url": "https://culture.seoul.go.kr/..."}}],
  "edges": [{"id": "VERIFIES:Verification:ver_f95c20ef178b->Event:seoul-157652", "type": "VERIFIES", ...},
            {"id": "USED_SOURCE:Verification:ver_f95c20ef178b->Source:s_5b784e0d", "type": "USED_SOURCE",
             "props": {"url": "https://culture.seoul.go.kr/..."}, ...}]
}
```
To get the same rows as the CLI from `03_trust_audit`, `01_tonight`, `05_walk_chain` and `07_receipts` in WASM, append
`verifications.nodes` / `.edges` to `nodes` / `edges` before loading (the generic loader handles them: `checkedOn` is a
date, `checkedAt` stays an ISO string, which sorts correctly). Without them those queries still run and report no receipts.

**questions.json**
- top-level `verifications[]`: every receipt on or before the demo date, newest first (from `queries/07_receipts.cypher`):
  `{id, factId, outcome, checkedAt, checker, note, url, httpStatus?, method, factName, factNameKo, storedDates,
  sourceId, retrievedOn}`. `factId` and `sourceId` are graph.json node ids; `id` is the Verification's own id.
- per answer `verifications[]` (same item shape, without the last six keys): `tonight` the latest receipt of the event;
  `walk_chain` the latest receipt of each hop that has one (`factId` = that hop's node id); `trust_audit` the receipts
  of that source's facts (up to 10).
- `trust_audit` `audit` gains `checkedFacts`, `confirmedFacts`, `changedFacts`, `unreachableFacts`, `lastCheckedAt`.
  `staleFacts` now counts a fact as fresh again only after a **confirmed** receipt; `changed` and `unreachable` facts
  stay due, and `needsRecheck` is also true when `changedFacts > 0`.
- Show `outcome: "changed"` as a warning next to the fact ("the official page now lists …", from `note`): the stored
  value is kept as published, the receipt says it no longer matches.

**meta.json**: `verificationCount` (number of receipts), `verifierMcp` (the verifier server command, a string).

### Receipt-aware recommendations (round-3 fixes)

01 Tonight, 02 course extensions, 05 walk chains and the console SHORTEST example exclude Events whose latest
receipt on/before `$date` has outcome `changed` or `unreachable`. 05 excludes the starting Event as well as
intermediate/destination Events. Latest ties are broken by Verification id descending. Unchecked Events remain
snapshot candidates. Facts and all receipts stay unchanged and inspectable through the exclusion details and
full graph. A later confirmed receipt restores eligibility. A departure Event is a start location and need not
be open after 18:00; destinations still require the evening predicate.

`fieldsChecked` is optional in top-level and per-answer verification objects, including course extensions.
Confirmation applies only to those fields (currently title and dates); schedule/fee/location retain snapshot age.
Source retrieval age and query parity are distinct from re-check age and actual visit feasibility.

Automatic selection separates `freshnessOn`, `lastAttempt`, `lastConfirmed`, `nextRetry`, `isDue` and `retryReady`.
Changed/unreachable remain due but retry only from the next calendar day; explicit ids override the delay.
Audit returns `retryDeferredFacts` separately. Python CLI readers retry brief locks for up to 10 seconds; the
stock MCP server requires the documented stop-reader → write/close-verifier → restart-reader handoff.

## verify_session.json (optional, round 4)
Same shape as `mcp_session.json`. `tool` can also be `write_cypher` (input `{query, parameters}`, the statement that
created one receipt) and `Bash` (input `{command}`: a `python -m golmok probe ...` fetch of the official page; output
is the probe's JSON). Extra top-level keys: `server` (the verifier command line), `costUsd`, `durationMs`, `numTurns`.
`mcp_session.json` may carry `costUsd` / `durationMs` / `numTurns` too when re-recorded.
