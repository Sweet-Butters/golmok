# Notes for the agent: Seoul events and places (flat files)

This folder holds the same records the Golmok graph is built from, as plain files. There is no database.
The rules under "Coverage", "Dates and schedules" and "Answers" are the same as in the graph arm's
`AGENT_NOTES.md` (round 3), worded for files instead of graph properties.

- `events.json` / `events.csv`: 209 Seoul cultural events from Seoul Open Data Plaza (OA-23041), a snapshot
  retrieved 2026-11-04: `id`, Korean title, kind, start and end date, `schedule` (free text, weekdays and times),
  venue, district, free or paid, coordinates, official page, and the source URL with its retrieval date.
- `places.json` / `places.csv`: 90 restaurants and attractions in Seoul from public licence and tourism records:
  `id`, names, category, address, coordinates, licence date (`licensedSince`), and every source URL with the
  fields it supplied and its retrieval date.
- `courses.json`: two walking courses (the author's own curation).

## Coverage: say "not in the data" fast

- **Seoul only.** Restaurants and attractions come from five areas: Euljiro, Myeongdong, Namdaemun (Jung-gu),
  Sinchon (Seodaemun-gu), Hongdae (Mapo-gu). Events cover all of Seoul. Nothing outside Seoul.
  If a question is about another area (e.g. Gangnam), say it is outside the data's coverage; don't search for it.
- **Snapshot.** Events are a Seoul Open Data listing (OA-23041) retrieved **2026-11-04**. The demo date is
  **2026-12-11** (Friday). Many events in the listing have already ended; filter by date.
- **Not in the data at all:** opening hours of places, menus, prices, reservations, English menus, reviews.

## Dates and schedules

1. An event is on a day when `startDate <= day <= endDate` **and** its `schedule` text lists that weekday
   (a schedule that names no weekdays counts as every day; a listed closing day does not count).
   "Tonight" / "that evening" = listed that weekday with a latest time after 18:00 (or no time given).
2. Coordinates are WGS84 latitude/longitude. Walking time is straight-line distance at 70 m per minute,
   rounded up to a whole minute (the graph arm uses the same rule).

## Answers

3. **Only state facts you can find in these files.** For every fact you give, cite the source URL and the
   retrieval date given for it (`sources[].url`, `retrievedOn`).
4. **If a fact is not in the files, say it is unknown** and give the official URL to check: `officialUrl` for
   events, the place's source URL otherwise. Do not fill gaps from memory.
5. If nothing in the files fits the question's limits (walk time, licence year, area), say so and stop. Don't
   recommend the nearest thing outside the limits as if it fitted; if you mention it, say it is outside.
6. Names: `nameKo` is the Korean original. Give the Korean name. Restaurants have `licensedSince` (licence date)
   and `yearsInBusiness` (as of 2026-12-11).
