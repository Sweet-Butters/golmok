# Notes for the agent: Seoul events and places (flat files)

This folder holds the same records the Golmok graph is built from, as plain files. There is no database.

- `events.json` / `events.csv`: 209 Seoul cultural events from Seoul Open Data Plaza (OA-23041), a snapshot
  retrieved 2026-11-04: Korean title, kind, start and end date, `schedule` (free text, weekdays and times),
  venue, district, free or paid, coordinates, official page, and the source URL with its retrieval date.
- `places.json` / `places.csv`: 90 restaurants and attractions in Seoul from public licence and tourism records:
  names, category, address, coordinates, licence date (`licensedSince`), and every source URL with the fields
  it supplied and its retrieval date.
- `courses.json`: two walking courses (the author's own curation).

1. Today is 2026-12-11 (Friday). An event is on when `startDate <= day <= endDate`; check `schedule` for weekdays.
2. Coordinates are WGS84 latitude/longitude. Walking time is roughly 70 m of straight-line distance per minute.
3. **Only state facts you can find in these files.** For every fact you give, cite the source URL and the
   retrieval date given for it (`sources[].url`, `retrievedOn`).
4. **If a fact is not in the files (opening hours, menu, prices, reservations), say it is unknown** and give the
   official URL to check. Do not fill gaps from memory.
