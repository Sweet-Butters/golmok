# 100 composite personas — AI-run simulations

> **AI-RUN SIMULATIONS, NOT REAL USERS OR MEASURED VISITOR DATA.** These 100 anonymized composite personas were generated from the kinds of foreign travellers we met at TripPups meetups, street events and our WhatsApp community. An AI agent wrote their questions and ran the software. They are not 100 participants, interviews, survey responses or actual visits.

Our real-user evidence is separate: five TripPups members rated the live site **4.6/5 on 2026-12-12 (KST)**. That rating is not an outcome of these simulations. The earlier [five composites](user-scenarios.md) and [their CSV](personas.csv) are also unchanged.

## What worked, and what needs work

**83% found an outing candidate for their date and area** under broader rules, in a Tonight search of the full store, which covers all of Seoul. It counts candidates found across 100 AI-run scenarios, not a positive-review rate or evidence that every personal preference was met. These queries ran on the full local store across the scenario dates; the website's smaller Tonight subset uses the fixed demo date, 2026-12-11.

- **What worked — P001, an exhibition outing near Euljiro:** for 2026-12-12, the Seoul-wide search found exhibition-and-restaurant candidates, including a pair meeting this scenario's five-minute walking limit. The simulated traveller got a concrete plan to check against public sources, not just a list of unrelated places.
- **What needs work — P002, live music near Hongdae:** for 2026-12-18, the Seoul-wide search found local event-and-restaurant candidates, but they did not match the scenario's music interest. Finding something nearby is useful; matching what the traveller actually wants still needs work.

These are interpretations of the recorded scenario results, not quotations or reviews from real travellers. Restaurant hours, prices and booking remain unknown. The full method and results below include the narrower checks as well as the broader candidate count.

## Method and grounding

**Seed: `20261212014`.** Before observing answers, the agent wrote 100 English intent clauses and used Python `random.Random(seed)` to independently shuffle balanced illustrative region, stay, Korean comfort, meal budget, date and walking-tolerance lists. There is no sampled population and no demographic weighting. The generator and evaluator are committed in [scripts/personas100.py](../scripts/personas100.py); all persona traits, questions and results are in [personas_100.csv](personas_100.csv). Every CSV row repeats the simulation label.

| Motif in CSV | Source-grounded scenario | What is illustrative |
|---|---|---|
| A | MMCA Seoul exhibition meetup on 2026-11-22; returning visitors from a local history walk; one visitor found a Korean-only walk through ChatGPT | Exhibition, cultural outing, traditional music and post-walk discovery variants; no individual is reconstructed |
| B | Hongdae street booth asking foreign visitors which Korean festival they would visit; existing Hongdae and DDP discovery scenarios | Music, festival, light-display and family-party variants; family needs were not measured in the source notes |
| C | WhatsApp difficulty with Korean-only movie booking; existing evening-event-and-dinner scenarios | Other English discovery questions, food preferences, and language-comfort variation; booking success is not assumed |

Grounding inputs were the anonymized `c08_inputs/personas_raw.json`, its `scenario_log.md`, the existing five-persona files, and the local `real_world/README_ko.md` activity summary. Only their scenario motifs were used. No participant names, contact details or private messages were copied. Origin regions (Europe, North America, Asia-Pacific, Latin America), exact stays, language levels, budgets, areas, dates and walking limits are designed test variation, not facts about the people we met. Family needs and specific music preferences are extrapolations from cultural outings, not additional field findings.

There are ten questions in each of ten areas: Euljiro, Myeongdong, Namdaemun, Sinchon, Hongdae, DDP, Itaewon, Gangnam, Seongsu and Jamsil. The first five have restaurant Area nodes in the curated demo; this does not guarantee a Tonight answer. Dates are 2026-12-11/12/13/16/18/19/24/26 and 2027-01-02/08 (ten per date), within the period covered by the stored listings. The fixed list deliberately includes weekdays and weekends. Interests cover exhibition, music, festival, traditional culture, family and food. Meal budgets are KRW 15,000/25,000/40,000; walking tolerances are 5/10/15 minutes. Budget is context only because restaurant prices are absent.

## Run and scoring

