# Participant task protocol (not completed)

No participant has completed this protocol on the current build. At MMCA Seoul (2026-11-22) and in Sindang (2026-11-25) we ran in-person user tests of an earlier version of Golmok. Those records were lost, so we claim no measured outcomes. The Hongdae booth (2026-11-01) was TripPups field work. Photos are our own and are used with the consent of the people shown; the Sinchon Station police campaign (2026-11-28) photo is used with consent, without blur.

5 anonymized composite personas based on the foreign visitors at our TripPups meetup (2026-11-22). Every task was run by an AI agent on the current build on 2026-12-12; scenario results, not measured visitor data. The in-person tests' records were lost. The [five-persona table and full limitations](user-scenarios.md) distinguish three candidate pairs, one event-only DDP result and one Hongdae failure. Timings and source checks were collected by the agent; demographics and `would_go` judgments are illustrative. This protocol with real participants is the next step.

**Why this data scope.** For 'tonight, on foot', Tonight looks for an evening event and a restaurant licensed at least 30 years before the query date within 10 estimated walking minutes. Licence age is a public-record proxy for a long-running restaurant: 45 of the 51 restaurants qualify on 2026-12-11, so the 30-year rule is a query filter, not a claim about every place collected. TripPups collection provides a focused starting point in Euljiro, Myeongdong, Namdaemun, Sinchon and Hongdae rather than Seoul-wide restaurant coverage. We keep only fields supported by public sources and retain those sources with the facts; hours, menus and prices from platform-only listings were removed, and walks remain straight-line estimates. Hongdae has no Tonight answers under these rules on 2026-12-12; the next step is to extend coverage district by district.

**Collaboration plan.** We are in discussions with the Seoul Metropolitan Government to use Golmok at Seoul night-economy programs, and with Mapo Police Station to pilot it with foreign visitors in Hongdae at night, so visitors get source-backed event and late-open restaurant information at help points and campaigns.

Give 2–3 non-Korean-speaking visitors the built demo on a 390 px or laptop screen. Ask each to choose an
exhibition and restaurant for the demo date, inspect the excluded concert, then choose a route to the market.
Do not explain the receipt policy before they try. Ask what “confirmed”, “licence date”, “Verify query parity”
and estimated walking time mean to them. Let them decline the recommendation.

Record only anonymous participant codes, elapsed seconds, source links opened (counts, no browser history),
the chosen route, whether the excluded concert was mistakenly selected, whether the receipt changed their
choice, and confusing phrases. Record failures and abandoned tasks as well as successes. Avoid personal
contact details. Separate “completed the task in the prototype” from “actually visited a working venue”.

| Participant | Seconds | Source clicks | Route chosen | Understood exclusion | Misread parity/freshness | Failure / confusion |
|---|---:|---:|---|---|---|---|
| Pending | | | | | | |

Publish no success rate or time-saving claim until real observations exist. For a next data iteration, compare
actual pedestrian routes and venue hours with the straight-line estimates before claiming visit feasibility.

The next benchmark should give a flat/SQLite baseline the same derived weekday and distance tables and a
calculation tool. Include preparation cost, token/cache/tool payload measurements, new districts and questions,
and independent prose review. These are planned controls, not measurements already performed.
