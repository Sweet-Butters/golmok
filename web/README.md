# Golmok web UI

Find an evening in Seoul, in English: a free event, a nearby long-running restaurant and the public records behind them. This is a static, interactive site for visitors and for developers who want to inspect how an AI agent reaches an answer.

Choose **Demo · follow a re-check** for a guided answer, map, graph and official-page receipts. Choose **All of Seoul · find an evening** to search a broader Seoul-wide subset: 294 events and 4,247 nearby restaurants in a 7.26 MB Relate store that runs in the browser. This subset is separate from the full local store of 109,260 restaurants. Re-check receipts and the multi-stop walk demo are only in Demo.

The initial date is **December 11, 2026**, not today. Results come from public-record snapshots, not live availability. Walks are straight-line estimates; restaurant hours are unknown, and an old licence does not prove the restaurant has been open ever since. Source pages may be in Korean.

Initial Demo answers are exported from the Relate store by `python -m golmok export`. **Run live**, **Verify** and the query console execute Cypher in the browser. The same connected records and sources are available to AI agents through MCP.

The browser opens a Relate-native clone of `data/golmok.rl` (made by `relate clone`, same checkpoint LSN, sha256-locked to the committed file) from OPFS with `RelateDb.open`. **Run live**, **Verify** and **Try your own Cypher** use that read-only store in a dedicated worker (`@relate/relate-wasm` pinned to 1.6.0), including its indexes, constraints, embeddings and Verification receipts. WASM cannot open a `.rl` bundle directly. Event data is a snapshot retrieved 2026-11-04; the demo date is 2026-12-11.

`scripts/export_browser_store.sh` (or `.ps1` on Windows, from the repository root) uses `relate clone --to-snapshot-format json` and writes the resulting native files under `public/store/golmok/` for committing. JSON codec is required: WASM has no Parquet codec. The small store badge reports the source hash, LSN and mode that actually ran; **Verify** compares all four exported questions with exact CLI columns and rows, including order, and displays browser/export row counts. `queries.json` also includes all seven CLI queries for the browser regression check.

OPFS uses the spike's reverse-engineered, undocumented 1.6.0 `MDBOPF01` catalog format. Each worker uses a unique store name, retries a storage lock once and best-effort removes abandoned `golmok-*` stores. If OPFS or sync access handles are unavailable, the old in-memory rebuild remains as **fallback: rebuilt from export**, including optional verification nodes/edges and `vectors.json`. Checksum failures and engine errors fail visibly rather than selecting the fallback.

Stack: Vite + vanilla TypeScript, Cytoscape.js (graph), Leaflet + OpenStreetMap tiles (map). There is no server.

## Run

```bash
cd web
npm install
npm run dev        # http://localhost:5173
npm run build      # validates data, then writes the static site to web/dist/
npm run preview    # serves dist/ on http://localhost:4173
```

`npm run build` runs `scripts/validate-data.mjs` first (prebuild). The build fails if the source `../data/golmok.rl` SHA-256 differs from `store.lock.json`, any native file or query export hash/size differs, the codec/LSN is wrong, or the data violates `docs/CONTRACT.md`. The deployment build needs no Relate CLI.
`dist/` is a plain static folder. On Vercel, set the root to `web`, the build command to `npm run build` and the output folder to `dist`. All asset and data URLs are relative (`base: "./"`).

## Screens