Run: **2026-12-12 03:30:27–03:33:20 KST**. Application files match main at `ed77530` (including c12's `daaa044`); evaluator commit `daa96d5`. All **100 CLI calls and 100 scale queries completed without an error**. Both store SHA-256 hashes were identical before and after the read-only run.

Each question was run once in a fresh process, with six concurrent subprocesses, using the main tree's `.venv` Python and its `data/golmok.rl` bytes, with this worktree's pinned source selected through `PYTHONPATH` and Python's safe-path setting:

```powershell
python -m golmok ask "<question>" --date <persona-date> --json
```

The command does not parse a date from English, so `--date` is explicit. `ask` keeps its default **10-minute** walk rule: it does not parse the question's 5/15-minute limit. The evaluator checks the persona's limit afterwards. Each timing is one fresh CLI process, including local embedding model load and closest-option work; it is not an average, a human task-completion time or a speed comparison with the scale query. The local model cache is reused with offline settings; no paid LLM calls were made.

Definitions:

- **Demo strict:** at least one displayed `answers` row matches the requested area under `check_area`, the persona's walking tolerance, and the requested event kind. The command already enforces date, evening, free admission, 30-year licence and receipt rules. Exhibition/festival/traditional map to their event kinds; music accepts concert, classical concert, Korean traditional music or musical/opera. Food means an event-and-dinner pair, not a cuisine or price guarantee. Family suitability is unrecorded and cannot earn a strict match. These are source-supported candidate matches, not confirmed feasible visits; booking, restaurant hours and meal prices remain unknown.
- **Demo with labelled options:** demo strict **or** at least one actual `fallback` object with a nonempty `rule_broken`. The label is **“Closest options (outside tonight's rules)”**. A labelled alternative is not a strict success, may require another area/date or a longer walk, and need not match the persona's interest. An empty labelled section does not count. The older semantic matches in `semantic_fallback` are not counted as closest options.
- **Seoul-wide Tonight:** the unchanged read-only `TONIGHT_NEAR` query used in [scale.md](scale.md), for the same date and a 2 km event radius around the persona's area reference point. It requires a free evening event and a 30+-year licensed restaurant within **10** estimated minutes. It does not enforce interest, family suitability, the persona's 5-minute limit, or semantic question relevance. It returns at most five events, each with its nearest qualifying restaurant. This is broader coverage, not the same success metric as demo strict.

Demo area matching is event-level: an event is associated with an area if it has a qualifying `NEAR` edge to a restaurant in that area, even when `ask` selects a different nearest restaurant. The scale method instead uses event distance from a fixed point. Six reference points are copied from `build_scale_store.py:AREA_POINTS`; four additional approximate station/venue reference points for Myeongdong, Namdaemun, Sinchon and DDP are recorded in the harness. The geography and event snapshots differ, so the columns are not an improvement percentage attributable solely to more restaurants.

## Results

| Scenario group (AI-run simulations) | N | Demo strict | Demo strict or labelled option | Seoul-wide Tonight |
|---|---:|---:|---:|---:|
| **All generated composites** | **100** | **7 / 100** | **57 / 100** | **83 / 100** |
| Euljiro | 10 | 3 | 3 | 10 |
| Myeongdong | 10 | 0 | 10 | 10 |
| Namdaemun | 10 | 4 | 4 | 10 |
| Sinchon | 10 | 0 | 10 | 8 |
| Hongdae | 10 | 0 | 10 | 10 |
| DDP | 10 | 0 | 10 | 10 |
| Itaewon | 10 | 0 | 0 | 5 |
| Gangnam | 10 | 0 | 0 | 1 |
| Seongsu | 10 | 0 | 10 | 9 |
| Jamsil | 10 | 0 | 0 | 10 |

There were **50 cases with a nonempty labelled option** and **80 area warnings**. All 100 commands returned 2–3 Tonight pairs somewhere in the demo, but only 20 had a displayed pair in the requested area; 15 also met the persona's walking limit, and 7 also matched its supported interest. The other 93 must not be described as answered visitor tasks.

The 57 combines 7 strict matches and 50 cases with labelled alternatives; alternatives can still miss the original area, date, walking or interest requirements. It is an option-availability count, not a task-completion rate. The broader Seoul-wide query returned rows for 83 cases; only **32 / 100** also had a displayed event kind and walk distance matching the persona under the same interest evaluator (family suitability remains unknown).

The six-worker CLI batch took **164.6 seconds**. Individual CLI calls under that concurrency had a median of **9.42 s**, range **6.94–13.43 s**, including process and local-model startup. These are observed run timings, not an isolated single-user latency benchmark.

## Top reasons a strict answer was not established

| First unmet check among the 93 non-strict cases | Cases |
|---|---:|
| no displayed Tonight pair in requested demo area | 80 |
| displayed pair exceeds persona walking tolerance | 5 |
| displayed event kind does not match requested interest | 5 |
| family suitability unknown in public-source fields | 3 |

The failure reason column uses a fixed priority: no displayed pair in the requested area, then walking tolerance, then unverified family suitability or event-kind mismatch. It describes the shown results, not an exhaustive proof that the graph has no possible answer. Multiple limits can fail at once. `ask` ranks semantically inside Tonight's rules but does not enforce event-kind or family constraints as hard filters; unrelated Tonight pairs must not be counted as successes for a specific interest.

The Seoul-wide store has different, newer event listings and no verification receipts. A zero-row query means no pair met those query rules in that snapshot and area, not a graph-engine failure. Neither store establishes restaurant opening hours, menus, meal prices, reservation requirements, an English booking flow, or routed walking times. A licence age is not proof of continuous operation by one restaurant or owner.

## Sources and language accessibility

The CSV records every unique dataset source cited in the demo's displayed answers, semantic fallback and labelled closest options, plus separate scale-source columns. Source counts are citations, not pages a visitor opened. The [dated source audit](personas_100_sources.csv) was run once per unique URL through Aside browser snapshots and GETs on 2026-12-12, not repeated 100 times.

Every demo run cited the event dataset and one LOCALDATA licence link: one observed Korean page and one inaccessible source with unknown language. The 83 nonempty Seoul-wide queries cited the two Seoul Open Data pages. “Korean-only” in the CSV means the audited page was in Korean and no English version was verified; it does not mean that no translation exists elsewhere.

Both Seoul Open Data dataset pages (OA-23041 events and OA-16094 restaurant licences) loaded with HTTP 200, Korean interface text and `html lang="ko"`; no English version was verified. The three LOCALDATA file links (`orgCode` 3010000, 3120000, 3130000) redirected to `error.html` and returned HTTP 403. Their source-document language is **unknown**, not verified Korean-only. CSV columns distinguish Korean-only counts from inaccessible/unclassified counts. These dataset pages are not event-specific official pages; the run did not claim to re-check every event detail or repair a source URL.

## What we changed because of it

- The earlier five-persona Hongdae scenario prompted the **area warning in `91620ab`**: recognized areas with no matching answer are called out before results elsewhere. This 100-persona run recorded 80 area warnings; it did not originate the earlier fix.
- **c12's closest-options change (`2928c7f`, JSON contract `daaa044`)** adds explicitly labelled alternatives with the broken rule and sources. It was developed separately before this batch; this run evaluates it without treating alternatives as strict answers. In this batch all 10 DDP and all 10 Hongdae cases received a labelled alternative; none earned a strict answer. DDP can surface an event and a longer restaurant walk without pretending they pass Tonight's limit.
- We added a replayable 100-question corpus, an explicit evaluator, per-row language/accessibility distinctions and this report, then linked it from the README and scenarios page. This makes the limits and the simulation label visible alongside the numbers. The original five personas and the real five-member rating remain separate.
- Remaining product work is to parse or explicitly collect interest and walk constraints, verify family/booking requirements from supported fields, bring broader area coverage to the demo, and make official sources easier to read in English. These are follow-up findings, not implemented changes or measured visitor benefits.

## Reproduce

Run from a worktree containing the pinned application revision and an identical demo-store snapshot. Use an existing local embedding cache; the run refuses to silently replace a different demo store. On the same NTFS volume, the harness links its demo database to the main tree's file and opens it only through the read-only CLI. It hashes both stores before and after to check that neither changed. Raw per-question JSON and the run manifest go to the supplied evidence directory outside Git; they contain only generated scenarios and public-source results.

```powershell
C:\path\to\golmok\.venv\Scripts\python.exe scripts/personas100.py run `
  --main C:\path\to\golmok `
  --scale C:\path\to\golmok\data\scale\golmok_seoul.rl `
  --evidence C:\path\outside-git\persona-evidence
```

`generate` writes the pre-run corpus with the same seed. `run` writes its measured result columns. Check the source audit, which records when each page was checked, before reading the language fields; replaying the graph query does not re-audit external websites. The CSV records the code commit per row; the source hash and store hashes below pin the observed run independently of future changes.

| Reproduction pin | Value |
|---|---|
| Seed | `20261212014` |
| Application base on main | `ed775303a863b65c16c79dcac2951ab558d0e9c5` |
| Evaluator commit | `daa96d5d93fe848b4dda9ca811230f81395bf93b` |
| Evaluator SHA-256 | `5ce6b3452b8eabe58c28033928672151a1b10caeedf3ac62f2826f919f8166a0` |
| Demo-store SHA-256, unchanged | `420f36c54c2c163c2fa8fb1e80eddc51c4095be42ecbfe4505a0b87998d1f308` |
| Scale-store SHA-256, unchanged | `5988a47b1f886fcfe3560c6806af596bd0868d0dd1dd8b5fdf06e36d4ab9a45d` |
| TONIGHT_NEAR query SHA-256 | `b1083c1ff40a118b1d3f82221b1fc237aebd022653e4747ad2ea8baff691f027` |
| Scale reader | One process, one read-only connection, 100 queries |
| CLI workers | 6; one fresh process per question |
