<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo/golmok-horizontal-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/img/logo/golmok-horizontal-light.png">
    <img src="docs/img/logo/golmok-horizontal-light.png" alt="Golmok" width="320">
  </picture>
</h1>

*Golmok (골목) is Korean for "alley"; a golmok-gil (골목길) is an alley path, where Seoul's long-running local restaurants hide. Our logo traces that path under the evening moon: from an evening event to a local table.*

**Introducing Golmok:** find an evening in Seoul, in English. Explore an event, a long-running local restaurant nearby, and the official sources behind the plan.

**[Try the live site](https://golmok-seoul.vercel.app)** · **[Watch the 1:50 demo](https://youtu.be/7KXCLqRQt8I)** · [Run locally](#setup-and-run) · [Connect an agent](#use-it-from-an-agent-mcp)

![Live site at 1440x900: switching to All of Seoul and choosing Explore around Hongdae pairs Jang Bo-yun's solo exhibition at Gallery Jiha with Janggane Gamjatang, 171 m and 3 estimated walking minutes away, with the event and restaurant licence source links under the pair](docs/img/hero-all-of-seoul-hongdae.gif)

**294 events · 4,247 long-running restaurants in the browser · 109,260 in the full local store · one schema, same Cypher in Python / CLI / MCP / browser**

**See it:** one official-page re-check reroutes the evening, 23 → 28 min. [Watch the replay](#a-receipt-changes-the-answer)

### Built with real travellers

<table>
<tr>
<td width="33%" valign="top"><img src="docs/img/strip-mmca-user-test.jpg" width="100%" alt="Nine people from our community posing in the MMCA Seoul lobby during a test of an earlier Golmok version, 2026-11-22"></td>
<td width="33%" valign="top"><img src="docs/img/strip-rating-4.6.png" width="100%" alt="5 travellers tried the live site: 4.6 out of 5 on Would you use this when travelling in Seoul? Three 5s, two 4s, 2026-12-12 (KST)"></td>
<td width="33%" valign="top"><img src="docs/img/strip-police-campaign.jpg" width="100%" alt="A TripPups member and a local police officer holding a TripPups campaign sign asking foreign visitors to share their inconveniences in Korea"></td>
</tr>
<tr>
<td valign="top"><sub><b>Golmok user test (earlier version)</b>: MMCA Seoul meetup, 2026-11-22</sub></td>
<td valign="top"><sub>Five travellers rated the live site <b>4.6 / 5</b>, 2026-12-12 (KST)</sub></td>
<td valign="top"><sub>Police campaign with our community at Sinchon Station, 2026-11-28 · Contacts at Mapo Police Station encouraged active promotion</sub></td>
</tr>
</table>

We built it because visitors in TripPups, our meetup community of foreign travellers in Seoul, kept telling us about Korean-only booking pages and language barriers. On 2026-12-12 (KST), five TripPups members tried the live site and gave **4.6 / 5** (three 5s, two 4s) to **“Would you use this when travelling in Seoul?”**

Contacts at Mapo Police Station encouraged active promotion, and we are in discussions with the Seoul Metropolitan Government about visitor pilots. Separately, we ran [100 AI-run simulations](#what-we-learned-from-100-travel-scenarios) based on the travellers we met.

![Live site graph view for the Demo answer: the SeMA Seosomun exhibition (Event) is HELD_AT Seoul Museum of Art Seosomun and NEAR Cheongsongok restaurant at a 2-minute estimated walk; the event is SOURCED_FROM Seoul Open Data Plaza and the restaurant from LOCALDATA. Below the graph, a receipt card from the same page with an added label: the Verification that VERIFIES the event's title and dates](docs/img/graph-answer-path.png)

*The answer path from the live site's graph view: Event —NEAR→ restaurant, each —SOURCED_FROM→ its public source. The graph view does not draw Verification nodes, so the receipt card underneath is the same page's receipt panel, stacked into one image with an added `(:Verification)-[:VERIFIES]->(:Event)` label.*

Colours: **amber diamond** = Event · **violet square** = Venue · **rose circle** = restaurant (Place) · **sky-blue tag** = Source. Dimmed nodes are other answers. The **green-edged card** is the Verification receipt (green in the diagrams below), not a graph node.

## Try an evening in Seoul

Open the site and switch to **All of Seoul**. Around Hongdae, Golmok pairs Jang Bo-yun's solo exhibition at Gallery Jiha with Janggane Gamjatang (licensed 1994), **171 m / 3 estimated walking minutes away**. You get a place to start exploring, with sources to check before you go.

![All of Seoul on mobile: Gallery Jiha and Janggane Gamjatang, 171 m apart](docs/screenshots/all-seoul-hongdae.png)

The website runs on a **7.26 MB Relate store in the browser**, with **294 events and the 4,247 long-running restaurants near them**. The full local store holds **109,260 restaurants**; the browser loads the smaller Tonight subset. Both use the same schema and queries. [Scale, selection rules and measurements](docs/scale.md).

The demo uses **2026-12-11**, a fixed date rather than today's live listings. Official source pages may be in Korean. Restaurant hours remain unknown; walking times are estimates, and a licence date does not prove the restaurant has been open ever since. The site starts in **Demo**; re-check receipts and multi-stop walks are only available there.

## Why Golmok?

Seoul has plenty to do. Finding an evening out can still mean piecing together Korean event pages, restaurant listings and dates that no longer agree. We heard about these problems at TripPups meetups, at street events and in our WhatsApp community.

- **A plan you can investigate:** connect an evening event to a nearby restaurant instead of starting with disconnected listings.
- **Sources you can follow:** public records stay attached to the facts they support. Unknown hours, prices and booking requirements remain unknown.
- **Answers that respond to new evidence:** when an official page disagrees with a listing, a re-check receipt changes which events Golmok recommends.
- **Tested with people:** visitors tried an earlier Golmok prototype at MMCA on 2026-11-22 and in Sindang on 2026-11-25. Those records were lost. The rating above, from five travellers who tried the live site, is our current evidence from real users.
- **One graph for people and agents:** the browser, Python, the Relate CLI and read-only MCP run the same Cypher, so an agent can inspect the evidence behind the answer you see.

Our mission is to make Seoul's nights easy to enjoy for every visitor, whatever language they speak. For now, Golmok helps people find things to do. It does not yet solve booking or the need for a Korean phone number.

## A receipt changes the answer

![Replay the re-check on the live site: the 23-minute walk from SeMA Seosomun via the Seoul Plaza concert to Gwanghwamun Market; a Verification receipt attaches to the concert with VERIFIES (changed); the concert stays in the graph, marked; the walk re-routes via the Seoul Lantern Festival and the counter goes from 23 to 28 minutes](docs/img/replay-recheck-23-28.gif)

*On the live site, choose **▶ Replay the re-check** in the orange card.*

An official page for the Seoul Plaza concert disagreed with the stored listing. Golmok kept the original fact and added a receipt recording that disagreement. The concert then dropped out of recommendations, and the walk from SeMA to Gwanghwamun Market changed from **23 to 28 estimated minutes**, via the Lantern Festival.

![When a listing changes, the plan changes: before, an estimated 23-minute walk from an art exhibition via a concert listing to a market; after an official-page disagreement, the concert is excluded and the walk becomes 28 estimated minutes via the Lantern Festival](docs/img/card-listing-changes-23-28.png)

*Simplified: restaurant stops between the events are omitted. [Detailed route with every stop and leg](docs/receipt-route.svg).*

This is a real re-check from the curated demo. The official page itself contains conflicting text, so the receipt records an unresolved disagreement rather than declaring a definitive end date. Queries follow the latest receipt; the original record remains available to inspect. [Write-back policy, locking and reproducible checks](docs/submission-evidence.md#re-check-with-receipts-an-agent-write-back-loop).

## What we learned from 100 travel scenarios

| Real people | AI-run simulations |
|---|---|
| ![Real people: 5 travellers from our meetup community of foreign travellers in Seoul tried the live site and rated it 4.6 out of 5 on the question Would you use this when travelling in Seoul?](docs/img/card-real-people-4.6.png) | ![AI-run simulations: in 100 simulated travellers, 83 found an event-and-restaurant outing candidate for their date and area in the full Seoul-wide store, under broader Tonight rules; not a match to every preference](docs/img/card-ai-simulations-83.png) |

Separately from the five real travellers, an AI agent ran **100 composite travel scenarios** based on the kinds of travellers we met. **83% found event-and-restaurant candidates for their date and area** in a Tonight search of the full local store, which covers all of Seoul. It counts candidates found under broader rules, not satisfaction or a match to every preference.

- **P001 — an exhibition near Euljiro:** for 2026-12-12, the search found exhibition-and-restaurant candidates, including a pair within the scenario's five-minute walking limit.
- **P002 — live music near Hongdae:** for 2026-12-18, it found nearby event-and-restaurant candidates, but they missed the scenario's music interest. A nearby option is only useful if it also fits what someone wants to do.

These are **AI-run simulations, not 100 users or visitor reviews**. They ran across scenario dates on the full local store; the website uses its smaller subset and fixed demo date. The next work is to capture interests and walking limits more reliably, and make official sources easier to read in English. [Full methods, narrower criteria and per-scenario results](docs/personas_100.md) · [Earlier five-scenario walkthrough](docs/user-scenarios.md).

## Why Relate (not flat files, not a Neo4j server)

The event, its venue, nearby restaurants, source records and verification receipts live in **one portable `.rl` file**. An evening walk follows those relationships across several stops and brings each stop's sources with it. A receipt can change the eligible route without replacing the underlying facts.

![Data model: Event HELD_AT Venue, NEAR Restaurant (meters, walkMin), OF_KIND Kind, SIMILAR_TO Event and SOURCED_FROM Source; Restaurant (also labelled Place) SOURCED_FROM Source and IN_AREA Area; Area PART_OF District; Venue IN_DISTRICT District; Verification VERIFIES an Event and USED_SOURCE a Source](docs/img/data-model.svg)

The same Cypher runs in **Python, the Relate CLI, read-only `--safe` MCP and browser WASM**. The browser executes queries against a native store; it is not just displaying precomputed answers. This makes the graph both a traveller-facing tool and a data layer another agent can use.

![Architecture: Seoul Open Data events and LOCALDATA licensed restaurants build one Relate file, data/golmok.rl, read by Python, the relate CLI, read-only --safe MCP and browser WASM; an official-page re-check adds a Verification node and the next query reroutes the walk from 23 to 28 estimated minutes](docs/img/architecture.svg)

**Relate features used** (each in this repository's code):

- [x] **One `.rl` file** holds facts, sources and receipts: [`data/golmok.rl`](data/golmok.rl)
- [x] **Cypher 25 quantified path pattern** for 1–3-leg evening walks: [`queries/05_walk_chain.cypher`](queries/05_walk_chain.cypher)
- [x] **Vector `SEARCH`** over stored event embeddings: [`queries/04_more_like_this.cypher`](queries/04_more_like_this.cypher)
- [x] **Full-text `SEARCH`**: [`queries/06_keyword.cypher`](queries/06_keyword.cypher)
- [x] **`point.distance`** for NEAR edges and walk legs: [`golmok/build.py`](golmok/build.py), [`queries/05_walk_chain.cypher`](queries/05_walk_chain.cypher)
- [x] **MCP with `--read-only --safe`**: [`.mcp.json`](.mcp.json)
- [x] **Relate WASM in the browser** (`@relate/relate-wasm` 1.6.0): [`web/src/relate-worker.ts`](web/src/relate-worker.ts)

A flat-file agent can answer these small questions too. Our benchmarks do not show an overall accuracy advantage: one-hop scores were 0.925 for flat files and 0.9 for graph; multi-hop scores were 1.0 for both, with lower measured cost and latency for graph in that run. Relate's value here is connected queries, evidence that stays with each answer, and one file that runs the same queries everywhere. [Graph patterns](docs/submission-evidence.md#why-a-graph-not-sql-or-flat-files) · [Bench methods and results](docs/submission-evidence.md#does-it-help-two-small-benches) · [Relate implementation](docs/submission-evidence.md#how-it-uses-relate).

## Built from the field

![Redacted TripPups messages about Korean booking, language and phone-number barriers](docs/real_world/whatsapp_foreign_visitors_problems_202611.jpg)

In our TripPups community conversations in November 2026, visitors described Korean-only booking pages, language barriers and services that require a Korean phone number. Golmok starts with one part of that problem: finding something to do and somewhere to eat.

| | |
|---|---|
| ![MMCA Seoul meetup, 2026-11-22](docs/real_world/trippups_meetup_mmca_20261122.jpg) | ![Hongdae street booth, 2026-11-01](docs/real_world/trippups_hongdae_booth_20261101.jpg) |
| **Golmok user test (earlier version)**: MMCA Seoul meetup, 2026-11-22 | **TripPups field work**: Hongdae street booth, 2026-11-01 |
| ![Sindang restaurant owner reviewing the TripPups one-pager](docs/real_world/trippups_sindang_restaurant_owner.jpg) | ![GolmokCall concept with fictional shops](docs/real_world/golmokcall_concept_demo.jpg) |
| **Golmok user test (earlier version)**: Sindang, 2026-11-25 | GolmokCall concept, December 2026: fictional shops |
| ![Foreign-visitor campaign with local police at Sinchon Station](docs/real_world/trippups_police_campaign_sinchon_20261128.jpg) | |
| Police campaign with our community at Sinchon Station, 2026-11-28 | |

All photos are ours and used with the consent of the people shown, including the unblurred faces in the Sinchon campaign photo.

Golmok started during the contest period. An early Golmok prototype was tested with foreign visitors on 2026-11-22 (MMCA meetup) and 2026-11-25 (Sindang); those records were lost. This Relate implementation (this repository) began on 2026-12-11. No prototype code is in this repository. [Prior work and timeline](docs/submission-evidence.md#project-timeline-and-prior-work).

### What's next

We are in discussions with the Seoul Metropolitan Government about visitor pilots. Contacts at Mapo Police Station encouraged active promotion.

Next, we want to observe foreign visitors using All of Seoul at TripPups meetups, record which sources they open using our [validation protocol](docs/user-validation.md), and extend receipts beyond Demo. Golmok can also supply the shared evidence layer for GolmokCall, our earlier night-economy concept with fictional shops.

## Setup and run

**No server, no API key.** Query the committed demo store with Python 3.11+ in three commands; no model download is needed.

```bash
git clone https://github.com/Sweet-Butters/golmok && cd golmok
pip install -r requirements.txt
python -m golmok query queries/01_tonight.cypher --param date=2026-12-11
```

A virtual environment is recommended: `python -m venv .venv`, then `source .venv/bin/activate` (macOS/Linux) or `.venv\Scripts\Activate.ps1` (Windows PowerShell).

[Full setup, CLI and natural-language questions](docs/submission-evidence.md#setup-and-run) · [Build the website](web/README.md) · [Rebuild from source](docs/submission-evidence.md#rebuild-the-graph-from-source).

### Use it from an agent (MCP)

With the Relate CLI installed, the repository's `.mcp.json` serves `data/golmok.rl` read-only with `--safe`. Agents can inspect the schema and run bounded Cypher queries with sources; they cannot write receipts through this connection. [MCP setup, safety rules and recorded session](docs/submission-evidence.md#use-it-from-an-agent-mcp) · [Agent notes](AGENT_NOTES.md).

## Evidence index

The [implementation guide](docs/submission-evidence.md#evidence-index) includes replay commands for the recorded reader, guarded receipt writes and the 23-to-28-minute reroute. It also preserves the full [benchmark methods](docs/submission-evidence.md#does-it-help-two-small-benches), [schema](docs/submission-evidence.md#what-the-graph-models), [data exclusions](docs/submission-evidence.md#what-we-removed-and-why), and [AI-use disclosure](docs/submission-evidence.md#third-party-tools-and-ai-use).

## Limits

Candidates still need checking before a visit. Event schedules are parsed from listing text; walking distances are straight-line estimates; restaurant hours, menus, prices and reservations are absent. Receipt confirmations cover title/date only. The curated Demo has 209 events and 51 restaurants, and its broader source snapshot is older than the Seoul-wide store. [Full scope and limitations](docs/submission-evidence.md#limits) · [Data sources and licences](DATA_SOURCES.md).

## License

Code: MIT ([LICENSE](LICENSE)). Data follows each source's terms ([DATA_SOURCES.md](DATA_SOURCES.md)). Core queries, browser use and deterministic re-checks need no paid API. Optional model-based benchmarks and recordings require the user's own authenticated account; see [cost and AI-use disclosures](docs/submission-evidence.md#no-paid-apis-for-core-use).
