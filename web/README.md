# Golmok web UI

Golmok is a Seoul local-context graph: events → venue → walkable long-running (30+ years) restaurants → sources. It lives in one Relate file (`data/golmok.rl`), and AI agents use it through MCP.
This folder is the static site for the graph. The answers it shows are JSON exported from that store by `python -m golmok export`. The "Run live" button (and the Cypher console) also runs Cypher in the browser on Relate WASM: it rebuilds `graph.json` (and, when present, the embeddings in `vectors.json`) in an in-memory Relate store and runs the same query text with the same `$date` parameters. It does not open `data/golmok.rl` itself. Event data is a snapshot retrieved 2026-11-04; the demo date is 2026-12-11.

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

- **Header**: "Golmok: Seoul tonight, with receipts." plus the elevator pitch, and badges for the Relate version, mode, store path and node/relationship counts. (A MOCK badge appears only if a file carries `"mock": true`, which the committed real data does not.)
- **With vs without** (opening view, from `bench.json`): the same questions asked of Claude Code with and without the Golmok MCP server. It shows the average score, pass counts for each check (`ongoing`, `oldRestaurant`, `publicSource`, `verified`) and one example answer pair. A footnote states that the checks favour the Golmok arm by design: they measure checkability, not general knowledge.
- **Question cards** (`tonight`, `extend_course`, `trust_audit`): the question in English and Korean, query time and ranked answers. Each answer card shows:
  - the kind in English and the English or romanized name, with the Korean original next to it;
  - walk time and licence year;
  - for `extend_course`, the course stop and the route, either "same district as a stop" or "similar to an event once held next to a stop";
  - for `trust_audit`, the audit line: facts, age and re-check period.
- **Graph**: the answer subgraph, laid out by hop. Clicking an answer lights up its path with animated edges and numbered hop labels such as "② 2 min walk". `SIMILAR_TO` edges are hidden by default, except when they are on the selected path; a checkbox shows them. "Whole graph" shows every node, with the selected path lit.
- **Receipts**: for the selected answer, every source with its publisher, retrieval date and age against that source's re-check period, plus the node it backs. When `sources[].fields` is present, the panel also lists which facts came from that source. Without `fields`, that list is hidden.
- **Map**: the path nodes that have lat/lon, numbered in hop order. Each `NEAR` walk is drawn as an animated line labelled with its walk time.
- **Cypher**: the exact query text, highlighted, with its params and elapsed time. A Copy button copies the query.
  - **▶ Run live in your browser** loads `graph.json` into an in-memory Relate database (`@relate/relate-wasm` 1.6.0, in a Web Worker) and runs the same Cypher. It shows the live row count and timing next to the exported ones. It reports the measured load and query times next to the exported ones rather than promising a number; load time depends on the machine and grows with the graph (now 503 nodes, 2,797 relationships), and the WASM bundle (about 9.5 MB) downloads only on the first click.
- **Sources & trust audit**: one row per (answer, source) pair, with the facts that source supplied, its URL, publisher, `retrievedOn`, age and status.
- **Agent session**: `mcp_session.json` rendered as a chat, with MCP tool calls and results. **▶ Replay** reveals the steps one by one, for filming.
- **How it uses Relate**: the pipeline in six steps, plus facts from `meta.json`.

Keys: `1` `2` `3` pick a question, `↑` `↓` step through the answers. A deep link such as `#q=trust_audit` opens a question directly.

## Data

The UI reads these files in `web/public/data/` (shapes in `docs/CONTRACT.md`):
`graph.json`, `questions.json`, `meta.json`, plus the optional `mcp_session.json`, `bench.json` and `vectors.json`.
They are real data exported from `data/golmok.rl`. To refresh them: run `python -m golmok export` in the repo root,
then `npm run build` (the validator checks the files against the contract). `scripts/make-mock.mjs` can still write
fictional mock files (`"mock": true`) for UI work without the core; do not commit them.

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

### Optional fields the UI uses when present (display only)

| Where | Field | Used for |
|---|---|---|
| `answers[].sources[]` | `fields` (string `"a, b"` or array) | Which facts came from this source (receipts panel, sources table) |
| `answers[].sources[]` | `recheckDays`, `forNode` | Re-check period; which path node the source backs |
| `answers[]` | `labelsEn {kind, event, venue, place, course}`, `route`, `status`, `audit` | Answer card labels, `extend_course` route line, `trust_audit` line |
| `questions[]` | `queryFile` | Cypher panel title |
| Source node `props` | `recheckDays`, `kind`, `url` | Re-check period fallback (otherwise 30 days) |
| Place node `props` | `yearsInBusiness`, `licensedSince`, `nameEn`, `extraLabels` | Card labels; extra labels (e.g. `Restaurant`) when rebuilding the graph in WASM |
| Event node `props` | `kind`, `free` | Card labels |
| `NEAR` props | `walkMin` (or `meters`) | Walk labels |

Dates shaped like `YYYY-MM-DD` in `graph.json` are loaded as Cypher `date` values in the live WASM run. An Event without lat/lon falls back to its `HELD_AT` venue on the map.
