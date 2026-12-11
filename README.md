# Golmok

**Introducing Golmok:** ask what's on in Seoul tonight, and get an answer in English with links to official sources.

**Our mission:** Make Seoul's nights easy to enjoy for every visitor, whatever language they speak.

**The problem:** Seoul's event and restaurant listings are scattered, mostly in Korean, and often out of date. Visitors tell us this at TripPups meetups and in our WhatsApp group.

**What Golmok does:** Ask "what can I do tonight?" and Golmok suggests an evening event and a long-running local restaurant nearby, with official sources. When an official page no longer matches the listing, Golmok records a receipt and suggests another route. In the demo, an outdated concert drops out and the walk to Gwanghwamun Market grows from 23 to 28 estimated minutes. Restaurant hours remain unknown.

**[Live demo](https://golmok-seoul.vercel.app)** · **[Video, 1:54](https://youtu.be/LOFWqSHKsWU)** · [Run locally](#setup-and-run) · [Use it from an agent](#use-it-from-an-agent-mcp)

**Why Golmok?**

- **Built from the field:** Golmok grew out of conversations with foreign visitors at TripPups meetups, Seoul street events and in our WhatsApp community.
- **Tested with people:** Visitors tried an early prototype on Nov 22, 2026 (MMCA) and Nov 25, 2026 (Sindang). Those records were lost. For this build, an AI agent simulated [five visitors](docs/user-scenarios.md) based on them. These are simulations, not measured visitor results. On 2026-12-12, five TripPups members tried the live site and rated "Would you use this when travelling in Seoul?" **4.6 / 5** (three 5s, two 4s).
  We also explored 100 composite travel scenarios based on the travellers we met (**AI-run simulations**). In the broader Seoul-wide store's Tonight search, **83% found event-and-restaurant candidates for their date and area**: [what worked, what needs work, and full results](docs/personas_100.md). This measures candidate discovery, not visitor satisfaction or a match to every personal preference.
- **Real public data:** 209 events from Seoul Open Data and 51 licensed restaurants from LOCALDATA, each linked to its public source; a separate script loads all 109,260 open Seoul restaurants with coordinates into one Relate file with the same schema in about a minute.
- **Check it yourself:** The command line, AI agents (over MCP) and the browser all run the same queries on one Relate file, so you can check any answer.
- **Next, with the city:** We're in talks with the Seoul Metropolitan Government about visitor pilots. Our contacts at Mapo Police Station have encouraged us to actively promote Golmok. The scope of a visitor pilot is still being discussed; no formal partnership or institutional endorsement is claimed.

### All of Seoul, one file

The website starts with the curated **Demo (with receipts)** and has an **All of Seoul** switch. Selecting it loads a **7.26 MB Tonight subset: 294 events and 4,247 long-running restaurants near them**, from public data downloaded on 2026-12-12. These restaurants were licensed at least 30 years before the fixed demo date, 2026-12-11, and each is within 10 estimated walking minutes of an event. Re-check receipts stay demo-only.

The full **109,260-restaurant store** is built locally with `python scripts/build_scale_store.py all`, using the same schema and queries. The website loads the smaller subset, not this full file:

| | Seoul-wide store |
|---|---|
| Data | 109,260 open restaurants with coordinates, including 8,973 licensed 30+ years; 294 current/upcoming events |
| One Relate file | 110,213 nodes, 572,971 relationships; 100.3 MB, built in 63.8 s |
| Tonight query | 237-325 ms, median of five runs on each of four dates, on one Windows laptop |

Over read-only `--safe` MCP, the full Seoul-wide file still answers Tonight and refuses unbounded reads. The website's **All of Seoul → Around Hongdae** query also finds Jang Bo-yun's solo exhibition at Gallery Jiha, then Janggane Gamjatang (licensed 1994), 171 m / 3 estimated walking minutes away on 2026-12-11.

![All of Seoul on mobile: Gallery Jiha paired with Janggane Gamjatang, 171 m away, with demo-only receipts clearly labelled](docs/screenshots/all-seoul-hongdae.png)

The bottleneck is events, not restaurants: Seoul's official listing has 294 current events. [Measurements and details](docs/scale.md). The 100-task coverage harness and per-task results are not in this repository; [docs/scale.md](docs/scale.md#100-task-coverage-demo-store-vs-scale-store) summarises the measured results.

Limits: re-check receipts and multi-stop walks stay in Demo; neither is available in All of Seoul yet. The Tonight subset supports dates through 2026-12-11. Walks use straight-line distances; a licence date is not proof of continuous operation. Restaurant hours remain unknown.

![A verification receipt changes the route from 23 to 28 estimated minutes via the Lantern Festival](docs/receipt-route.svg)

**A receipt changes the answer.** A re-check found that the Seoul Plaza concert's official page now disagrees with our
snapshot. Its receipt excludes the concert, so the SeMA → Gwanghwamun Market walk changes from **23 to 28 estimated
minutes** via the Lantern Festival. The original facts stay unchanged.

**Why Relate:** one committed `.rl` file holds the facts, their sources and the agents' re-check receipts, and the same
Cypher runs on it in Python, the `relate` CLI, read-only `--safe` MCP and the browser (WASM).
[Details](#why-relate-not-flat-files-not-a-neo4j-server) · [Limits](#limits)

## Why we built this

![Redacted TripPups messages about Korean-only booking, language and Korean phone-number barriers](docs/real_world/whatsapp_foreign_visitors_problems_202611.jpg)

Our TripPups WhatsApp community of foreign residents and visitors in Seoul (Nov 2026, redacted): 'the cinema website is all in Korean so I couldn't [book]'; 'language barrier'; 'too many services require a Korean phone number'.

Golmok tackles the first part of this: finding what's on and where to eat, in English, with sources. Booking and Korean phone-number barriers are out of scope for now.

Golmok started during the contest period; this Relate implementation began on 2026-12-11. We claim no measured outcomes from the early visitor tests. The Hongdae booth (2026-11-01) was TripPups field work. All photos are ours and used with the consent of the people shown. Faces in the Sinchon Station police campaign photo (2026-11-28) are left unblurred, with consent.

| | |
|---|---|
| ![TripPups meetup with foreign visitors at MMCA Seoul, 2026-11-22](docs/real_world/trippups_meetup_mmca_20261122.jpg) | ![TripPups street booth in Hongdae, 2026-11-01](docs/real_world/trippups_hongdae_booth_20261101.jpg) |
| Golmok user test (earlier version): TripPups meetup with foreign visitors, MMCA Seoul (2026-11-22) | TripPups field work: street booth, Hongdae (2026-11-01) |
| ![A long-running restaurant owner in Sindang reading the TripPups one-pager](docs/real_world/trippups_sindang_restaurant_owner.jpg) | ![GolmokCall concept demo (fictional shops)](docs/real_world/golmokcall_concept_demo.jpg) |
| Golmok user test (earlier version): a restaurant owner in Sindang reviewing our TripPups one-pager (2026-11-25) | GolmokCall concept (Dec 2026, fictional shops), a future consumer of Golmok's data |
| ![Campaign with local police for foreign visitors, Sinchon Station, 2026-11-28](docs/real_world/trippups_police_campaign_sinchon_20261128.jpg) | |
| Campaign with local police for foreign visitors, Sinchon Station (2026-11-28) | |

The five anonymized composite personas draw on the foreign visitors at our MMCA meetup. In the agent-run scenarios, three returned event-and-restaurant candidates, DDP returned an event only, and Hongdae failed on the curated demo store (demo date 2026-12-11). The website's All of Seoul mode now has a Hongdae answer; see [All of Seoul, one file](#all-of-seoul-one-file). The source pages remain Korean-only, and restaurant hours and booking requirements remain unknown.

[Five-persona summary and run limitations](docs/user-scenarios.md) · [Full CSV](docs/personas.csv).

In December 2026 we also mocked up GolmokCall at the Seoul night-economy hackathon "Dopamine Seoul 24", connecting night events to fictional alley shops. Golmok is the data layer it was missing. For DDP, the nearest long-running restaurant in this subset, Ojangdong Heungnamjip (오장동흥남집, licensed 1968), is 882 m away: about 13 estimated walking minutes, outside Tonight's 10-minute rule.

**What's next**

- Test the website's All of Seoul mode in the visitor pilots we're in talks about with the Seoul Metropolitan Government and Mapo Police Station, starting with its Hongdae answer. Our contacts at Mapo Police Station have encouraged us to actively promote Golmok; the pilot scope is still being discussed, with no formal partnership or institutional endorsement claimed. Extend re-check receipts beyond the curated demo.
- Run the "Seoul tonight" task with foreign visitors at our TripPups meetups and record which sources they open, following the [user validation protocol](docs/user-validation.md).
- Offer Golmok as the shared data layer for GolmokCall at the next Seoul night-economy hackathon (a follow-up to Dopamine Seoul 24), so other teams' agents can query the same receipts.

## Evidence index

After [setup](#setup-and-run), run these from the repository root with the virtual environment active
(`.venv\Scripts\Activate.ps1` on Windows, `source .venv/bin/activate` on macOS/Linux).
No model calls or new official-page checks are needed; guard writes use a disposable copy only.

| Evidence | Command | Inspect |
|---|---|---|
| First result (6 Tonight rows; SeMA → Cheongsongok first) | `python -m golmok query queries/01_tonight.cypher --param date=2026-12-11` | [Canonical Tonight query](queries/01_tonight.cypher) · [live answer](https://golmok-seoul.vercel.app/#explore) |
| Current reader transcript (12 / 28 estimated minutes) | `python scripts/check_recorded_sessions.py reader` | [Unchanged transcript](web/public/data/mcp_session.json) · [recording and its limits](#use-it-from-an-agent-mcp) |
| Guard replay (three allowed writes, refused fact edit; copy 8 → 11 receipts, facts unchanged) | `python scripts/check_recorded_sessions.py guard` | [Replay script](scripts/check_recorded_sessions.py) · [verifier transcript](web/public/data/verify_session.json) · [guard](scripts/verifier_guard.py) |
| Multi-receipt policy regression (including 23 → 28 minute reroute) | `python -m unittest -v tests.test_recheck.CommittedStoreTests` | [Deterministic tests](tests/test_recheck.py) · [copyable ordered exclusion](AGENT_NOTES.md#copyable-canonical-receipt-exclusion) |

### Why a graph

The first answer to "tonight" joins four relationships around one event, all real records:

```
(Event "[SeMA Seosomun] Lynn Hershman Leeson: My [I]s" / 린 허쉬만 리슨: 나의 [나]들, exhibition, free, on 2026-12-11)
  -[:HELD_AT]->     (Venue Seoul Museum of Art Seosomun Main Building / 서울시립미술관 서소문본관)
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

What the graph changes is the shape of the work (see [Limits](#limits) for accuracy). The clearest case is an **evening walk** (`queries/05_walk_chain.cypher`): from one event, hop on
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
two legs from the Seoul Museum of Art exhibition (via Yurim Myeon (유림면) → Lantern Festival → Daewonjip (대원집), 28 estimated minutes on foot); no
single leg reaches it. The same query text runs unchanged on the relate CLI 1.6.0, through the MCP server in
`--safe` mode (`scripts/check_mcp.py`), and on `@relate/relate-wasm` 1.6.0 over the native OPFS clone (2 receipt-aware rows
each, same paths in the same order; timings vary by runtime and cache). Honest limits: the graph is small (503 nodes), most questions here are
1–2 hops, and `NEAR` is a precomputed straight-line join (up to 1,000 m) that a SQL table could hold just as well.

**How much multi-hop is there, really? Very little.** On 2026-12-11, 44 of the 209 listed events are within their
dates, 39 list that Friday in their schedule, and 22 are on in the evening. Before applying receipt exclusions, only 5 of the 39 have a restaurant
licensed 30+ years ago within a 10-minute walk, and those 5 are the snapshot events with any walk chain (SeMA
Seosomun, Seoul Plaza, the Lantern Festival, Gwanghwamun Market, and the Seoul Museum of History, which closes at
18:00 and so can start at that location but is never an evening destination). Seoul Plaza is now excluded by its latest receipt. Exactly one pair needs two legs (SeMA ↔ Gwanghwamun Market) and no chain needs three. The reason is
coverage, not the query: the restaurants come from licence records for five areas only (51 restaurants in
Euljiro, Myeongdong, Namdaemun, Sinchon and Hongdae), while the events are spread over all of Seoul and the
listing is a 2026-11-04 snapshot. The pattern would find more with more areas; this snapshot has one cluster
around City Hall.

## Re-check with receipts (an agent write-back loop)

Golmok keeps provenance and agent-written verification receipts in the same file. Readers and the writer use a
sequential handoff: stop persistent readers, write and close the verifier, then restart readers. Each receipt records
who checked which fields. Flat files could implement a similar log with their own locking and transaction code.

```bash
python -m golmok audit                  # 202 due; 7 title/date confirmations; other fields retain snapshot age
python -m golmok candidates --limit 3    # selection, freshness and retry dates; no fetch
python -m golmok recheck --limit 3      # fetch highest-priority due events eligible to retry; write receipts
python -m golmok receipts               # after writer close; persistent MCP readers must restart
python -m golmok facts-check --against 052f5bc   # facts before == facts now; only receipts were added
```

- **The model.** A re-check never edits a fact. It adds
  `(:Verification {checkedAt, method, httpStatus, outcome, checker, note, url})-[:VERIFIES]->(fact)` and
  `-[:USED_SOURCE {url}]->(:Source)`, with `outcome` `confirmed`, `changed` or `unreachable`. The trust audit
  (`03_trust_audit.cypher`), "Tonight" (`01`) and the evening walk (`05`) read the **latest** receipt of each fact:
  only `confirmed` makes a fact fresh again; `changed` stays due and is counted on its own.
- **Selection and retry.** Only a latest confirmed receipt refreshes title/date freshness. Changed/unreachable
  remain due, with a separate one-calendar-day retry delay; explicit `--ids` overrides it. `candidates` exposes
  `lastAttempt`, `lastConfirmed`, `freshnessOn`, `nextRetry`, `isDue`, and `retryReady`. Audit has 202 due event
  records; one is deferred today, leaving 201 automatic candidates. Rank: active, evening, qualifying nearby
  restaurants (30+ year licence and ≤10 estimated minutes), oldest freshness, id. Coverage is Events only.
- **The writer** (`golmok/recheck.py`): fetches each fact's official page with the store closed (robots.txt with
  RFC 9309 longest-match rules, one request per 2 s per host, 15 s timeout, no API key), then opens `data/golmok.rl`
  as the single writer and commits **one transaction per fact** (the commit returns Relate's bookmark, e.g.
  `relate:33`; an error rolls the receipt back). It fingerprints every non-receipt node and relationship before and
  after and stops if they differ.
- **What it found on 2026-12-11** (real run, `culture.seoul.go.kr`): 4 of 5 checked events confirmed (title and
  dates on the official page). One **changed**: the page for "2026 Culture Flows at Seoul Plaza" now lists
  2026-05-06 ~ 2026-10-21, while our 2026-11-04 snapshot says it runs to 2026-12-31. The fact is left as published;
  its receipt records the unresolved disagreement. Tonight, course extensions, every walk stop and the hero exclude
  latest changed/unreachable events. “Excluded after re-check” reveals the preserved fact and receipt. The official
  page also contains conflicting body text, so we do not claim a definitive real-world end date.
- **Single writer, honestly.** Relate's single-file store is **one writer or many readers**. With the default
  per-fact commit the store is locked for about 50 ms per receipt, and 9 of 9 short-lived `relate query --read-only` reads made
  during a 3-fact run succeeded. With `--hold-lock` (writer open for the whole run) a second writer gets
  `storage locked` and exit code 5 (the relate CLI's code for a lock conflict; `python -m golmok recheck` returns 5
  too), and so does a read-only opener until the writer closes. Python CLI readers wait up to 10 s with exponential backoff (50 ms to 500 ms), then exit 5 with a clear message.
  The stock Relate CLI/MCP do not inherit this wrapper. Stop persistent reader MCP → run and close verifier → restart
  reader MCP. `python scripts/check_lock_handoff.py` verifies this sequential handoff on a disposable copy. The 9/9
  transient reads above are a historical observation, not a concurrent-reader guarantee.
- **A verifier agent.** `.mcp.verifier.json` opens the store **without** `--read-only` but with `--safe`.
  `VERIFIER_NOTES.md` allows only `CREATE` of receipts. Relate's `--safe` does not refuse `SET` or `DELETE`
  (measured on 1.6.0), so a Claude Code PreToolUse hook (`scripts/verifier_guard.py`) accepts only the exact parameterized
  receipt statement documented in `VERIFIER_NOTES.md` (bound value names, types, outcomes and field scope are validated), and `facts-check` detects changes afterwards. This hook is not a database ACL. The re-recorded session (`scripts/record_verifier_session.sh` procedure, `claude -p`, Claude Sonnet 5.5,
  40.1 s, 8 turns) ran on a **disposable store copy** with the current hook. It fetched 3 due events with
  `python -m golmok probe` and created 3 `confirmed` Verification nodes (`seoul-153315`, `seoul-157098`,
  `seoul-157363`), each with `VERIFIES` and `USED_SOURCE` links, in 3 guarded `write_cypher` calls.
  The transcript is `web/public/data/verify_session.json`; its read-back includes 3 older agent receipts too.
  The copy's receipt count rose from 8 to 11; `facts-check --against HEAD` returned `factsUnchanged: true`.
  The published store remains at 8 receipts. All 3 recorded statements pass the current guard; a separate
  fact-edit check exits 2. The session itself attempted no forbidden write. Claude reported $0.2609 usage
  equivalent on the authenticated subscription; this is not an API charge or a new benchmark result.
- **Limits.** Only event listings are re-checked (they are the only facts past their re-check period), against the
  title and date range on the event's official page; a page that rewords the title shows as `changed`. While the
  verifier session runs it holds the writer lock, so the read-only MCP server cannot start until it exits. A rebuild
  from `data/source` copies the receipts into the new store (`build` → `copy_receipts`).

- **Receipt-aware regression, without another model call.** `python -m unittest -v
  tests.test_recheck.CommittedStoreTests` checks that the market path changes from 23 to 28 estimated minutes via the
  Lantern Festival, that changed/unreachable start and intermediate events are excluded, that a later confirmed
  receipt restores eligibility, that future receipts are ignored, and that course extensions follow the same policy.
  All fact fingerprints remain unchanged. This deterministic policy regression is separate from the historical LLM
  scores; no new accuracy or cost result is claimed.

## Why Relate (not flat files, not a Neo4j server)

The reasons we use Relate are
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

## Limits

### Why this data scope

For 'tonight, on foot', Tonight looks for an evening event and a restaurant licensed at least 30 years before the query date within 10 estimated walking minutes. Licence age is a public-record proxy for a long-running restaurant: 45 of the 51 demo restaurants qualify on 2026-12-11, so the 30-year rule is a query filter, not a claim about every place collected. The curated demo starts with TripPups collection in Euljiro, Myeongdong, Namdaemun, Sinchon and Hongdae. The website's All of Seoul switch expands that coverage with a 7.26 MB Tonight subset of 294 events and 4,247 long-running restaurants near them; the full 109,260-restaurant store is built locally with `scripts/build_scale_store.py`. We keep only fields supported by public sources and retain those sources with the facts; hours, menus and prices from platform-only listings were removed, and walks remain straight-line estimates. Hongdae has no Tonight answer in the curated demo on 2026-12-11, but does in All of Seoul. Re-check receipts remain demo-only; extending them to the wider coverage is next.

- **Data.** Demo event snapshot **2026-11-04**; demo date **2026-12-11**, passed as `$date`. 503 fact nodes + 8 verification
  nodes; 51 restaurants in five Seoul areas. All of Seoul uses public data retrieved **2026-12-12**: 294 events and
  4,247 restaurants in the browser subset, with dates limited to 2026-12-11 or earlier. Restaurant hours are unknown.
  Walks use straight-line estimates. Receipts stay demo-only; confirmed receipts check event title/dates only.
- **Verify.** The same Cypher runs in Python, CLI, read-only MCP and the browser. **Verify query parity** compares all
  rows of four displayed questions with the CLI export; it does not certify current event availability. The browser
  opens a Relate-native OPFS clone of `data/golmok.rl`; a labelled export rebuild is the fallback.
  [Browser details](web/README.md).
- **Bench.** The historical benchmark measures structured snapshot answers, not current recommendations: one-hop graph
  0.900 / flat 0.925; multi-hop 1.0 / 1.0. The graph is not more accurate than the same records as flat files. Graph
  cost was lower only in the recorded multi-hop aggregate, under the stated tool restrictions.
  [Results and limits](bench/results.md) · [46-answer prose review](bench/semantic_review.md), including all four b11
  prose failures.
- **Agent sessions.** Both were re-recorded with current notes and guard, separately from the historical bench.
  The verifier's 3 new receipts exist only on its disposable store copy; the published graph is unchanged.
- **Users.** Earlier-version in-person test records were lost. The current build has [5 agent-run composite personas](docs/user-scenarios.md), not measured visitor data: three event-and-restaurant candidates, one event-only result outside the dinner walk rule, and one Hongdae failure on the curated demo store (demo date 2026-12-11). The website's All of Seoul mode does have a Hongdae answer. The [participant protocol](docs/user-validation.md) is the next step.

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

On 2026-12-11, receipt-aware "Tonight" returns 3 different events (SeMA exhibition until 21:00,
Seoul Lantern Festival and Gwanghwamun Market until 23:00), with 2 restaurants each. The disputed concert is excluded. "Extend a course"
returns 3 rows (2 distinct events), all in Mapo-gu, 980–1,150 m from a Sinchon or Hongdae course stop; that is all the listing has
within a walk of those stops that week. Two more queries: `04_more_like_this.cypher` (vector `SEARCH` from a stored
embedding) and `06_keyword.cypher` (full-text `SEARCH` on `event_text`, e.g. `$keyword = "축제"` (festival)).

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
  All four b11 prose answers call a two-leg chain “4 legs”; three also deny a two-leg route. Their JSON routes
  pass, so historical scores stay 1.0. [The separate 46-answer semantic review](bench/semantic_review.md) discloses
  prose failures, constraint failures and licence wording. Current recommendations exclude the disputed concert.
- **Recorded aggregate query-time cost was about 39% lower and time 33% lower for graph** in this tool setup.
  Flat was cheaper on b14 in both runs. Graph had precomputed distances, weekday fields and indexes; flat had raw
  files and Read/Grep/Glob without calculation tools. Preparation cost is excluded. Tokens/cache/tool payloads
  were not recorded. Four questions × two repeats are not eight independent scenarios. Same-derived-table
  flat/SQLite plus calculation-tool controls remain unmeasured; no general graph-versus-SQL claim follows.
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
`python -m golmok query` returns the same 6 rows, one field per line. Expected `relate` output (first rows, trimmed):

```
rows[6]{eventId,eventName,event,kind,schedule,runsUntil,venueId,venueName,venue,placeId,restaurant,restaurantKo,restaurantNameSource,years,licensedSince,meters,walkMin,eve
  seoul-159756,[SeMA Seosomun] Lynn Hershman Leeson: My [I]s,[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들,exhibition,화-목 10:00~20:00 / 금 10:00~21:00 *상세 시간은 홈페이지 참고,21:00,v_ccb3d259,Seoul Museum of Art Seosomun Main Building,서울시립미술관 서소문본관,cheongsongok-namdaemun,Cheongsongok,청송옥,machine-translated,53,1973-
  seoul-159756,[SeMA Seosomun] Lynn Hershman Leeson: My [I]s,[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들,exhibition,화-목 10:00~20:00 / 금 10:00~21:00 *상세 시간은 홈페이지 참고,21:00,v_ccb3d259,Seoul Museum of Art Seosomun Main Bui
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

The question is embedded locally (fastembed, ONNX on CPU), then one Cypher statement runs vector `SEARCH` (date
range, and "free" when the question says free/무료, inside the search) and keeps only events that pass the rules of
"Tonight" (`01`): listed that weekday with a latest time after 18:00, not excluded by a re-check receipt, and with a
restaurant licensed 30+ years before the date within a 10-minute walk. Vector similarity ranks the events inside that
set; the graph decides which events qualify. Real output on 2026-12-11 (top 1 of 3; the other two are Gwanghwamun
Market and the SeMA exhibition, the same three events as `01`; the receipt-excluded Seoul Plaza concert is dropped):

```
Q: "quiet free traditional music tonight"  (date 2026-12-11)
Rules (same as queries/01_tonight): free, open on 2026-12-11, runs past 18:00 that weekday, restaurant licensed 30+ years within 10 min walk, receipt exclusion
Ranked by vector SEARCH similarity inside those rules.

1. 2026 서울빛초롱축제  [festival, free, score 0.641]
   2026-12-11 .. 2027-01-31  (일~목) 18:00 ~ 22:00 / (금~토) 18:00 ~ 23:00
   runs until 23:00 that day
   path: (Event)-[:HELD_AT]->(Venue 청계천)-[:IN_DISTRICT]->(Jongno-gu)
         (Event)-[:NEAR 374 m, 6 min]->(Restaurant La Cantina 라칸티나, licensed 1986-06-25, 40 yrs)
   source: https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do (retrieved 2026-11-04)
   source: https://file.localdata.go.kr/file/download/general_restaurants/info?orgCode=3010000 (retrieved 2026-09-12)
```

On 2026-12-07, before the concert's receipt, the same question returns the Seoul Plaza concert, again the same set as
`01` on that date. If nothing passes the rules (for example `--date 2027-02-01`), `ask` prints "No event matched
tonight's rules on that date." and then a block labelled `FALLBACK (not tonight's answer)`: semantic matches open that
day, receipt exclusion applied, evening and walking distance NOT checked. `--json` separates strict `answers`, older
`semantic_fallback` matches and labelled closest options in `fallback` (with `rule_broken` and sources). Labelled options
are outside the original rules. The ranking is only as good as a small multilingual model on short listing titles.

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
`.mcp.json`, Claude Sonnet 5.5, 47.3 s, $0.224 usage equivalent on the subscription, trimmed only by the converter): asked for every event still on that evening
within walking legs of SeMA Seosomun, the agent writes one quantified path pattern over `read_cypher`, hits an
`apoc` function Relate does not have, drops it, and answers with two destinations, excluding the disputed concert
(including the two-leg, 28 estimated minute route to Gwanghwamun Market via the Lantern Festival and Daewonjip (대원집)), the source and retrieval date for every stop, and
"opening hours aren't in the graph".

The recorded reader answered correctly on the current eight-receipt snapshot. Its ad-hoc receipt lookup was
unordered, so this recording is not evidence for multi-receipt policy; that policy lives in the
[canonical queries](queries/01_tonight.cypher) and [deterministic tests](tests/test_recheck.py).
The transcript is unchanged. [Replay its current-snapshot result](#evidence-index) without a model call.

To record your own: `scripts/record_mcp_session.sh` (`MODEL=sonnet` to pick a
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

**Source links that do not open.** LOCALDATA blocks direct links; the same licence dataset: [data.go.kr/data/15045016](https://www.data.go.kr/data/15045016/fileData.do).
The restaurant licence `Source` nodes keep the `file.localdata.go.kr` download URLs used at collection time (2026-09-12),
and those now return 403 Forbidden to browsers. Two Visit Seoul attraction pages (Hongdae R1 Red Culture Market, R2
Busking Street) now return 404; only place names were taken from them. The stored `Source` nodes are unchanged; the web
UI shows the same note next to these links.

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

Golmok started during the contest period. An early Golmok prototype was tested with foreign visitors on 2026-11-22 (MMCA meetup) and 2026-11-25 (Sindang); those records were lost. This Relate implementation (this repository) began on 2026-12-11. No prototype code is in this repository.

The first commit in this repository is 2026-12-11 11:39 KST. The history is short and dense because Claude Code agents worked in parallel
worktrees (core and web UI) and committed after each working step, and the branches were then merged; many
commits land minutes apart. The reused TripPups data collection and GolmokCall concept are disclosed below.

| | Prior work (Sept 2026 to early Dec 2026) | This Relate implementation (from 2026-12-11 KST) |
|---|---|---|
| Code | TripPups (my earlier travel project; separate private repo, TypeScript MCP on Cloudflare) | All code in this repository, written new. No TripPups code copied |
| Data | Collected Sept–Nov 2026 for TripPups from public and platform sources | A filtered, public-source-only subset reused (see "What we removed and why", DATA_SOURCES.md) |
| Graph, queries, MCP setup, bench | — | New |
| Idea | Golmok's early prototype was tried in November; in December 2026 my team also mocked up GolmokCall at the Seoul night-economy hackathon "Dopamine Seoul 24" (fictional shops, no award claimed) | This Relate implementation provides the data layer GolmokCall needs |

## No paid APIs for core use

Embeddings are computed locally (`paraphrase-multilingual-MiniLM-L12-v2` via fastembed). No API key is
needed to query the committed store, run the web demo, or use the deterministic re-check CLI. Querying the store needs no model at all.
Optional `bench/run_bench.py`, session-recording scripts and name translation call Anthropic through Claude Code
and require the judge’s own authenticated Claude Code account (subscription or API billing). Recorded runs used
Claude Opus 5.5 for the benches and Claude Sonnet 5.5 for the displayed MCP/verifier sessions; no key is committed.
`python bench/score.py` only rescores committed answers and incurs no model cost.

## License

Code: MIT (see `LICENSE`). Data: the terms of each source (see `DATA_SOURCES.md`).
