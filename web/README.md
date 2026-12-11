# Golmok web UI

Golmok is a Seoul local-context graph: events → venue → walkable long-running (30+ years) restaurants → sources. It lives in one Relate file (`data/golmok.rl`), and AI agents use it through MCP.
This folder is the static site for the graph. It only renders JSON files exported from that store. It never talks to Relate and never computes answers itself.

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

- **Header**: title, plus badges for the Relate version, mode, store path and node/relationship counts. A red MOCK badge appears while the data is mock.
- **Question cards** (`tonight`, `extend_course`, `trust_audit`): the question in English and Korean, query time, run time and ranked answers.
- **Graph**: the answer subgraph, laid out by hop. Clicking an answer lights up its path with animated edges and numbered hop labels such as "② 5 min walk". "Whole graph" shows every node, with the selected path lit.
- **Map**: the path nodes that have lat/lon, numbered in hop order. Each `NEAR` walk is drawn as an animated line labelled with its walk time.
- **Cypher**: the exact query text, highlighted, with its params and elapsed time. A Copy button copies the query.
- **Sources & trust audit**: one row per (answer, source) pair, with the URL, publisher, `retrievedOn` and age. A fact is flagged when its source is older than 30 days at the query's `ranAt`.
- **Agent session**: `mcp_session.json` rendered as a chat, with `read_cypher` tool calls and results. **▶ Replay** reveals the steps one by one, for filming.
- **How it uses Relate**: the pipeline in five steps, plus facts from `meta.json`.

Keys: `1` `2` `3` pick a question, `↑` `↓` step through the answers. A deep link such as `#q=trust_audit` opens a question directly.

## Data: from mock to real

The UI reads four files in `web/public/data/` (shape in `docs/CONTRACT.md`):
`graph.json`, `questions.json`, `meta.json`, and `mcp_session.json` (optional).

The files in the repo now are **mock** data, made by `node scripts/make-mock.mjs`. All names in them are fictional, and each file has `"mock": true` at the top level, which turns on the MOCK badge and banner.

To switch to real data:
1. The core runs `python -m golmok export`. It overwrites the four files and leaves out `"mock"` (or sets it to `false`).
2. Run `npm run build`. The validator checks the new files, and the site rebuilds with the real results.

The UI only uses fields defined in the contract. Event coordinates fall back to the `HELD_AT` venue when an Event has no lat/lon. The walk label uses `NEAR.props.walkMin`, or `meters` if `walkMin` is missing.
