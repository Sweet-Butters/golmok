# Golmok web UI

Golmok is a Seoul local-context graph: events → venue → walkable long-running (30+ years) restaurants → sources. It lives in one Relate file (`data/golmok.rl`), and AI agents use it through MCP.
This folder is the static site for the graph. The answers it shows are JSON exported from that store by `python -m golmok export`; the site never computes answers itself.
It can also run Cypher in your browser: **Run live** and **Try your own Cypher** rebuild `graph.json` (and, when present, the embeddings in `vectors.json`) in an in-memory Relate database compiled to WebAssembly (`@relate/relate-wasm`, in a Web Worker) and run the same query text with the same parameters (`$date`, `$until`, `$eventId`, `$maxWalkMin`). The browser does not open `data/golmok.rl` itself. Event data is a snapshot retrieved 2026-11-04; the demo date is 2026-12-11.

Stack: Vite + vanilla TypeScript, Cytoscape.js (graph), Leaflet + OpenStreetMap tiles (map). There is no server.

## Run

```bash
cd web
npm install
npm run dev        # http://localhost:5173
npm run build      # validates data, then writes the static site to web/dist/
npm run preview    # serves dist/ on http://localhost:4173
```

`npm run build` runs `scripts/validate-data.mjs` first (prebuild). The build fails if the data does not match `docs/CONTRACT.md`. For example, it fails when a path id is missing from `graph.json`, when a required field is absent, or when a question id is missing.
`dist/` is a plain static folder. On Vercel, set the root to `web`, the build command to `npm run build` and the output folder to `dist`. All asset and data URLs are relative (`base: "./"`).

## Screens

- **Hero**: "Seoul tonight, with receipts.", who it is for (visitors and their AI agents), what it answers and why receipts matter, links to the answer, the console and GitHub. On the right, **what the agent tells a visitor**: the top row of the Tonight query written as plain English, a small path (free exhibition → walk → restaurant with its licence year → source) and links to the Seoul Open Data listing, the event's page on the Seoul culture portal and the licence record. Every fact in it is a field of that exported row. Below it, and chips for the data snapshot date (`meta.snapshotDate`, else the latest event-listing `retrievedOn`), the demo date (`meta.demoDate` / `asOfDate`, a query parameter), counts and the store. A MOCK badge appears only if a file carries `"mock": true`, which the committed real data does not.
- **What's in the graph / what isn't** (under Explore): Seoul only, counts, covered neighbourhoods (`meta.coverage`, else `Area` nodes), the longest `NEAR` walk; no hours, menus, prices or reservations.
- **Question cards** (`tonight`, `extend_course`, `trust_audit`, `walk_chain`): the question in English and Korean, query time and ranked answers. Each answer card shows:
  - the kind in English and the English name (MT badge when machine-translated, dotted underline when romanized), with the Korean original next to it;
  - walk time and "open since YYYY (city business licence)";
  - for `extend_course`, the course stop and the route, either "same district as a stop" or "similar to an event once held next to a stop";
  - for `trust_audit`, the audit line: facts, age and re-check period.
- **Graph**: the answer subgraph, laid out by hop. Clicking an answer lights up its path with animated edges and numbered hop labels such as "② 2 min walk". `SIMILAR_TO` edges are hidden by default, except when they are on the selected path; a checkbox shows them. "Whole graph" shows every node, with the selected path lit.
- **Receipts**: for the selected answer, every source with its publisher, retrieval date and age against that source's re-check period, plus the node it backs. When `sources[].fields` is present, the panel also lists which facts came from that source. Without `fields`, that list is hidden.
- **Map**: the path nodes that have lat/lon, numbered in hop order. Each `NEAR` walk is drawn as an animated line labelled with its walk time.
- **Cypher**: the exact query text, highlighted, with its params and elapsed time. A Copy button copies the query.
  - **▶ Run live in your browser** rebuilds `graph.json` in an in-memory Relate database (`@relate/relate-wasm` 1.6.0, in a Web Worker) and runs the same Cypher with the question's `params`. It shows the live row count and timing next to the exported ones, as measured rather than promised: load time depends on the machine and grows with the graph. The WASM bundle (about 9.5 MB) downloads only on the first click.
