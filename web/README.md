# Golmok web UI

Golmok is a Seoul local-context graph: events → venue → walkable long-running (30+ years) restaurants → sources. It lives in one Relate file (`data/golmok.rl`), and AI agents use it through MCP.
This folder is the static site for the graph. It renders JSON files exported from that store and never computes answers itself.
It can also run Cypher in your browser: **Run live** and **Try your own Cypher** rebuild `graph.json` in an in-memory Relate database compiled to WebAssembly (`@relate/relate-wasm`, in a Web Worker). The browser does not open `data/golmok.rl` itself.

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

- **Hero**: "Seoul tonight, with receipts.", who it is for (visitors and their AI agents), what it answers and why receipts matter, links to the answer, the console and GitHub, and chips for the data snapshot date (latest event-listing `retrievedOn`, or `meta.snapshotDate`), the demo date (`meta.asOfDate`, a query parameter), counts and the store. A red MOCK badge appears while the data is mock.
- **What's in the graph / what isn't**: Seoul only, counts, covered neighbourhoods (from `Area` nodes), the longest `NEAR` walk; no hours, menus, prices or reservations.
- **Question cards** (`tonight`, `extend_course`, `trust_audit`): the question in English and Korean, query time and ranked answers. Each answer card shows:
  - the kind in English and the English name (MT badge when machine-translated, dotted underline when romanized), with the Korean original next to it;
  - walk time and "open since YYYY (city business licence)";
  - for `extend_course`, the course stop and the route, either "same district as a stop" or "similar to an event once held next to a stop";
  - for `trust_audit`, the audit line: facts, age and re-check period.
- **Graph**: the answer subgraph, laid out by hop. Clicking an answer lights up its path with animated edges and numbered hop labels such as "② 2 min walk". `SIMILAR_TO` edges are hidden by default, except when they are on the selected path; a checkbox shows them. "Whole graph" shows every node, with the selected path lit.
- **Receipts**: for the selected answer, every source with its publisher, retrieval date and age against that source's re-check period, plus the node it backs. When `sources[].fields` is present, the panel also lists which facts came from that source. Without `fields`, that list is hidden.
- **Map**: the path nodes that have lat/lon, numbered in hop order. Each `NEAR` walk is drawn as an animated line labelled with its walk time.
- **Cypher**: the exact query text, highlighted, with its params and elapsed time. A Copy button copies the query.
  - **▶ Run live in your browser** rebuilds `graph.json` in an in-memory Relate database (`@relate/relate-wasm` 1.6.0, in a Web Worker) and runs the same Cypher. It shows the live row count and timing next to the exported ones. On the real data, all 3 queries return the same number of rows as the export. The engine (9.5 MB) downloads only on the first click; rebuilding the graph takes about 0.4 s and each query a few ms.
- **Try your own Cypher**: an editor over the whole graph on the same WASM store. Example chips: the 3 fixed questions, a multi-hop quantified path, a full-text keyword search, "what's near X?", and vector SEARCH when `vectors.json` is present. Examples read `$date` from a date input. Read-only: statements with write clauses are refused before they run, and the engine runs every statement in read mode. At most 200 rows are shown, a statement stops after 10 s, and errors show Relate's message. Nodes, relationships and paths in the rows are drawn as a graph. The WASM store adds the core's full-text indexes (`event_text`, `place_text`) and a `location` point on every node with lat/lon.
- **Does it help an agent?** (`bench.json`, below Explore): arms left to right are Claude alone (no MCP, no web), the optional **flat** arm (same data as flat files, no graph) and With Golmok. Average score and pass counts per check, one example answer per arm, and footnotes: the checks favour arms that hold the data, the without score is abstention credit when it only comes from questions the graph cannot answer (`feasibleInGraph = 0`), and how often each arm over-answered those. Core `notes` replace the computed footnotes when present.
- **Sources & trust audit**: one row per (answer, source) pair, with the facts that source supplied, its URL, publisher, `retrievedOn`, age and status.
- **Agent session**: `mcp_session.json` rendered as a chat, with MCP tool calls and results. **▶ Replay** reveals the steps one by one, for filming.
- **How it uses Relate**: the pipeline in six steps, plus facts from `meta.json`.

Keys: `1` `2` `3` pick a question, `↑` `↓` step through the answers. A deep link such as `#q=trust_audit` opens a question directly.

## Data

The UI reads these files in `web/public/data/` (shapes in `docs/CONTRACT.md`):
`graph.json`, `questions.json`, `meta.json`, plus the optional `mcp_session.json`, `bench.json` and `vectors.json`.
They are real results exported from `data/golmok.rl` by `python -m golmok export`; rerun it and `npm run build` to refresh.
`node scripts/make-mock.mjs` can still write fictional mock files (marked `"mock": true`, which turns on the MOCK badge and banner) for UI work without the core.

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
- `score` is the share of checks passed (0 to 1).
- A `checks` value of `null` means the check does not apply. Pass counts are computed per check over the non-null values.
- The example pair shown is the first question where `with` scores 1 and `without` scores 0.
- A trailing fenced `json` block in `answerText` is hidden in the UI.

### vectors.json (optional)

Stored embeddings, so vector `SEARCH` also runs in the browser. Without the file the vector example is hidden.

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
