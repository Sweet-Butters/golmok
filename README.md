# Golmok

**Golmok: Seoul tonight, with receipts.**

**Live demo:** https://golmok-seoul.vercel.app (no install; "Run live in your browser" opens a Relate-native clone in
OPFS and runs the same Cypher; "Try your own Cypher" is a read-only console over the same in-browser store,
with examples for a multi-hop path, vector `SEARCH` and full-text `SEARCH`). If the site is down: `cd web && npm ci && npm run build && npm run preview`.

> **Data date.** The event listings are a snapshot of Seoul Open Data (OA-23041) **retrieved 2026-11-04**. The demo
> date is **2026-12-11** (a Friday). Every query takes the date as a `$date` parameter (defaults in
> `queries/params.json`), so you can ask about another day, but the listings will not be newer than the snapshot.

Ask an AI agent what's on in Seoul tonight and where locals eat nearby, and it either guesses or declines.
Golmok puts 209 Seoul Open Data event listings, 90 Seoul places from government licence and tourism records,
walking distances, and the source of every field into one committed Relate file. What the graph gives an agent:

- **A path with a public source on every hop.** Event → venue → a restaurant licensed in 1973, two minutes' walk
  away → the government file each fact came from (`SOURCED_FROM {retrievedOn, fields}`).
- **Multi-hop walks in one Cypher pattern.** "From this exhibition, which other events tonight can I reach on
  foot through decades-old restaurants?" is one quantified path pattern. With flat files an agent has to read every
  record and work out the distances itself. In our multi-hop bench its structured routes passed, at about 1.6 times the cost
  and 1.5 times the time.
- **One `.rl` file, same answers everywhere:** the relate CLI, Relate's MCP server in `--read-only --safe` mode,
  and the browser (Relate WASM) return the same rows for the same query.