- **Try your own Cypher**: an editor over the whole graph on the same WASM store. Example chips: every fixed question, loaded from the exported `questions[].cypher` with its own `params` (so a chip and its question card cannot drift), a `SHORTEST` walk between two old restaurants through events on that evening, a full-text keyword search, "what's near X?", and vector SEARCH when `meta.indexes` lists a vector index. Before the first run, the panel shows the exported result of the selected question. `$date` comes from a date input; the other params of the selected example are bound too. Read-only: statements with write clauses are refused before they run, and the engine runs every statement in read mode. At most 200 rows are shown, a statement stops after 10 s, and errors show Relate's message. Nodes, relationships and paths in the rows are drawn as a graph. The WASM store adds the core's full-text indexes (`event_text`, `place_text`) and a `location` point on every node with lat/lon.
- **Does it help an agent?** (`bench.json`, below Explore): first, **what only the graph gives** (a receipt on every hop, walk chains in one Cypher pattern, one file in CLI, MCP and browser, safe read-only MCP). Then **what we measured**, written from the data: a graph-vs-flat table for the multi-hop set (`multihop`, arms `graph`/`flat`, or ids b11+) and the one-hop set, with average score, cost, time and turns per answer and the number of runs. The text never says the graph is more accurate or cheaper in general; with the current data it says accuracy is equal on multi-hop and as good or slightly better with flat files on one-hop, and that the graph's measured edge is cost and time on multi-hop only. Without a `multihop` section the panel says multi-hop has not been benchmarked. Then the multi-hop questions one by one, and the one-hop arms (Claude alone, flat files, With Golmok) with pass counts per check, per-arm effort, one example answer per arm and footnotes from the core's structured `notes`.
- **Sources & trust audit**: one row per answer, with its sources stacked inside it: publisher (linked), the facts that source supplied, `retrievedOn`, age and status.
- **Agent session**: `mcp_session.json` rendered as a chat, with MCP tool calls and results. Results with `columns`/`rows` show as a table and a schema as a label table; the raw response is folded under "raw response". **▶ Replay** reveals the steps one by one, for filming.
- **How it uses Relate**: the pipeline in six steps, plus facts from `meta.json`.

Keys: `1`–`4` pick a question, `↑` `↓` step through the answers. A deep link such as `#q=trust_audit` opens a question directly.

## Data

The UI reads these files in `web/public/data/` (shapes in `docs/CONTRACT.md`):
`graph.json`, `questions.json`, `meta.json`, plus the optional `mcp_session.json`, `bench.json` and `vectors.json`.
They are real data exported from `data/golmok.rl`. To refresh them: run `python -m golmok export` in the repo root, then `npm run build` (the validator checks the files against the contract).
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

Stored embeddings, so vector `SEARCH` also runs in the browser. The page never requests it on load: the worker fetches it only for a query that uses a vector index or `.embedding`. The vector example is offered when `meta.indexes` lists a vector index.

```json
{"contractVersion": 1, "model": "...", "dims": 384,
 "vectors": {"Event:seoul-159756": [0.01, ...], "Place:cheongsongok-namdaemun": "<base64 float32 LE>"}}
```
`vectors` may also be a list of `{"id": "...", "embedding": [...]}`. Ids are `graph.json` node ids. The browser sets `n.embedding` and creates
`event_embedding` (filter columns `free, startDate, endDate`) and `place_embedding` (`type, yearsInBusiness`) like `golmok/build.py`.

### Optional fields the UI uses when present (display only)

| Where | Field | Used for |
|---|---|---|
| `answers[].sources[]` | `fields` (string `"a, b"` or array) | Which facts came from this source (receipts panel, sources table) |
| `answers[].sources[]` | `recheckDays`, `forNode` | Re-check period; which path node the source backs |
| `answers[]` | `labelsEn {kind, event, venue, place, course}`, `route`, `status`, `audit` | Answer card labels, `extend_course` route line, `trust_audit` line |
| `questions[]` | `queryFile` | Cypher panel title |
| Source node `props` | `recheckDays`, `kind`, `url` | Re-check period fallback (otherwise 30 days) |
| Place node `props` | `yearsInBusiness`, `licensedSince`, `extraLabels` | "open since 1973 (city business licence)"; extra labels (e.g. `Restaurant`) when rebuilding the graph in WASM |
| Any node `props` | `nameEn`, `nameEnSource` (or the older `nameSource`) | English name first; `machine-translated` adds an **MT** badge, `romanized …` a dotted underline; the Korean `nameKo` stays beside it |
| Event node `props` | `kind`, `free` | Card labels |
| `meta.json` | `asOfDate`, `snapshotDate` | Demo date chip and `$date` default; data snapshot chip |
| `bench.json` | `questions[].flat`, `summary.flatAvg`, `arms.{without,flat,with}.{label,description}`, `notes`, arm `feasibleInGraph` | Third arm, arm labels, footnotes |
| `NEAR` props | `walkMin` (or `meters`) | Walk labels |

Dates shaped like `YYYY-MM-DD` in `graph.json` are loaded as Cypher `date` values in the live WASM run. An Event without lat/lon falls back to its `HELD_AT` venue on the map.

## Social images

`public/og.png` (1200×630, `og:image` and `twitter:image`), `public/thumbnail_1280x720.png` (YouTube, Devpost) and `public/thumbnail_3x2.png` (1200×800, Devpost gallery) are rendered from `scripts/og/template.html` with Playwright: `python scripts/render-og.py`.
`python scripts/shoot_round3.py http://localhost:4173/` takes the review screenshots at 1920, 1366 and 390 px into `screenshots/round3_*.png` (run `npm run preview` first).
