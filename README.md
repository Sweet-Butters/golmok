# Golmok

A one-file graph of Seoul's local events, walkable old restaurants, and the
source behind every fact — ready for AI agents over Cypher and MCP.

"Golmok" (골목) means alley, where these places are.

## Use case

- **Who:** travel-planning agents and the independent travelers they serve.
- **Problem:** "What's on tonight, and where do locals eat nearby?" needs events, places,
  walking distance and provenance joined together. Flat search loses the joins, and an agent
  that cannot say where a fact came from cannot be trusted with it.
- **Relationships that matter:** `HELD_AT`, `NEAR {meters, walkMin}`, `IN_DISTRICT`, `HAS_STOP`,
  `SOURCED_FROM {retrievedOn, fields}`, `SIMILAR_TO {score}`.

Three fixed questions show it (all in `queries/`, all run without an embedding model):

| Question | Graph path |
|---|---|
| **Tonight:** a free exhibition or traditional-music event on 2026-12-11, plus a restaurant licensed 30+ years ago within a 7-minute walk, with sources | `Kind <-OF_KIND- Event -HELD_AT-> Venue`, `Event -NEAR-> Restaurant`, both `-SOURCED_FROM-> Source` |
| **Extend a course:** what is on this week that fits the Sinchon walking course? | `Course -HAS_STOP-> Place <-NEAR- past Event -SIMILAR_TO-> Event (this week) -HELD_AT-> Venue -IN_DISTRICT-> District` |
| **Trust audit:** which facts have not been re-checked in 30 days, and which source do they rest on? | aggregate over `-[:SOURCED_FROM {retrievedOn}]->(Source)` |

## How it uses Relate

- **Mode:** single file
- **Path to the store:** `data/golmok.rl` (1.9 MB, committed)
- **Why this mode:** the deliverable is one context file an agent can be handed. A single file
  commits cleanly to git, so you can query the graph right after cloning, with no build step and
  no database server to run.
- **Relate features used:**
  - vector `SEARCH` and graph traversal in one Cypher statement, with filters inside `SEARCH`
    (`VECTOR INDEX … WITH [e.free, e.startDate, e.endDate]`);
  - `SEARCH … FOR a.embedding`: a stored vector as the query, so search works with no model at query time;
  - `point()` and `point.distance` to build `NEAR` edges;
  - full-text indexes (`event_text`, `place_text`), unique constraints, `date`/`duration` arithmetic;
  - the built-in MCP server (`relate serve --mcp stdio --read-only --safe`);
  - the Python client `relate-db` 1.6.0 (build writes, everything else opens read-only).
- **Design choice:** kNN results are materialised as `SIMILAR_TO` relationships at build time.
  The MCP server takes Cypher only, so an agent cannot embed a new question. With `SIMILAR_TO`
  it can still follow semantic similarity in plain Cypher.

### What the graph models

```mermaid
graph LR
  Event -- HELD_AT --> Venue -- IN_DISTRICT --> District
  Event -- OF_KIND --> Kind
  Event -- "NEAR {meters, walkMin}" --> Place
  Place -- IN_AREA --> Area -- PART_OF --> District
  Place -- HAS_HERITAGE --> Heritage
  Course -- "HAS_STOP {order}" --> Place
  Event -- "SOURCED_FROM {retrievedOn, fields}" --> Source
  Place -- SOURCED_FROM --> Source
  Course -- SOURCED_FROM --> Source
  Event -- "SIMILAR_TO {score}" --> Event
  Place -- SIMILAR_TO --> Place
```

| Node label | Count | | Relationship | Count |
|---|---:|---|---|---:|
| Event | 209 | | HELD_AT | 209 |
| Venue | 182 | | IN_DISTRICT | 182 |
| District | 26 | | OF_KIND | 209 |
| Kind | 9 | | NEAR (≤ 700 m) | 412 |
| Place (54 `:Restaurant`, 45 `:Attraction`) | 99 | | IN_AREA | 99 |
| Area | 6 | | PART_OF | 6 |
| Heritage | 1 | | HAS_HERITAGE | 6 |
| Course | 2 | | HAS_STOP | 10 |
| Source | 23 | | SOURCED_FROM | 336 |
| **Total** | **557** | | SIMILAR_TO (top 3) | 924 |
| | | | **Total** | **2,393** |

Indexes: `event_embedding` and `place_embedding` (vector, 384 dims, cosine), `event_text` and
`place_text` (full-text), and a unique `id` constraint on every label.

## Setup and run

Prerequisites: Python 3.11+ (tested on 3.13), git. Optional: the `relate` CLI 1.6.0
(`irm https://relatedb.ai/install.ps1 | iex` on Windows, `curl -sSfL https://relatedb.ai/install.sh | bash` elsewhere).

```bash
git clone https://github.com/Sweet-Butters/golmok && cd golmok
python -m venv .venv
. .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt   # relate-db only; no model download
python -m golmok stats            # opens data/golmok.rl read-only
python -m golmok query queries/01_tonight.cypher
python -m unittest -v             # smoke tests
```

With the `relate` CLI:

```bash
relate query --database data/golmok.rl --read-only < queries/01_tonight.cypher
```