- **Re-check with receipts.** `python -m golmok recheck` (or a verifier agent over MCP) fetches the official page
  behind stale facts and adds a `Verification` node per fact in its own transaction, never touching the fact. On
  2026-12-11 it found that the Seoul Plaza concert's page now ends on 2026-10-21 while our snapshot says 12-31; that
  receipt now rides along with "Tonight". Every reader of the same file sees it. [Details](#re-check-with-receipts-an-agent-write-back-loop),
  and [why Relate](#why-relate-not-flat-files-not-a-neo4j-server).
- **A model-free agent path.** Similarity is precomputed as `SIMILAR_TO` edges, so an agent with only Cypher
  over MCP can still follow "more like this".
- **Similar structured-answer scores with the same data in flat files.** 0.9 (graph) vs 0.925 (flat) on 10 one-hop questions,
  and 1.0 vs 1.0 on 4 multi-hop questions (2 runs each). We do not claim the graph is more accurate. On the multi-hop questions
  the graph arm was cheaper and faster ($0.37 vs $0.61 and 35 s vs 52 s per answer, both arms run side by side);
  on the 10 one-hop questions it was not ($3.86 vs $3.69 in total).

If a fact has no open source, it is not in the graph and the agent says it doesn't know.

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

A flat search can find the exhibition or the restaurant. The joins tell you they are 89 m apart, that the
restaurant has a 53-year-old licence, and which government file says so. In the graph they are stored edges; with
flat files the agent has to make each join itself. Our flat-file bench arm (same records, no graph) shows that a
strong model can do that on data this small, with similar structured-answer scores, so the graph's gain here is the shape and
cost of the work, not correctness; see the bench.

### Why a graph, not SQL (or flat files)

Our bench shows the graph is not more *accurate* than the same records as flat files. What it changes is the shape
of the work. The clearest case is an **evening walk** (`queries/05_walk_chain.cypher`): from one event, hop on
foot through restaurants licensed 30+ years ago to other events that are still on that evening (their own schedule
lists that weekday until after 18:00, the same rule as "tonight"), 1 to 3 legs, each walk at most 10 minutes, and
return every hop's source:

```cypher
MATCH p = (start)
      ((a:Event)-[n1:NEAR]->(r:Restaurant)<-[n2:NEAR]-(b:Event)
         WHERE n1.walkMin <= $maxWalkMin AND n2.walkMin <= $maxWalkMin
           AND duration.between(r.licensedSince, day).years >= 30
           AND b.startDate <= day AND day <= b.endDate
           AND split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] <> '-'
           AND (split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] = '?'
                OR split(b.latestTimeByDay, ',')[day.dayOfWeek - 1] > '18:00') …){1,3}
      (end:Event)
...
ORDER BY length(p), total, ids   // ties broken by node ids: CLI, MCP and WASM pick the same path
RETURN [x IN nodes(p) | {id: x.id, receipts: COLLECT { MATCH (x)-[sf:SOURCED_FROM]->(s:Source) RETURN … }}] AS hops
```

The quantified path pattern `( … ){1,3}` repeats a two-relationship leg with its own per-leg filters. In SQL the
same thing is a `WITH RECURSIVE` CTE over a `near(event_id, place_id, walk_min)` table joined to itself through the
place, with a depth counter, an array of visited events to stop cycles, the weekday check repeated on every step,
then a second pass that unnests the path and joins `sourced_from` per hop. That is doable, not impossible; with
flat files and no code, an agent would have to do it by hand. In the graph the leg is written once, as the shape
you mean, and the receipts come along with the path. On the demo date it finds that the 2026 Gwanghwamun Market is
two legs from the Seoul Museum of Art exhibition (via 유림면 → Seoul Plaza concert → 대원집, 23 minutes on foot); no
single leg reaches it. The same query text runs unchanged on the relate CLI 1.6.0, through the MCP server in
`--safe` mode (`scripts/check_mcp.py`), and on `@relate/relate-wasm` 1.6.0 over the native OPFS clone (3 rows
each, same paths in the same order; about 0.2 s natively, 0.5 s in WASM). Honest limits: the graph is small (503 nodes), most questions here are
1–2 hops, and `NEAR` is a precomputed straight-line join (up to 1,000 m) that a SQL table could hold just as well.

**How much multi-hop is there, really? Very little.** On 2026-12-11, 44 of the 209 listed events are within their
dates, 39 list that Friday in their schedule, and 22 are on in the evening. Only 5 of the 39 have a restaurant
licensed 30+ years ago within a 10-minute walk, and those 5 are the only events with any walk chain (SeMA
Seosomun, Seoul Plaza, the Lantern Festival, Gwanghwamun Market, and the Seoul Museum of History, which closes at
18:00 and so can start a chain but is never a stop on one). Exactly one pair needs two legs (SeMA ↔ Gwanghwamun Market) and no chain needs three. The reason is
coverage, not the query: the restaurants come from licence records for five areas only (51 restaurants in
Euljiro, Myeongdong, Namdaemun, Sinchon and Hongdae), while the events are spread over all of Seoul and the
listing is a 2026-11-04 snapshot. The pattern would find more with more areas; this snapshot has one cluster
around City Hall.

## Re-check with receipts (an agent write-back loop)

Our bench says flat files answer as accurately as the graph. What a flat folder cannot do well is take **writes from
an agent while other agents read**, with a record of who checked what. Golmok now does that, in the same file:

```bash
python -m golmok audit                  # before: 209 of 209 event facts are past their 14-day re-check
python -m golmok recheck --limit 3      # fetch the official page of the 3 stalest facts, write one receipt each
python -m golmok receipts               # any read-only opener sees them at once (also queries/07_receipts.cypher)
python -m golmok facts-check --against 052f5bc   # facts before == facts now; only receipts were added
```

- **The model.** A re-check never edits a fact. It adds
  `(:Verification {checkedAt, method, httpStatus, outcome, checker, note, url})-[:VERIFIES]->(fact)` and
  `-[:USED_SOURCE {url}]->(:Source)`, with `outcome` `confirmed`, `changed` or `unreachable`. The trust audit
  (`03_trust_audit.cypher`), "Tonight" (`01`) and the evening walk (`05`) read the **latest** receipt of each fact:
  only `confirmed` makes a fact fresh again; `changed` stays due and is counted on its own.
- **The writer** (`golmok/recheck.py`): fetches each fact's official page with the store closed (robots.txt with
  RFC 9309 longest-match rules, one request per 2 s per host, 15 s timeout, no API key), then opens `data/golmok.rl`
  as the single writer and commits **one transaction per fact** (the commit returns Relate's bookmark, e.g.
  `relate:33`; an error rolls the receipt back). It fingerprints every non-receipt node and relationship before and
  after and stops if they differ.
- **What it found on 2026-12-11** (real run, `culture.seoul.go.kr`): 4 of 5 checked events confirmed (title and
  dates on the official page). One **changed**: the page for "2026 Culture Flows at Seoul Plaza" now lists
  2026-05-06 ~ 2026-10-21, while our 2026-11-04 snapshot says it runs to 2026-12-31. The fact is left as published;
  its receipt says the official page disagrees, and "Tonight" now carries that receipt next to the event
  (`eventCheck`), so an agent can warn instead of sending someone to a finished concert.
- **Single writer, honestly.** Relate's single-file store is **one writer or many readers**. With the default
  per-fact commit the store is locked for about 50 ms per receipt, and 9 of 9 `relate query --read-only` reads made
  during a 3-fact run succeeded. With `--hold-lock` (writer open for the whole run) a second writer gets
  `storage locked` and exit code 5 (the relate CLI's code for a lock conflict; `python -m golmok recheck` returns 5
  too), and so does a read-only opener until the writer closes. Python readers (`golmok.db.open_read_only`) wait up
  to 10 s for a commit to finish.
- **A verifier agent.** `.mcp.verifier.json` opens the store **without** `--read-only` but with `--safe`.
  `VERIFIER_NOTES.md` allows only `CREATE` of receipts. Relate's `--safe` does not refuse `SET` or `DELETE`
  (measured on 1.6.0), so a Claude Code PreToolUse hook (`scripts/verifier_guard.py`) accepts only the exact parameterized
  receipt statement documented in `VERIFIER_NOTES.md` (all values supplied as parameters), and `facts-check` proves afterwards that no
  fact changed. One real session (`scripts/record_verifier_session.sh`, `claude -p`, Claude Sonnet 5.5, **$0.23**,
  31 s, 8 turns) found 3 stale events, fetched each page with `python -m golmok probe`, and wrote 3 `confirmed`
  receipts in 3 `write_cypher` calls. The transcript is `web/public/data/verify_session.json`. Right after it exited,
  the read-only MCP server (`scripts/check_mcp.py`) returned all 8 receipts from `07_receipts.cypher`. The agent never
  tried a forbidden write, so the hook did not fire in that session; `tests/test_recheck.py` tests the hook itself.
- **Limits.** Only event listings are re-checked (they are the only facts past their re-check period), against the
  title and date range on the event's official page; a page that rewords the title shows as `changed`. While the
  verifier session runs it holds the writer lock, so the read-only MCP server cannot start until it exits. A rebuild
  from `data/source` copies the receipts into the new store (`build` → `copy_receipts`).

## Why Relate (not flat files, not a Neo4j server)

The bench shows the graph is not more accurate than flat files on these questions. The reasons we use Relate are
about how the data is kept, shared and updated. Only what we ran is claimed:

| | Golmok on Relate (what we ran) | Same data as flat files | A Neo4j server or Aura |
|---|---|---|---|
| **One file in git** | `data/golmok.rl`, 2.0 MB, committed; clone and query, no server, no build step | Yes, files in git | A running server; a dump can be committed but must be loaded into a server to query |
| **Same Cypher in CLI, MCP and browser** | The `queries/*.cypher` files run unchanged in the `relate` CLI, the MCP server and `@relate/relate-wasm` 1.6.0; rows identical for 01–06, and for 01, 03, 05 and 07 with the receipts loaded (checked in Node) | No query language; each consumer reads and joins the files itself | Same Cypher, but every reader connects to the server |
| **Read-only, safe MCP built in** | `relate serve --mcp stdio --read-only --safe`: no write tool is offered; unbounded reads are refused | An agent gets Read/Grep on the files; nothing bounds a read | A separate MCP server to install and point at the database |
| **Transactional write-back, single-writer lock** | One transaction per receipt, rollback on error (tested); a second writer gets `storage locked`, exit 5 (shown above). Readers are refused while a writer is open, so we commit in ~50 ms slices | Appending to a JSON file has no transaction or lock unless you build one | Transactions too, and readers are not blocked by a writer: a server does this part better |
| **Vector `SEARCH` + traversal in one query** | `04_more_like_this.cypher` and `golmok ask`: vector search with filters inside `SEARCH`, then a walk to restaurants and sources, one statement | No index; the agent compares text itself | Vector indexes exist; on the server |
| **Provenance as graph structure** | `SOURCED_FROM {retrievedOn, fields}` per fact, and receipts as `Verification` nodes linked to fact and source; one statement audits both | A receipts log beside the data, joined by hand | Same model, on the server |
| **Push to Neo4j / Aura** | `relate push` ("Copy a database subgraph into Neo4j/Aura") is in relate 1.6.0: **possible, not used**; we did not test it | — | — |

## Why we built this

We run TripPups, small in-person meetups for foreign visitors in Seoul. In November 2026 we hosted eight visitors across two meetups, and the same problem kept coming up: the event, the venue and the restaurant around the corner are listed separately, mostly in Korean, and nobody can tell which listing is current. One participant found a Korean-only local walking tour only because ChatGPT surfaced it, which showed us that AI agents are already how visitors look for these places. In December we entered the Seoul night-economy hackathon "Dopamine Seoul 24" with GolmokCall, a concept that sends people from night events at DDP to nearby alley shops. Golmok is the data layer that concept was missing: a graph from event to venue to walkable long-running restaurants, where every hop carries the public source it came from, so an agent can answer "Seoul tonight" and show its receipts. For DDP itself the graph holds a real but longer path: the nightly [DDP] Dream in Light show (18:00–22:00) is 882 m in a straight line (about 13 minutes on foot, estimated) from 오장동흥남집 (Ojangdong Heungnamjip, licensed 1968), and three other restaurants in Ojang-dong and Jugyo-dong licensed 1967–1990 are 897–935 m away. No restaurant in our public licence subset (51 restaurants in five areas) is closer to DDP than 882 m.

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
  walking distance and provenance joined together. Search finds each record; the joins and the source of each
  hop are what the graph returns in one query. (With all the records as files, our bench agent made the joins by
  hand with similar structured-answer scores, at higher cost on multi-hop questions.) An agent that cannot say where a fact came
  from cannot be trusted with it.
- **Relationships that matter:** `HELD_AT`, `NEAR {meters, walkMin}`, `IN_DISTRICT`, `HAS_STOP`,
  `SOURCED_FROM {retrievedOn, fields}`, `SIMILAR_TO {score}`.

Four fixed questions show it in the web view (all in `queries/`, all run without an embedding model, all take `$date`):

| Question | Graph path |
|---|---|
| **Tonight:** free events on that evening (by each event's own weekly schedule), plus restaurants licensed 30+ years earlier within a 10-minute walk, at most two per event, with sources | `Kind <-OF_KIND- Event -HELD_AT-> Venue`, `Event -NEAR-> Restaurant`, both `-SOURCED_FROM-> Source` |
| **Extend a course:** what is on this week within a 1,200 m walk of a stop on one of the two walking courses? | `Course -HAS_STOP-> Place`, `point.distance(stop, venue) <= 1200`, `Venue <-HELD_AT- Event` |
| **Trust audit:** how old is each fact, and which are due for a re-check (per source: event listings 14 days, licence records 365, tourism data 180, course curation 365)? | aggregate over `-[:SOURCED_FROM {retrievedOn}]->(Source {recheckDays})` |
| **Evening walk (multi-hop):** from one event, which other events on that evening can I reach on foot through decades-old restaurants (1–3 legs)? | quantified path `((Event)-[:NEAR]->(Restaurant)<-[:NEAR]-(Event)){1,3}`, with `SOURCED_FROM` receipts for every hop |

On 2026-12-11, "Tonight" returns 4 different events (SeMA exhibition until 21:00, Seoul Plaza concert until
19:30, Seoul Lantern Festival and Gwanghwamun Market until 23:00) with 2 restaurants each. "Extend a course"
returns 3 rows (2 distinct events), all in Mapo-gu, 980–1,150 m from a Sinchon or Hongdae course stop; that is all the listing has
within a walk of those stops that week. Two more queries: `04_more_like_this.cypher` (vector `SEARCH` from a stored
embedding) and `06_keyword.cypher` (full-text `SEARCH` on `event_text`, e.g. `$keyword = "축제"`).

## Does it help? Two small benches

**Headline: with the same records, the graph is not more accurate than flat files, on one-hop or multi-hop
questions. Its measured gains are cost and time on multi-hop questions, and the shape of the work.**

### 10 one-hop questions, three arms

`bench/` runs the same 10 questions through Claude Code (`claude -p`, Claude Opus 5.5) in three arms, one run each:
**without** any tools, **with** the `golmok` MCP server, and **flat**: the same records the graph is built from,
as JSON and CSV files the agent can Read and Grep (no graph, no shell, no precomputed distances), with the same
"cite sources, say unknown" rules. Web search and fetch are off in all three. `bench/score.py` checks each answer
against `data/golmok.rl`. Full table and caveats in [bench/results.md](bench/results.md), raw answers in `bench/runs/`.

| Check (10 questions) | Without (no tools) | Flat files (same data) | With Golmok (graph, MCP) |
|---|---:|---:|---:|
| Event is on that day (date range and weekday in its schedule) | 3/10 | 10/10 | 9/10 |
| Restaurant licence date meets the cut-off (in the licence records) | 3/10 | 9/10 | 9/10 |
| Cites a public-sector URL | 0/10 | 10/10 | 10/10 |
| Structured answer passes graph checks | 3/10 | 8/10 | 8/10 |
| Average score (0–1) | 0.225 | 0.925 | 0.9 |
| Total cost / time / turns (10 answers) | $1.99 / 158 s / 37 | $3.69 / 267 s / 54 | $3.86 / 339 s / 83 |

What this shows:
- **Accuracy is about the same with the same data.** Flat files 0.925, graph 0.9: one check apart, within
  noise at n = 10 with one run each. The public data is what turns "I can't check that" into a cited answer; the
  graph is not more accurate. Both data arms ran in round 3 under notes with the same rules (`AGENT_NOTES.md` and
  `bench/flat_notes.md`); the earlier flat run under round-2 notes scored 0.875 and is in git history.
- **Why flat scores 10/10 and the graph 9/10 on "event is on that day".** It is one question, b07, which neither arm
  can answer (no event within 10 minutes of a Sinchon restaurant). The graph arm said no Sinchon event fits but still
  named a restaurant, and a half-answer fails the event check. The flat arm named an event that is on that day but
  too far from its restaurant, so it passes the event check and fails "structured answer passes graph checks". Neither arm is
  better at dates; on an unanswerable question this check rewards naming any event that is on.
- **No cost advantage here.** The graph arm cost $3.86 against $3.69 for flat files and used more turns (83
  against 54). It ran alongside the multi-hop runs, so its time includes that load; [bench/results.md](bench/results.md)
  lists when each arm ran.
- **The without arm's 0.225 is all abstention credit.** It declined all 10; its passes are the 3 questions
  (b06–b08) that the graph cannot answer either, where declining is scored as correct.
- **Both data arms over-answered.** On b06 and b07, which nothing in the graph fits, both the graph arm and the flat
  arm still recommended something, even with "stop when nothing fits" in their notes.
- The checks measure whether a claim traces to a public record in this graph, so they favour the data arms by
  design. Re-score: `python bench/score.py`. Re-run (paid Claude usage, about $4 per arm):
  `python bench/run_bench.py --arms without,with,flat`.

### 4 multi-hop questions, graph vs flat (round 3)

`bench/questions_multihop.json`: questions whose answer is a walking chain, event → restaurant licensed 30+ years
ago → event, each walk within a limit: the fewest-legs route from SeMA Seosomun to Gwanghwamun Market (needs 2
legs), every event reachable in one leg from the Lantern Festival (3), the two same-district events that share an old
restaurant within 5 minutes of both (1 pair), and a route from the DDP light show (none: its nearest old restaurant
is 13 minutes away). Graph and flat arms ran **side by side, same model (Claude Opus 5.5), 2 runs each**, under
notes with the same coverage, date, evening and answer rules (`AGENT_NOTES.md` and `bench/flat_notes.md`). The
scorer finds the true answer by brute force over `NEAR` and checks every stop is a real record, every walk is
within the limit (stated minutes within 1 of the graph's), every stop cites a source of that record, and the answer
is right (including declining on the DDP question).

| Multi-hop (4 questions × 2 runs) | Flat files (same data) | Graph (Golmok, MCP) |
|---|---:|---:|
| JSON stops real / walks within limit / sources / route passes | 8/8 each | 8/8 each |
| Average score (0–1) | 1.0 | 1.0 |
| Per answer: cost / time / turns | $0.61 / 52 s / 4.8 | $0.37 / 35 s / 7.0 |

- **Same structured score: both arms passed every JSON check in both runs.** This does not certify every prose claim.
  In b11, both graph runs and flat r1 say “4 legs” for what the prompt defines as a two-leg event–restaurant–event
  chain; graph r1 and flat r1 also say no two-leg route works. Their JSON routes are valid, so the scorer still
  awards 1.0. A full prose-accuracy audit remains undone. “Flat files lose the joins” is not what we measured.
- **The graph arm cost about 40% less and took about a third less time per answer**, with more but smaller turns
  (a few `LIMIT`ed Cypher queries instead of reading whole files). Same time, same model, 2 runs: a firmer
  comparison than the one-hop cost numbers, but still n = 4.
- Small on purpose and small by necessity: these 4 questions cover most of the multi-hop space this snapshot holds
  (see "How much multi-hop is there" above). On a graph this size, everything fits in a model's context; the cost
  gap is what we would expect to grow with the data, but we did not measure that.

## How it uses Relate

The browser opens a Relate-native clone of `data/golmok.rl` (made by `relate clone`, same checkpoint LSN,
sha256-locked to the committed file) from OPFS with `RelateDb.open`. Relate WASM 1.6.0 cannot open a `.rl`
bundle directly. The clone preserves the indexes, constraints, embeddings and verification receipts; the UI's
**Verify** button compares every exported question's complete rows with the CLI export. If OPFS is unavailable,
the UI explicitly shows **fallback: rebuilt from export**. The OPFS catalog is an undocumented 1.6.0 layout;
the package is pinned to that version.

After every change to `data/golmok.rl`, run `python -m golmok export`, then
`bash scripts/export_browser_store.sh` (Windows: `./scripts/export_browser_store.ps1`) and commit the updated
`web/public/store/golmok/` files. `npm run build` in `web` rejects a stale source hash or any changed native file.

- **Mode:** single file
- **Path to the store:** `data/golmok.rl` (2.0 MB, committed)
- **Why this mode:** the deliverable is one context file an agent can be handed. A single file
  commits cleanly to git, so you can query the graph right after cloning, with no build step and
  no database server to run.
- **Relate features used:**
  - vector `SEARCH` and graph traversal in one Cypher statement, with filters inside `SEARCH`
    (`VECTOR INDEX … WITH [e.free, e.startDate, e.endDate]`);
  - `SEARCH … FOR a.embedding`: a stored vector as the query, so search works with no model at query time;
  - a Cypher 25 quantified path pattern (`((…)-[:NEAR]->(…)<-[:NEAR]-(…)){1,3}`) with per-leg filters, and
    `COLLECT {}` subqueries for per-hop receipts (`05_walk_chain.cypher`);
  - `point()` and `point.distance` to build `NEAR` edges and, at query time, the walk from a course stop to a venue;
  - full-text `SEARCH … FULLTEXT INDEX event_text` as a keyword entry point (`06_keyword.cypher`);
  - query parameters (`$date`, …), unique constraints, `date`/`duration` arithmetic, `date.dayOfWeek`;
  - the built-in MCP server (`relate serve --mcp stdio --read-only --safe`), and the same server without
    `--read-only` for the verifier agent (`.mcp.verifier.json`, `write_cypher` limited by a hook);
  - the Python client `relate-db` 1.6.0: `build` and `recheck` write (explicit transactions, `commit()` bookmarks,
    `rollback()`), everything else opens read-only; the store's single-writer lock (`storage locked`, exit 5).
- **Design choice:** kNN results are materialised as `SIMILAR_TO` relationships at build time.
  The MCP server takes Cypher only, so an agent cannot embed a new question. With `SIMILAR_TO`
  it can still follow semantic similarity in plain Cypher.

### What the graph models

```mermaid
graph LR
  Event -- HELD_AT --> Venue -- IN_DISTRICT --> District
  Event -- OF_KIND --> Kind
  Event -- "NEAR {meters, walkMin} (<= 1,000 m)" --> Place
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
| Venue (one per building) | 143 | | IN_DISTRICT | 143 |
| District | 25 | | OF_KIND | 209 |
| Kind | 9 | | NEAR (≤ 1,000 m) | 910 |
| Place (51 `:Restaurant`, 39 `:Attraction`) | 90 | | IN_AREA | 90 |
| Area | 5 | | PART_OF | 5 |
| Heritage | 1 | | HAS_HERITAGE | 5 |
| Course | 2 | | HAS_STOP | 10 |
| Source | 19 | | SOURCED_FROM | 319 |
| **Total** | **503** | | SIMILAR_TO (top 3) | 897 |
| | | | **Total** | **2,797** |

On top of these facts the store holds re-check receipts: 8 `Verification` nodes with 8 `VERIFIES` and 8
`USED_SOURCE` relationships as of 2026-12-11 (so `python -m golmok stats` prints 511 nodes and 2,813 relationships).

Of the 209 listings, 44 run on 2026-12-11 by date range; the rest have ended or not started (it is a snapshot).
Events carry `latestTimeByDay`, parsed by Golmok from the listing's free-text schedule (weekday and latest time);
queries use it so a Wednesday-only show is not offered on a Friday. The raw `schedule` text stays on the node.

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
python -m golmok query queries/01_tonight.cypher                       # $date defaults to 2026-12-11
python -m golmok query queries/01_tonight.cypher --param date=2026-12-12
python -m unittest -v             # smoke tests and re-check tests (offline; the fetch is mocked)
```

With the `relate` CLI:

```bash
relate query --database data/golmok.rl --read-only --param 'date="2026-12-11"' < queries/01_tonight.cypher
# PowerShell 5.1 drops the inner quotes; write: --param 'date=\"2026-12-11\"'
```

Windows PowerShell (no `<` input redirection):

```powershell
Get-Content -Raw -Encoding UTF8 queries/01_tonight.cypher | relate query --database data/golmok.rl --read-only --param 'date=\"2026-12-11\"'
```

(`relate query` matters: plain `relate --database … < file` prints help and exits 0. `--param` values are JSON, so
a date string needs its quotes; a missing parameter is an error. Each file's parameters are in `queries/params.json`.)
`python -m golmok query` returns the same 8 rows, one field per line. Expected `relate` output (first rows, trimmed):

```
rows[8]{eventId,eventName,event,kind,schedule,runsUntil,venueId,venueName,venue,placeId,restaurant,restaurantKo,restaurantNameSource,years,licensedSince,meters,walkMin,...
  seoul-159756,[SeMA Seosomun] Lynn Hershman Leeson: My [I]s,[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들,exhibition,화-목 10:00~20:00 / 금 10:00~21:00 …,21:00,v_ccb3d259,Seoul Museum of Art Seosomun Main Building,서울시립미술관 서소문본관,cheongsongok-namdaemun,Cheongsongok,청송옥,machine-translated,53,1973-03-03,89,2,...
  seoul-157652,2026 Culture Flows at Seoul Plaza,2026 문화가 흐르는 서울광장,concert,18:00 ~ 19:30,19:30,v_67eebd92,Seoul Plaza,서울광장,yurim-myeon-namdaemun,Yurim Myeon,주식회사 유림면,machine-translated,53,1973-12-10,186,3,...
```

The other queries: `02_extend_course.cypher`, `03_trust_audit.cypher`, `04_more_like_this.cypher` (vector `SEARCH`
from a stored embedding, filtered by date inside the search), `05_walk_chain.cypher` (quantified path pattern) and
`06_keyword.cypher` (full-text `SEARCH`) and `07_receipts.cypher` (re-check receipts). `python scripts/check_mcp.py`
runs all seven through the MCP server in `--safe` mode.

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
         (Event)-[:NEAR 186 m, 3 min]->(Restaurant Yurim Myeon 주식회사 유림면, licensed 1973-12-10, 53 yrs)
   source: https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do (retrieved 2026-11-04)
   source: https://file.localdata.go.kr/file/download/general_restaurants/info?orgCode=3010000 (retrieved 2026-09-12)
```

### Use it from an agent (MCP)

The repo ships `.mcp.json`, so Claude Code started in the repo folder offers the `golmok` server
(the `relate` CLI must be on PATH; if it is not, the server silently fails to start):

```json
{"mcpServers": {"golmok": {"command": "relate",
  "args": ["serve", "--mcp", "stdio", "--database", "data/golmok.rl", "--read-only", "--safe"]}}}
```

**Windows:** the installer puts `relate.exe` in `%LOCALAPPDATA%\Programs\relate`, which a shell opened before the
install does not have on PATH. Open a new terminal, or run `$env:Path += ";$env:LOCALAPPDATA\Programs\relate"`
(PowerShell) before `claude`, or put the full path in `.mcp.json` (`"command": "C:\\Users\\<you>\\AppData\\Local\\Programs\\relate\\relate.exe"`).
The same applies to `python -m unittest`: the two CLI tests are skipped when `relate` is not on PATH.

Or register it yourself: `claude mcp add golmok -- relate serve --mcp stdio --database "$(pwd)/data/golmok.rl" --read-only --safe`.
Tools: `get_schema`, `read_cypher` (no write tool in read-only mode; `read_cypher` takes `parameters`).
What `--safe` refuses, as measured on relate 1.6.0:
- any read that returns rows without `LIMIT`, including grouped aggregates such as `RETURN s.kind, count(*)`;
  only a single whole-result aggregate (`RETURN count(*)`) passes without one;
- `get_schema` with `sample_size: -1` (it reads the whole graph). Call it with `{"sample_size": 0}` (counts only)
  or `{"sample_size": 5}`. The first line of `AGENT_NOTES.md` says exactly this, because in our test runs agents
  tried `-1` first and lost a turn to the refusal.

`CLAUDE.md` loads `AGENT_NOTES.md`, which tells agents these rules, the coverage (Seoul only; restaurants in five
areas; event listings snapshot 2026-11-04; no opening hours, menus, prices or reservations in the graph), to pass
`{"date": "2026-12-11"}` as a parameter, to use the full-text index for keywords, and to stop when nothing fits.

A real recorded session on the current graph is in `web/public/data/mcp_session.json` (`claude -p` with
`.mcp.json`, Claude Sonnet 5.5, $0.21, trimmed only by the converter): asked for every event still on that evening
within walking legs of SeMA Seosomun, the agent writes one quantified path pattern over `read_cypher`, hits an
`apoc` function Relate does not have, drops it, and answers with the same three routes as `05_walk_chain.cypher`
(including the two-leg one to Gwanghwamun Market via 대원집), the source and retrieval date for every stop, and
"opening hours aren't in the graph". To record your own: `scripts/record_mcp_session.sh` (`MODEL=sonnet` to pick a
model).

### Rebuild the graph from source

```bash
pip install -r requirements-embed.txt
python -m golmok build     # data/source/*.json -> data/golmok.rl (about 5 s after the model is cached)
python -m golmok export    # web/public/data/{graph,questions,meta,vectors}.json for the web view
```

The build writes to a temporary store, checks that `SEARCH` finds every vector, copies any re-check receipts from
the old store, closes the writer, then moves the file into place. Readers never share the store with a writer.

## Where the data lives

- `data/golmok.rl` — the single-file Relate store (persistent, committed).
- `data/source/` — the filtered source JSON the store is built from.
- `queries/` — the Cypher for each question; `queries/params.json` — their default parameters.
- `web/public/data/` — JSON exported from the store for the web view (`vectors.json` is used only by the OPFS-unavailable fallback).
- `web/public/store/golmok/` — the committed Relate-native JSON clone, SHA-256 lock and exact CLI query envelopes.
- `data/source/names_en.json` — machine-translated English names (see below).

## What we removed and why

The data was first collected for an earlier project and mixed public records with platform data. A public repo
should only hold what we may republish, so `scripts/export_source.py` keeps a field only when a public-sector
source supplied it. Every remaining fact is linked to its source in the graph:

| Publisher (public) | Source pages/files | `SOURCED_FROM` links | Records backed |
|---|---:|---:|---:|
| Seoul Open Data Plaza (events, OA-23041) | 1 | 209 | 209 |
| LOCALDATA licence files (Ministry of the Interior and Safety) | 3 | 51 | 51 |
| Public Data Portal data.go.kr (TourAPI, century stores) | 3 | 45 | 35 |
| Visit Seoul (Seoul Tourism Organization) | 5 | 6 | 6 |
| Seoul Media Hub | 4 | 4 | 4 |
| VisitKorea (Korea Tourism Organization) | 1 | 1 | 1 |
| Korea Heritage Service | 1 | 1 | 1 |
| Golmok author (the two walking courses: title, theme, stop order; `data/source/courses.json`) | 1 | 2 | 2 |

The 9 Chuncheon and Nami Island places (Gangwon-do, outside Seoul) stay in `data/source/places.json` for the
record but are left out of the graph, so every place in it is in Seoul.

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
data.go.kr / data.seoul.go.kr. No Naver or Kakao fields, photos or personal-contact fields are in the graph dataset. The README separately includes consented project photos described above.
Details, exact license wording and what was excluded: [DATA_SOURCES.md](DATA_SOURCES.md).

## Third-party tools and AI use

- relate-db 1.6.0 and the relate CLI 1.6.0 (Apache-2.0), fastembed 0.9.1 with
  `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0), Python 3.13. Web view:
  `@relate/relate-wasm` 1.6.0, Cytoscape.js, Leaflet with OpenStreetMap tiles, Vite, TypeScript.
- This project was built with significant AI assistance. I used Claude Code (Anthropic) agents to research
  Relate, review the plan, write most of the Python, Cypher and web (TypeScript) code, and draft this README.
- OpenAI Codex assisted with the round-3 red-team audit, verifier-hook hardening, and claim/documentation corrections.
- English names for events, venues and restaurants without an official English name in the public data were
  machine-translated once with `claude -p` (`scripts/translate_names.py`, result committed in
  `data/source/names_en.json`). They are marked `nameEnSource: "machine-translated"` on every node and in the
  web export; attraction names from TourAPI / Visit Seoul are marked `"public source"`. The Korean name (`nameKo`)
  is always kept. I chose the use case,
  designed the graph schema, decided what data to include and exclude, and checked the queries against the
  source data.

## Project timeline and prior work

Golmok is a new project, started on 2026-12-11 KST for this hackathon, inside the submission period. The first
commit is 2026-12-11 11:39 KST. The history is short and dense because Claude Code agents worked in parallel
worktrees (core and web UI) and committed after each working step, and the branches were then merged; many
commits land minutes apart. What existed before is the TripPups data collection, disclosed below.

| | Before (Sept 2026 to early Dec 2026) | Built for this hackathon (from 2026-12-11 KST) |
|---|---|---|
| Code | TripPups (my earlier travel project; separate private repo, TypeScript MCP on Cloudflare) | All code in this repository, written new. No TripPups code copied |
| Data | Collected Sept–Nov 2026 for TripPups from public and platform sources | A filtered, public-source-only subset reused (see "What we removed and why", DATA_SOURCES.md) |
| Graph, queries, MCP setup, bench | — | New |
| Idea | GolmokCall, a concept my team made at the Seoul night-economy hackathon "Dopamine Seoul 24" (December 2026; mock-up with fictional shops, no award claimed) | Golmok is a new implementation built for this contest |

## No paid APIs for core use

Embeddings are computed locally (`paraphrase-multilingual-MiniLM-L12-v2` via fastembed). No API key is
needed to query the committed store, run the web demo, or use the deterministic re-check CLI. Querying the store needs no model at all.
Optional `bench/run_bench.py`, session-recording scripts and name translation call Anthropic through Claude Code
and require the judge’s own authenticated Claude Code account (subscription or API billing). Recorded runs used
Claude Opus 5.5 for the benches and Claude Sonnet 5.5 for the displayed MCP/verifier sessions; no key is committed.
`python bench/score.py` only rescores committed answers and incurs no model cost.

## License

Code: MIT (see `LICENSE`). Data: the terms of each source (see `DATA_SOURCES.md`).
