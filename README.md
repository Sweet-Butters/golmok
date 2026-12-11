# Golmok

**Golmok: Seoul tonight, with receipts.**

**Live demo:** https://golmok-seoul.vercel.app (no install; the "Run live in your browser" button runs the same Cypher on Relate WASM)

Ask an AI agent what's on in Seoul tonight and where locals eat nearby, and you get a confident answer you can't check.
Golmok joins 209 Seoul Open Data events, 99 places from government licence and tourism records, walking distances,
and the source of every field into one committed Relate file, so Claude Code answers over Relate's built-in MCP with
a path: event, venue, a restaurant licensed in 1973 two minutes' walk away, and the public record each fact came from.
If a fact has no open source, it is not in the graph and the agent says it doesn't know.
In our 10-question test (Claude Code, one run each), Claude with Golmok cited a public record in 10/10 answers
and every claim checked out against the graph in 8/10; without it (no web access), Claude declined all 10 and cited none.

"Golmok" (골목) means alley, where these places are.

Real public records → one Relate file (`data/golmok.rl`) → wherever the agent asks (Cypher, Python, MCP).

### Why a graph

The first answer to "tonight" joins four relationships around one event, all real records:

```
(Event "[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들", exhibition, free, on 2026-12-11)
  -[:HELD_AT]->     (Venue 서울시립미술관 서소문본관)
(Event)-[:NEAR {meters: 89, walkMin: 2}]->  (Restaurant Cheongsongok 청송옥, licensed 1973-03-03)
  -[:SOURCED_FROM {retrievedOn: 2026-09-12, fields: "license_date, …"}]-> (Source LOCALDATA, Ministry of the Interior and Safety)
(Event)-[:SOURCED_FROM {retrievedOn: 2026-11-04}]-> (Source Seoul Open Data Plaza, OA-23041)
```

A flat search can find the exhibition or the restaurant. Only the joins tell you they are 89 m apart, that the
restaurant has a 53-year-old licence, and which government file says so.

## Why we built this

We run TripPups, small in-person meetups for foreign visitors in Seoul. In November 2026 we hosted eight visitors across two meetups, and the same problem kept coming up: the event, the venue and the restaurant next door are listed separately, mostly in Korean, and nobody can tell which listing is current. One participant found a Korean-only local walking tour only because ChatGPT surfaced it, which showed us that AI agents are already how visitors look for these places. In December we entered the 2026 Seoul Night Economy Hackathon with GolmokCall, a concept that sends people from night events at DDP to nearby alley shops. Golmok is the data layer that concept was missing: a graph from event to venue to walkable long-running restaurants, where every hop carries the public source it came from, so an agent can answer "Seoul tonight" and show its receipts.

| | |
|---|---|
| ![TripPups meetup with foreign visitors at MMCA Seoul, 2026-11-22](docs/real_world/trippups_meetup_mmca_20261122.jpg) | ![TripPups street booth in Hongdae, 2026-11-01](docs/real_world/trippups_hongdae_booth_20261101.jpg) |
| TripPups meetup with foreign visitors, MMCA Seoul (2026-11-22) | TripPups street booth, Hongdae (2026-11-01) |
| ![A long-running restaurant owner in Sindang reading the TripPups one-pager](docs/real_world/trippups_sindang_restaurant_owner.jpg) | ![GolmokCall concept demo (fictional shops)](docs/real_world/golmokcall_concept_demo.jpg) |
| A restaurant owner in Sindang reviewing our one-pager | Our earlier GolmokCall concept (fictional shops); Golmok is a new implementation |

Photos are our own and are used with the consent of the people shown. Next, we will run the "Seoul tonight" query at our TripPups meetups and record which source links visitors actually open before choosing where to eat.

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
| **Extend a course:** what is on this week that fits one of the two walking courses? | `Course -HAS_STOP-> Place -IN_AREA-> Area -PART_OF-> District <-IN_DISTRICT- Venue <-HELD_AT- Event`, or `Course -HAS_STOP-> Place <-NEAR- past Event -SIMILAR_TO-> Event (this week)` |
| **Trust audit:** how old is each fact, and which are due for a re-check (per source: event listings 14 days, licence records 365, tourism data 180)? | aggregate over `-[:SOURCED_FROM {retrievedOn}]->(Source {recheckDays})` |

## Does it help? A 10-question bench

`bench/` runs the same 10 questions through Claude Code (`claude -p`, Claude Opus 5.5) twice: without any MCP
server, and with the `golmok` MCP server. Web search, web fetch, files and shell are off in both. `bench/score.py`
checks each answer against `data/golmok.rl`. Measured on 2026-12-11; full table and caveats in
[bench/results.md](bench/results.md), raw answers in `bench/runs/`.