(`relate query` matters: plain `relate --database … < file` prints help and exits 0.)
Expected output (first rows, trimmed):

```
rows[7]{eventId,event,kind,venueId,venue,placeId,restaurant,restaurantKo,years,licensedSince,meters,walkMin,...}:
  seoul-159756,[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들,exhibition,v_8672487c,서울시립미술관 서소문본관,cheongsongok-namdaemun,Cheongsongok,청송옥,53,1973-03-03,89,2,...,https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do,2026-11-04,...,https://file.localdata.go.kr/file/download/general_restaurants/info?orgCode=3010000,...,2026-09-12
  seoul-159756,...,jinjuhoegwan-namdaemun,Jinjuhoegwan,진주회관,50,1976-10-20,204,3,...
```

The other queries: `02_extend_course.cypher`, `03_trust_audit.cypher`, and `04_more_like_this.cypher`
(vector `SEARCH` from a stored embedding, filtered by date inside the search).

### Natural-language questions (downloads a 0.22 GB model once)

```bash
pip install -r requirements-embed.txt
python -m golmok ask "quiet free traditional music tonight" --date 2026-12-11
```

The question is embedded locally (fastembed, ONNX on CPU), then one Cypher statement runs vector
`SEARCH` (date and "free" filters inside the search) and walks to a nearby old restaurant and the sources.
Real output (trimmed):

```
5. 2026 문화가 흐르는 서울광장  [concert, free, score 0.736]
   2026-05-06 .. 2026-12-31  18:00 ~ 19:30
   path: (Event)-[:HELD_AT]->(Venue 서울광장)-[:IN_DISTRICT]->(Jung-gu)
         (Event)-[:NEAR 186 m, 3 min]->(Restaurant Jusikhoesa Yurimmyeon 주식회사 유림면, licensed 1973-12-10, 53 yrs)
   source: https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do (retrieved 2026-11-04)
   source: https://file.localdata.go.kr/file/download/general_restaurants/info?orgCode=3010000 (retrieved 2026-09-12)
```

### Use it from an agent (MCP)

The repo ships `.mcp.json`, so Claude Code started in the repo folder offers the `golmok` server
(the `relate` CLI must be on PATH):

```json
{"mcpServers": {"golmok": {"command": "relate",
  "args": ["serve", "--mcp", "stdio", "--database", "data/golmok.rl", "--read-only", "--safe"]}}}
```

Or register it yourself: `claude mcp add golmok -- relate serve --mcp stdio --database "$(pwd)/data/golmok.rl" --read-only --safe`.
Tools: `get_schema`, `read_cypher` (no write tool in read-only mode).
`--safe` refuses any `MATCH … RETURN` without `LIMIT` or an aggregate, even from a known node.
`CLAUDE.md` tells agents this, and to use `date('2026-12-11')` as today.

A real recorded session (Claude Code → `get_schema` → `read_cypher` ×2 → answer with citations) is in
`web/public/data/mcp_session.json`. To record your own: `scripts/record_mcp_session.sh`.

### Rebuild the graph from source

```bash
pip install -r requirements-embed.txt
python -m golmok build     # data/source/*.json -> data/golmok.rl (about 5 s after the model is cached)
python -m golmok export    # web/public/data/{graph,questions,meta}.json for the web view
```

The build writes to a temporary store, checks that `SEARCH` finds every vector, closes the writer,
then moves the file into place. Readers never share the store with a writer.

## Where the data lives

- `data/golmok.rl` — the single-file Relate store (persistent, committed).
- `data/source/` — the filtered source JSON the store is built from.
- `queries/` — the Cypher for each question.
- `web/public/data/` — JSON exported from the store for the web view.

## Data sources and licenses

Seoul Open Data Plaza (cultural events, OA-23041, KOGL Type 1), the Ministry of the Interior and Safety
restaurant licence data, Korea Tourism Organization TourAPI, and the SEMAS century-store list, all via
data.go.kr / data.seoul.go.kr. No Naver or Kakao data, no photos, no personal data.
Details, exact license wording and what was excluded: [DATA_SOURCES.md](DATA_SOURCES.md).

## Third-party tools and AI use

- relate-db 1.6.0 and the relate CLI 1.6.0 (Apache-2.0), fastembed 0.9.1 with
  `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0), Python 3.13.
- This project was built with significant AI assistance. I used Claude Code (Anthropic) agents to research
  Relate, review the plan, write most of the Python and Cypher, and draft this README. I chose the use case,
  designed the graph schema, decided what data to include and exclude, and checked the queries against the
  source data.

## Prior work disclosure

All code in this repository was written during the contest period (2026-12-11–12 KST, before the deadline).
The **data** was collected earlier (September–November 2026) for my travel project TripPups. I reused a
filtered subset of that data (see DATA_SOURCES.md). No code from the TripPups repository was copied.

## No paid APIs

Embeddings are computed locally (`paraphrase-multilingual-MiniLM-L12-v2` via fastembed). No API key is
needed to run anything. Querying the committed store needs no model at all.

## License

Code: MIT (see `LICENSE`). Data: the terms of each source (see `DATA_SOURCES.md`).