- **Hero**: "Find an evening in Seoul, in English.", followed by the activity, mode choice, fixed demo date and links to an answer, the console and GitHub. Under the subtitle, a **"An official-page check changed the route"** callout: the after-receipt minutes are the exported `walk_chain` row (05); the before-receipt minutes apply the same leg rule (≤ `maxWalkMin` per walk, restaurant 30+ years) to the exported `NEAR` edges with the receipt-excluded event as the middle stop (23 → 28 on 2026-12-11). It is removed if either cannot be derived. On the right, **an evening from the public records**: the top row of the Tonight query written as plain English, a small path (Seoul Open Data event listing → free exhibition → walk → restaurant with its licence year → its LOCALDATA licence record, each source from that fact's own `SOURCED_FROM` edge) and links to the Seoul Open Data listing, the event's page on the Seoul culture portal and the licence record. Every fact in it is a field of that exported row. Below it, and chips for the data snapshot date (`meta.snapshotDate`, else the latest event-listing `retrievedOn`), the demo date (`meta.demoDate` / `asOfDate`, a query parameter), counts and the store. A MOCK badge appears only if a file carries `"mock": true`, which the committed real data does not.
- **What's in the graph / what isn't** (under Explore): Seoul only, counts, covered neighbourhoods (`meta.coverage`, else `Area` nodes), the longest `NEAR` walk; no hours, menus, prices or reservations.
- **Question cards** (`tonight`, `extend_course`, `trust_audit`, `walk_chain`): the question in English and Korean, query time and ranked answers. Each answer card shows:
  - the kind in English and the English name (MT badge when machine-translated, dotted underline when romanized), with the Korean original next to it;
  - walk time and "licensed in YYYY (city business licence)";
  - for `extend_course`, the nearest course stop and computed straight-line distance ≤1,200 m to the venue;
  - for `trust_audit`, the audit line: facts, age and re-check period.
- **Graph**: the answer subgraph, laid out by hop. Clicking an answer lights up its path with animated edges and numbered hop labels such as "② 2 min walk". `SIMILAR_TO` edges are hidden by default, except when they are on the selected path; a checkbox shows them. "Whole graph" shows every node, with the selected path lit.
- **Receipts**: latest Verification per fact, including outcome, checkedAt, checker, method, fieldsChecked, note and official link. Latest changed/unreachable events are excluded from operational recommendations. “Excluded after re-check” reveals the preserved facts and receipts. Confirmed badges name the title/date scope; source retrieval age is separate.
- **Map**: the path nodes that have lat/lon, numbered in hop order. Each `NEAR` walk is drawn as an animated line labelled with its walk time.
- **Cypher**: the exact query text, highlighted, with its params and elapsed time. A Copy button copies the query.
  - **▶ Run live in your browser** opens the Relate-native clone from OPFS and runs the same Cypher with the question's `params`. It shows live/export row counts, source hash, LSN, actual mode and measured timings. The WASM bundle (about 9.5 MB) downloads only on the first run.
- **Try your own Cypher**: an editor over the same read-only store. Chips include each fixed question unchanged with its own params, `queries/07_receipts.cypher`, a `SHORTEST` walk, full-text keyword search, "what's near X?", and vector SEARCH when `meta.indexes` lists a vector index. Before running, it shows the selected question's exported answer. `$date` comes from the date input and other params are bound from the example. Write clauses are refused and execution uses read mode; at most 200 rows are shown, with a 10 s statement timeout. Returned nodes, relationships and paths are drawn as a graph. Native indexes and location points are already in the clone.
- **What changed for the AI agent?** (`bench.json`, below Explore): first, **what only the graph gives** (a receipt on every hop, walk chains in one Cypher pattern, one file in CLI, MCP and browser, safe read-only MCP). Then **what we measured**, written from the data: a graph-vs-flat table for the multi-hop set (`multihop`, arms `graph`/`flat`, or ids b11+) and the one-hop set, with average score, cost, time and turns per answer and the number of runs. The text never says the graph is more accurate or cheaper in general; with the current data it says accuracy is equal on multi-hop and as good or slightly better with flat files on one-hop, and that the graph's measured edge is cost and time on multi-hop only. Without a `multihop` section the panel says multi-hop has not been benchmarked. Then the multi-hop questions one by one, and the one-hop arms (Claude alone, flat files, With Golmok) with pass counts per check, per-arm effort, one example answer per arm and footnotes from the core's structured `notes`.
- **Where these answers come from**: one row per answer, with its sources stacked inside it: publisher (linked), the facts that source supplied, `retrievedOn`, age and status.
- **Watch an AI use Golmok**: `mcp_session.json` rendered as a chat, with MCP tool calls and results. Results with `columns`/`rows` show as a table and a schema as a label table; the raw response is folded under "raw response". **▶ Replay** reveals the steps one by one, for filming.
- **How a re-check changes the answer**: optional `verify_session.json` as a transcript, including page probes and receipt writes, plus recorded cost/time/turns. One writer or many readers: read-only openers see receipts after commit and writer close; the verifier session holds the writer lock until exit. The guard hook refuses fact edits and `facts-check` compares facts before/after. The recorded agent did not attempt a forbidden write. The browser clone changes only when re-exported and deployed.
- **How it uses Relate**: the pipeline in six steps, plus facts from `meta.json`.

Keys: `1`–`4` pick a question, `↑` `↓` step through the answers. A deep link such as `#q=trust_audit` opens a question directly.

## Data

The UI reads these files in `web/public/data/` (shapes in `docs/CONTRACT.md`):
`graph.json`, `questions.json`, `meta.json`, plus optional `mcp_session.json`, `verify_session.json`, `bench.json` and fallback-only `vectors.json`.
After every `data/golmok.rl` change (including receipt writes), run `python -m golmok export`, then `bash scripts/export_browser_store.sh` or `./scripts/export_browser_store.ps1` in the repository root. Commit both exports and `web/public/store/golmok/`, then build. The validator rejects a stale clone.
`scripts/make-mock.mjs` can still write fictional mock files (`"mock": true`) for UI work without the core; do not commit them.

The validator accepts unknown extra fields. A label or relationship type outside the contract list is a warning, not an error.

### bench.json (optional; shape owned by the core contract)

```json
{"contractVersion": 1, "ranAt": "...", "model": "...", "date": "2026-12-11", "client": "Claude Code",
 "checks": ["ongoing", "oldRestaurant", "publicSource", "verified"],
 "questions": [{"id": "b01", "questionEn": "...",
   "without": {"answerText": "...", "score": 0.0, "checks": {"ongoing": false, "oldRestaurant": false, "publicSource": false, "verified": false}},
   "with":    {"answerText": "...", "score": 1.0, "checks": {"ongoing": true,  "oldRestaurant": true,  "publicSource": true,  "verified": true}}}],
 "summary": {"withoutAvg": 0.225, "withAvg": 0.9, "n": 10}}
```
- Round 2 adds an optional third arm `flat` per question (same shape as `with`), `summary.flatAvg`, `arms`, and `notes` (abstention credit, over-answered questions); see `docs/CONTRACT.md`.
- `score` is the share of checks passed (0 to 1).
- A `checks` value of `null` means the check does not apply. Pass counts are computed per check over the non-null values.
- The example pair shown is the first question where `with` scores 1 and `without` scores 0.
- A trailing fenced `json` block in `answerText` is hidden in the UI.

### vectors.json (optional)

Stored embeddings used only in the OPFS-unavailable fallback. The OPFS path never requests this file: native embeddings and vector indexes are already in the clone. The vector example is offered when `meta.indexes` lists a vector index.

```json
{"contractVersion": 1, "model": "...", "dims": 384,
 "vectors": {"Event:seoul-159756": [0.01, ...], "Place:cheongsongok-namdaemun": "<base64 float32 LE>"}}
```
`vectors` may also be a list of `{"id": "...", "embedding": [...]}`. Ids are `graph.json` node ids. Only the fallback sets `n.embedding` and creates
`event_embedding` (filter columns `free, startDate, endDate`) and `place_embedding` (`type, yearsInBusiness`) like `golmok/build.py`.

### Optional fields the UI uses when present (display only)

| Where | Field | Used for |
|---|---|---|
| `answers[].sources[]` | `fields` (string `"a, b"` or array) | Which facts came from this source (receipts panel, sources table) |
| `answers[].sources[]` | `recheckDays`, `forNode` | Re-check period; which path node the source backs |
| `answers[]` | `labelsEn {kind, event, venue, place, course}`, `route`, `status`, `audit` | Answer card labels, `extend_course` route line, `trust_audit` line |
| `questions[]` | `queryFile` | Cypher panel title |
| Source node `props` | `recheckDays`, `kind`, `url` | Re-check period fallback (otherwise 30 days) |
| Place node `props` | `yearsInBusiness`, `licensedSince`, `extraLabels` | "licensed in 1973 (city business licence)"; extra labels (e.g. `Restaurant`) when rebuilding the graph in WASM |
| Any node `props` | `nameEn`, `nameEnSource` (or the older `nameSource`) | English name first; `machine-translated` adds an **MT** badge, `romanized …` a dotted underline; the Korean `nameKo` stays beside it |
| Event node `props` | `kind`, `free` | Card labels |
| `meta.json` | `asOfDate`, `snapshotDate` | Demo date chip and `$date` default; data snapshot chip |
| `bench.json` | `questions[].flat`, `summary.flatAvg`, `arms.{without,flat,with}.{label,description}`, `notes`, arm `feasibleInGraph` | Third arm, arm labels, footnotes |
| `NEAR` props | `walkMin` (or `meters`) | Walk labels |

Dates shaped like `YYYY-MM-DD` in `graph.json` are loaded as Cypher `date` values in the live WASM run. An Event without lat/lon falls back to its `HELD_AT` venue on the map.

## Browser verification

Build, start `npm run preview -- --host 127.0.0.1`, then run:

```powershell
$env:CHROMIUM_PATH = 'C:/path/to/chrome.exe'
$env:RELATE_CLI = 'C:/path/to/relate.exe'
npm run test:browser -- http://127.0.0.1:4173/ C:/path/to/screenshots
```

The test requires installed Chromium and Relate 1.6.0. It compares all seven CLI-exported queries and nine actual console chips, including every row and its order. It also checks Verify query parity, receipt exclusions and the 28-minute alternate route, mobile ordering, console error recovery, real OPFS, labelled fallback and visible checksum failure. It asserts zero page/console errors. Optional output includes two after-fix screenshots and a JSON report. Chromium 160 returned 6/3/10/5/2/3/8 rows for queries 01–07; all matched. Timings vary by machine.

The hero uses an eligible Tonight answer. 01, 02, 05 and the SHORTEST example exclude latest changed/unreachable
events as of `$date`; 05 excludes the start too. A start location may be used after exhibition closing, but is not
promised as a visit. Search/near/vector examples remain exploratory snapshot retrieval. The full graph preserves
excluded nodes. Exclusion subqueries have explicit LIMITs for safe MCP.

At 390 px the headline and visitor answer precede store proof; hash and LSN are under Browser store details.
Verify query parity checks four displayed questions, not all seven files or today's availability. A successful
console table disappears and clears after syntax error or write refusal; a subsequent valid read recovers.

`node scripts/record-receipt-demo.mjs http://127.0.0.1:4173 <outside-git-directory>` records a silent captioned
90-second local demo using real UI actions. Uploading it is a separate release step.

## Social images

`public/og.png` (1200×630, `og:image` and `twitter:image`), `public/thumbnail_1280x720.png` (YouTube, Devpost) and `public/thumbnail_3x2.png` (1200×800, Devpost gallery) are rendered from `scripts/og/template.html` with Playwright: `python scripts/render-og.py`.
`python scripts/shoot_round3.py http://localhost:4173/` takes the review screenshots at 1920, 1366 and 390 px into `screenshots/round3_*.png` (run `npm run preview` first).
