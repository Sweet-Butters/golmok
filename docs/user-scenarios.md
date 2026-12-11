# User scenarios on the current build (agent-run)

> **Read this first.** In-person tests with foreign visitors used an earlier version of Golmok (Nov 2026); their
> records were lost. The walkthroughs below were run by an AI agent on the current build on 2026-12-12 to replace
> them; they are not measured visitor data.

The personas are fictional composites based on the places in the README photos: MMCA Seoul and Sindang, where the earlier
version was tested, and Hongdae, where TripPups field work first showed us the problem. Nobody was observed. The agent
ran each task once against the live site <https://golmok-seoul.vercel.app> with headless Chromium (Playwright), or
against the repository CLI, between about 01:10 and 01:30 KST on 2026-12-12. It made no paid model calls; `ask` uses
the local embedding model. Timings are single runs on one machine and network, not averages. The measured protocol
with real participants is still [docs/user-validation.md](user-validation.md).

| | Persona | Surface | Task completed? | Main friction |
|---|---|---|---|---|
| 1 | Visitor leaving MMCA Seoul | Desktop 1440 px | Yes, with caveats | Demo date is Fri 11 Dec, not today; official page is Korean-only; licence link returns 403 |
| 2 | English-speaking visitor staying in Hongdae | Phone 390 px | **No** for Hongdae | No Hongdae event passes the rules; console search returns 0 rows |
| 3 | Travel-planning agent for guests in Sindang (near DDP) | CLI | Yes, after a second query | `ask` ignores the place in the question; DDP has no restaurant within 10 minutes |

## Five personas from our TripPups meetup (re-run on 2026-12-12)

> 5 anonymized composite personas based on the foreign visitors who joined our TripPups meetup (2026-11-22). Every
> task was run by an AI agent on the current build on 2026-12-12; these are scenario results, not measured visitor
> data. The in-person tests' records were lost.

Five foreign visitors joined the MMCA Seoul meetup on 2026-11-22; three of them had also joined our 2026-11-14 walk.
Each persona is a composite: no names, and no attribute that points to one person. We kept only coarse facts from our
notes (foreign visitor, returning or not, the Korean-only booking post in our WhatsApp community, a participant who
found a Korean-only walk through ChatGPT). Region, stay and Korean level are marked "illustrative" where we did not
know them. The agent ran each task once between about 01:37 and 01:45 KST: the live site with headless Chromium, or
the CLI. Link checks are one plain GET each. Full rows: [personas.csv](personas.csv).

| | Persona (composite) | Interface | Answered? | First answer | Choice | Sources opened (OK / Korean-only) | Main friction |
|---|---|---|---|---:|---|---|---|
| P1 | Returning participant leaving MMCA Seoul | Live site, desktop | Yes | 5.84 s | Seoul Lantern Festival → La Cantina, 6 min | 4 (3 / 3) | Fixed demo date (Fri 11 Dec); LOCALDATA 403 |
| P2 | Short-stay visitor who avoids Korean-only booking sites | Live site, phone | Yes | 4.40 s | SeMA Seosomun exhibition → Cheongsongok, 2 min | 4 (3 / 3) | Korean-only official page: cannot tell if booking is needed |
| P3 | Resident who asks an AI agent | CLI `ask --json` | Yes | 2.68 s | Gwanghwamun Market → Daewonjip, 10 min | 3 (2 / 2) | JSON gives the dataset URL, not the event page |
| P4 | Resident staying in Hongdae | Live site, phone + console | **No** | n/a | none in Hongdae | 4 (3 / 3) | `Hongdae` returns 0 rows; `ask` answers Cheonggyecheon without saying so |
| P5 | Short-stay visitor in Sindang near DDP | CLI | Yes, event only | 3.10 s | DDP Dream in Light; nearest old restaurant 13 min | 2 (2 / 2) | `ask` ignores "DDP"; no restaurant within 10 min |

Result: 4 of 5 tasks returned an answer, 1 of them without a restaurant inside the 10-minute rule; Hongdae failed.
Every working source page the personas opened was in Korean (`lang="ko"`). The three walkthroughs below are the
earlier, more detailed runs of the same kinds of task.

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
oldest is Hongdae Udon, licensed 1993. On 2026-12-12 no event has a `NEAR` edge to any of them, so *Tonight* cannot
return Hongdae. `python -m golmok ask "something to do in Hongdae tonight" --date 2026-12-12` answers with the Lantern
Festival in Jongno-gu. It does not say that nothing matched in Hongdae. Two Hongdae attraction source links on
english.visitseoul.net (R1 Red Culture Market, R2 Busking Street) return **404**.

**What the persona would choose.** The task fails for Hongdae. The only answers are about 6 km away, and Golmok gives no
travel time for that trip. An honest outcome is that this visitor would not use Golmok tonight.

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

- `ask` does not filter by the place named in the question, and it does not say when that place has no match.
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

## Fixes these walkthroughs suggest (not applied)

The walkthroughs found these issues but did not change the code, the data or the deployed site:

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
returning 404). Korean-only official pages are marked "(page in Korean)". Not applied: 4, because it changes how `ask`
selects and reports answers, which is query logic. The stored `Source` nodes and the graph are unchanged.
