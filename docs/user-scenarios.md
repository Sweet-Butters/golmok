# User scenarios on the current build (agent-run)

> 5 anonymized composite personas based on the foreign visitors at our TripPups meetup (2026-11-22). Every task was run by an AI agent on the current build on 2026-12-12; scenario results, not measured visitor data. The in-person tests' records were lost.

## Five personas from our TripPups meetup

The five composites draw on the 5 foreign visitors at the MMCA Seoul meetup. Origin region, length of stay, Korean level and persona-specific locations are illustrative, not participant measurements. No row represents an identified person. The AI agent ran each task once at about 01:38–01:41 KST on 2026-12-12 against the [live site](https://golmok-seoul.vercel.app) or repository CLI. These single runs on one machine/network are not averages, a visitor success rate or evidence of actual visits. No paid model calls were made.

| Persona | Illustrative task | Interface | Outcome | First answer | Event → restaurant (estimated walk) | Sources opened / HTTP OK / Korean-only | Main friction |
|---|---|---|---|---:|---|---|---|
| P1 | Returning meetup visitor leaving MMCA Seoul | Desktop 1440 × 900 | Candidate pair | 5.84 s | Seoul Lantern Festival → La Cantina (6 min) | 4 / 3 / 3 | MMCA is not in graph; fixed demo date; LOCALDATA 403 |
| P2 | Short-stay visitor avoiding Korean-only booking | Phone 390 × 844 + console | Candidate pair; booking unknown | 4.40 s | SeMA Seosomun exhibition → Cheongsongok (2 min) | 4 / 3 / 3 | Korean-only page cannot establish booking requirements; exhibition is for the fixed Friday demo date |
| P3 | Resident asking an AI agent about Gwanghwamun | CLI `ask --json` | Candidate pair | 2.68 s | Gwanghwamun Market → Daewonjip (10 min) | 3 / 2 / 2 | JSON gives dataset URL, not event page; restaurant hours unknown |
| P4 | Resident staying in Hongdae | Phone + console + CLI | **No Hongdae answer in the curated demo store (demo date 2026-12-11)** | n/a | None in the demo store; the separate Seoul-wide store has a Hongdae pair | 4 / 3 / 3 | Curated demo store (demo date 2026-12-11): Hongdae search returned 0 rows; the original `ask` run returned Cheonggyecheon without a warning; fixed in `91620ab`, prompted by this scenario test: it now warns that the demo store has no Hongdae answer before showing other areas; the separate Seoul-wide store has a Hongdae pair |
| P5 | Short-stay visitor in Sindang near DDP | CLI + follow-up queries | **Event only; dinner rule unmet** | 3.10 s* | DDP Dream in Light → nearest Ojangdong Heungnamjip (13 min; **outside** 10-minute limit) | 2 / 2 / 2 | `ask` ignores DDP; keyword and ad-hoc query needed |

Full source-derived rows: [personas.csv](personas.csv). `answered=y` means the agent obtained an answer, including the partial P5 result; it does not mean the whole visitor task was completed. `would_go` is an illustrative agent judgment, not a visitor's stated intention. Demographics marked "illustrative" in the CSV were not measured.

*Timing definitions:* browser timings run from navigation to the first displayed answer; CLI timings include process start-up. P5's 3.10 s is the supplied sum of `ask` (2.81 s, wrong location) and the keyword query (0.29 s), excluding the subsequent nearest-restaurant query, so it is not full task completion time. P4's unrelated Tonight cards in the curated demo store (demo date 2026-12-11) loaded in 0.79 s but did not answer Hongdae; its scoped first-answer time is n/a. The separate Seoul-wide store does have a Hongdae answer. Do not rank these mixed-interface timings as a speed benchmark.

`sources_opened` counts link checks; `sources_ok` counts HTTP 200 responses, not fact verification or language accessibility. Every source page that opened in these five runs declared Korean (`lang="ko"`). The LOCALDATA download link returned 403; the public [licence dataset page](https://www.data.go.kr/data/15045016/fileData.do) opened. A source attached to a node is not a guarantee that its current URL works.

The live site's fixed demo date was 2026-12-11, while the agent ran on 2026-12-12. P2's SeMA choice is not a Saturday Tonight recommendation. The agent's CLI cross-check for P1 also returned the Lantern Festival on the run date. Walking minutes are straight-line estimates; restaurant hours are unknown. These are candidates to check, not confirmed feasible visits. The [participant protocol](user-validation.md) is still pending.

## Evidence labels and next checks

At MMCA Seoul (2026-11-22) and in Sindang (2026-11-25) we ran in-person user tests of an earlier version of Golmok. Those records were lost, so we claim no measured outcomes. The Hongdae booth (2026-11-01) was TripPups field work. All photos are ours and used with the consent of the people shown. Faces in the Sinchon Station police campaign photo (2026-11-28) are left unblurred, with consent.

**Why this data scope.** For 'tonight, on foot', Tonight looks for an evening event and a restaurant licensed at least 30 years before the query date within 10 estimated walking minutes. Licence age is a public-record proxy for a long-running restaurant: 45 of the 51 restaurants qualify on 2026-12-11, so the 30-year rule is a query filter, not a claim about every place collected. TripPups collection provides a focused starting point in Euljiro, Myeongdong, Namdaemun, Sinchon and Hongdae rather than Seoul-wide restaurant coverage. We keep only fields supported by public sources and retain those sources with the facts; hours, menus and prices from platform-only listings were removed, and walks remain straight-line estimates. In the curated demo store, Hongdae has no Tonight answer on the demo date (2026-12-11). The separate Seoul-wide store does have one (see [scale.md](scale.md)); the next step is to bring that coverage to the demo and the website.

The next real-participant protocol will record anonymous task outcomes and source openings. We are in discussions with the Seoul Metropolitan Government about Seoul night-economy programs, and with Mapo Police Station about a visitor pilot in Hongdae at night. No agreement or endorsement yet. The aim is to offer event and restaurant candidates with sources at help points and campaigns; restaurant hours remain unknown.

## Supplementary earlier walkthrough logs (3 tasks, not additional personas)

The three detailed logs below were collected earlier on 2026-12-12 (about 01:10–01:30 KST), before the five-persona rerun above. They retain their original timings and screenshots for context; they are not three extra personas or additional visitor observations. Later presentation fixes are identified at the end.

## 1. Visitor leaving MMCA Seoul, desktop

**Persona.** A visitor from abroad who has just left a gallery in central Seoul in the late afternoon. Reads English,
not Korean. **Task:** "A free evening event tonight and a long-running restaurant within a short walk, with sources I
can check."

**Steps and what happened**

1. Opened the live site at 1440 × 900. The "What the agent tells a visitor" card appeared **0.85 s** after navigation
   started and the first ranked answer **0.89 s** after. No console errors.
   ![Hero with the agent card](user-scenarios/s1-1-hero-desktop.jpg)
2. Read question 1, *Tonight*: 6 answers in 3.43 ms. The header says **Fri, 11 Dec 2026 · for date ($date)**. The run
   was on Sat 12 Dec, so the panel shows the previous evening. The badge says it is a query parameter, not today, but a
   visitor could miss that.
   ![Tonight answers](user-scenarios/s1-2-tonight-answers-desktop.jpg)
3. Clicked answer 3, *2026 Seoul Lantern Festival* (free, until 23:00) → *La Cantina* (licensed 1986, 6 min estimated
   walk). The graph, the "Latest re-check per fact" receipt and the map with the walking hop updated together.
   ![Receipt and map for answer 3](user-scenarios/s1-3-receipt-and-map-desktop.jpg)
4. Opened the links on the receipt:

   | Link | Result |
   |---|---|
   | Official source ↗ (culture.seoul.go.kr, cultcode 159958) | HTTP 200, loaded in 3.7 s. **Korean only.** Place Cheonggyecheon (청계천), dates 2026-12-11 ~ 2027-01-31, time 18:00 ~ 23:00, fee 무료 (free). This matches the Golmok answer, but the details sit below a large banner. |
   | data.seoul.go.kr OA-23041 (event dataset) | HTTP 200, Korean dataset page |
   | file.localdata.go.kr … orgCode=3010000 (licence file) | **HTTP 403 Forbidden.** The licence date cannot be checked from this click. |

   ![Official page, Korean only](user-scenarios/s1-4-official-page-korean.jpg)

**What the persona would choose.** On the evening shown (Fri 11 Dec), the Lantern Festival with La Cantina: it runs until
23:00, and the official page confirms that it is free. Answer 1 (SeMA Seosomun exhibition with Cheongsongok, 2 min) only
works before 21:00. For the actual run date (Sat 12 Dec), the CLI (`python -m golmok query queries/01_tonight.cypher --param
date=2026-12-12`) returns 4 rows: Lantern Festival and Gwanghwamun Market, with La Cantina, Daewonjip and Nampo Myeonok.
The SeMA exhibition is not in that result.

**Friction**

- The live page answers a fixed demo date. A visitor on another day has to notice the badge. The only way to change the
  date in the browser is the Cypher console.
- The visitor cannot start from where they are. MMCA Seoul is not in the graph, so the answers are around City Hall,
  Cheonggyecheon and Gwanghwamun.
- Official event pages are Korean-only. Hours and the fee were readable from the table layout, but the description was not.
- The licence source link returns 403. DATA_SOURCES.md already warns that these download links may not resolve.
- Every answer carries "1 source to re-check". The visitor may read this as a warning about the answer itself.
- Restaurant opening hours are not in the public record. The agent card says to check before you go.

## 2. English-speaking visitor staying in Hongdae, phone

**Persona.** A visitor staying near Hongik University who uses only a phone. **Task:** "Something free near Hongdae
this evening and an old local place to eat nearby, with sources."

This walkthrough uses the curated demo store (demo date 2026-12-11); the separate Seoul-wide store now has a Hongdae answer ([scale.md](scale.md)). Explicit CLI checks below also use 2026-12-12.

**Steps and what happened**

1. Opened the site at 390 × 844 (mobile, touch). The agent card appeared after **1.23 s** and the first answer after
   **1.29 s**. There was no horizontal overflow (scroll width 390). The top navigation is cut off at the right edge and
   scrolls sideways.
2. Scrolled the six *Tonight* answers. All of them are in Jung-gu and Jongno-gu. None is in Hongdae.
   ![Answers at 390 px](user-scenarios/s2-1-answers-390.jpg)
3. Tapped answer 3. The map shows the 6-minute hop from the Lantern Festival to La Cantina.
   ![Map at 390 px](user-scenarios/s2-2-map-390.jpg)
4. The **MT** badge next to the names is explained only in a hover tooltip ("Machine-translated from the Korean
   name…"). A touch screen does not show it.
5. Tried the in-browser console. Chose *What's near X?*, replaced `'Cheongsongok'` with `'Hongdae'` and set `$date` to
   2026-12-12: **0 rows** ("No rows. Try another keyword or date."), 1.8 s including the store opening. *Full-text
   keyword* with `'Hongdae'` also returned **0 rows**. Both searches required editing Cypher, which a typical visitor
   would not do.
   ![Console, 0 rows for Hongdae](user-scenarios/s2-3-console-hongdae-0-rows-390.jpg)
6. Tapped the LOCALDATA licence link on answer 3. It led to `file.localdata.go.kr/error.html` with **403 Forbidden**.
   ![Licence link 403](user-scenarios/s2-4-licence-link-403-390.jpg)

**Cross-check (CLI, same graph).** The Hongdae area holds 12 places: 7 attractions and 5 restaurants or cafés. The
oldest is Hongdae Udon, licensed 1993. The later scope check found one `NEAR` edge from an active event to a Hongdae-area
place on 2026-12-12, but it closes at 18:00 and is 14 estimated minutes away; it cannot produce a *Tonight* answer.
The original run of `python -m golmok ask "something to do in Hongdae tonight" --date 2026-12-12` answered with the Lantern
Festival in Jongno-gu without saying that nothing matched in Hongdae. This scenario prompted the warning added in `91620ab`; the current command warns before showing other areas. Two Hongdae attraction source links on
english.visitseoul.net (R1 Red Culture Market, R2 Busking Street) return **404**.

**What the persona would choose.** The task fails for Hongdae on the curated demo store (demo date 2026-12-11); the separate Seoul-wide store does have a Hongdae answer. The demo answers are about 6 km away, and Golmok gives no
travel time for that trip. Based on the demo, this visitor would not use Golmok tonight.

## 3. Travel-planning agent for guests in Sindang, CLI

**Persona.** An AI agent planning an evening for guests staying in Sindang, east of DDP. It uses the repository CLI.
**Task:** "A free night event near DDP plus a long-running restaurant within a short walk, with sources the guests can
open."

**Steps and what happened** (wall-clock times include Python start-up)

1. `python -m golmok ask "free night light show near DDP with an old restaurant nearby" --date 2026-12-12 -k 3` took
   **2.51 s**. It returned 2 answers, neither at DDP:
   - 2026 Seoul Lantern Festival (Cheonggyecheon, until 23:00) → La Cantina, licensed 1986-06-25, 374 m, 6 min
   - 2026 Gwanghwamun Market (until 23:00) → Daewonjip, licensed 1969-06-24, 691 m, 10 min

   Each answer printed two source URLs: the Seoul Open Data Plaza dataset and the LOCALDATA file.
2. The place name in the question did not restrict the results: `ask` ranks by similarity inside the *Tonight* rules.
   So the agent ran `python -m golmok query queries/06_keyword.cypher --param keyword=DDP --param date=2026-12-12`
   (**0.27 s**). It found **[DDP] Dream in Light** (18:00 ~ 22:00, hourly) with `restaurant: None`, meaning no
   restaurant licensed 30+ years ago is within 10 minutes.
3. An ad-hoc read-only query on the `NEAR` edges of that event found the nearest one: Ojangdong Heungnamjip, licensed
   1968, **882 m, about 13 min (estimated, straight line)**. Next were Eunju Sikdang (897 m) and Ojang Galbi (912 m).
4. `python -m golmok receipts` (0.18 s) showed that Dream in Light was **CONFIRMED** on 2026-12-11. The check covered
   title and dates only, and the official page returned HTTP 200.
5. The `--json` form of `ask` (2.12 s) returned the same rules block (`free`, `eveningAfter 18:00`, `walkMin 10`,
   `licensedYears 30`, `receiptExclusion`) and the answers. An agent can pass it on without parsing the text.

**What the agent would tell the guests.** "Dream in Light at DDP runs 18:00–22:00 and is free. The nearest
long-running restaurant in our data, Ojangdong Heungnamjip (licensed 1968), is about 13 minutes on foot (estimated).
If you want dinner within a few minutes of the event, the Lantern Festival on Cheonggyecheon runs until 23:00, and La
Cantina (licensed 1986) is about 6 minutes away. Event pages are in Korean; check restaurant hours before you go."

**Friction**

- In the original run, `ask` did not filter by the place named in the question or say when it had no match. Since `91620ab`, recognized areas such as Hongdae get a warning; DDP remains an event/venue keyword that needs a separate query.
- The agent needed a second query and a hand-written one to answer about DDP.
- `receipts` defaults to the demo date (2026-12-11).
- Walking times are straight-line estimates, not routed.

## Source links checked

On 2026-12-12 the agent extracted every source URL from the published web data (`web/public/data/*.json`) and requested
each once with a plain GET.

| Host | Unique URLs | Result |
|---|---:|---|
| culture.seoul.go.kr (event pages) | 215 | All HTTP 200; all are Korean pages (`lang="ko"`) |
| data.seoul.go.kr (event dataset) | 1 | 200 |
| www.heritage.go.kr | 1 | 200 |
| english.visitseoul.net (attractions) | 5 | 3 × 200, 2 × 404 (Hongdae R1, R2) |
| file.localdata.go.kr (licence files) | 3 | All **403** |

## Fixes these walkthroughs prompted

The original walkthroughs recorded these issues; the status below records the fixes that followed:

1. Next to the licence link, say that the direct download may be refused. Point to the dataset page,
   <https://www.data.go.kr/data/15045016/fileData.do> (HTTP 200 when checked).
2. Make the **MT** explanation visible on touch screens, not only as a tooltip.
3. Make the fixed demo date stand out more, or let the visitor change it outside the Cypher console.
4. When a question names an area with no matches (Hongdae, DDP), `ask` should say so before it shows answers from
   elsewhere.
5. Replace the two visitseoul links that return 404, or mark them as such.

**Status after the final repo fixes (2026-12-12).** Applied in the web UI: 1 (a note next to every LOCALDATA licence
link points to the data.go.kr dataset page), 2 (a visible "MT" key above the ranked answers, so touch screens see it),
3 (the answer card labels the date "fixed demo date, not today") and 5 (the two Visit Seoul links are marked as
returning 404). Korean-only official pages are marked "(page in Korean)". Item 4 is fixed for recognized areas such as Hongdae in `91620ab`, prompted by this scenario test: `ask` warns before showing fallback answers, which are also labeled as other areas. DDP still needs a keyword query. The stored `Source` nodes and the graph are unchanged.

**P4 CLI re-check (2026-12-12).** Ran `.venv/Scripts/python.exe -m golmok ask "Something free near Hongdae this evening and an old local place to eat nearby"` (the P4 question, default demo date 2026-12-11). Its first line is:

```text
No answer in Hongdae under tonight's rules (data covers: Euljiro, Hongdae, Myeongdong, Namdaemun, Sinchon). Showing the best matches from other areas:
```

The earlier Hongdae cross-check command with `--date 2026-12-12` prints the same warning. In the curated demo store (demo date 2026-12-11), Hongdae still has no answer under these rules; the fix makes that limit explicit. The separate Seoul-wide store ([scale.md](scale.md)) does have a Hongdae answer.

## Expanded simulation corpus

We also generated [100 anonymized composite personas](personas_100.md) from the kinds of travellers we met at TripPups meetups, street events and our WhatsApp community, then ran their questions through Golmok. These are **AI-run simulations, not real users or measured visitor data**. The report separates strict demo matches, labelled closest options and the separate Seoul-wide Tonight query; the five original personas above and their CSV are unchanged.