| Check (10 questions) | Without Golmok | With Golmok |
|---|---:|---:|
| Event is on that day (in the Seoul Open Data listing) | 3/10 | 9/10 |
| Restaurant licence date meets the cut-off (in the licence records) | 3/10 | 9/10 |
| Cites a public-sector URL | 0/10 | 10/10 |
| Every claim checks out against the graph | 3/10 | 8/10 |
| Average score (0–1) | 0.225 | 0.9 |

Without Golmok, Claude declined all 10; its 3 passes are the questions the graph cannot answer either, where
declining counts as correct. The checks measure whether a claim traces to a public record in this graph, so
they favour Golmok by design. Re-score the committed answers: `python bench/score.py`. Re-run the questions
(needs a signed-in `claude` CLI and the `relate` CLI; uses paid Claude usage): `python bench/run_bench.py`.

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
python3 -m venv .venv             # Windows: python -m venv .venv
. .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1 (if blocked: Set-ExecutionPolicy -Scope Process Bypass)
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
`python -m golmok query` returns the same 7 rows, one field per line. Expected `relate` output (first rows, trimmed):

```
rows[7]{eventId,eventName,event,kind,venueId,venueName,venue,placeId,restaurant,restaurantKo,years,licensedSince,meters,walkMin,eventSourceId,eventSource,eventPublisher,eventRetrievedOn,eventFields,placeSourceId,placeSource,placeP,...
  seoul-159756,Exhibition at Seoulsiripmisulgwan Seosomunbongwan,[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들,exhibition,v_8672487c,Seoulsiripmisulgwan Seosomunbongwan,서울시립미술관 서소문본관,cheongsongok-namdaemun,Cheongsongok,청송옥,53,1973-03-03,89,2,,...
  seoul-159756,Exhibition at Seoulsiripmisulgwan Seosomunbongwan,[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들,exhibition,v_8672487c,Seoulsiripmisulgwan Seosomunbongwan,서울시립미술관 서소문본관,jinjuhoegwan-namdaemun,Jinjuhoegwan,진주회관,50,1976-10-20,204,,...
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

A real recorded session (Claude Code → `get_schema` → `read_cypher` ×2 → answer with citations, and "Opening time: unknown" because the graph holds no hours) is in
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

## What we removed and why

The data was first collected for an earlier project and mixed public records with platform data. A public repo
should only hold what we may republish, so `scripts/export_source.py` keeps a field only when a public-sector
source supplied it. Every remaining fact is linked to its source in the graph:

| Publisher (public) | Source pages/files | `SOURCED_FROM` links | Records backed |
|---|---:|---:|---:|
| Seoul Open Data Plaza (events, OA-23041) | 1 | 209 | 209 |
| LOCALDATA licence files (Ministry of the Interior and Safety) | 4 | 56 | 56 |
| Public Data Portal data.go.kr (TourAPI, century stores) | 3 | 51 | 41 |
| Visit Seoul (Seoul Tourism Organization) | 5 | 10 | 8 |
| Seoul Media Hub | 4 | 4 | 4 |
| VisitKorea (Korea Tourism Organization) | 3 | 3 | 3 |
| Chuncheon City | 2 | 2 | 2 |
| Korea Heritage Service | 1 | 1 | 1 |

| Removed | How much (of the 108 original place records) | Why |
|---|---|---|
| Naver Place data: hours, break times, last order, closed days, menus, prices, foreigner-friendliness, tips | 151 source entries | Platform terms do not allow republishing |
| Kakao Map data, including the only coordinates for 12 attractions | 30 source entries | Same; those attractions stay, without a location |
| Records marked `sample` | 7 places | Not verified records |
| Places with no public-sourced name | 2 places | Nothing left to show |
| "Seoul Oraegage" designation (oraegage.co.kr) | 1 designation | Not on the public-domain allow-list |
| Licence management numbers, photos, free-text tips and course notes | all | Not needed; photos carry per-item licences |

So the graph cannot say when a restaurant opens or what it serves. The agent notes (`AGENT_NOTES.md`) tell the
agent to say "unknown" for such facts and give the official URL instead.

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

| | Before the contest | During the contest (2026-12-11–12 KST) |
|---|---|---|
| Code | TripPups (my earlier travel project; separate private repo, TypeScript MCP on Cloudflare) | All code in this repository, written new. No TripPups code copied |
| Data | Collected Sept–Nov 2026 for TripPups from public and platform sources | A filtered, public-source-only subset reused (see "What we removed and why", DATA_SOURCES.md) |
| Graph, queries, MCP setup, bench | — | New |

## No paid APIs

Embeddings are computed locally (`paraphrase-multilingual-MiniLM-L12-v2` via fastembed). No API key is
needed to run anything. Querying the committed store needs no model at all.

## License

Code: MIT (see `LICENSE`). Data: the terms of each source (see `DATA_SOURCES.md`).
