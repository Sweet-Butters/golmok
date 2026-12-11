**`get_schema`: pass `{"sample_size": 0}` (counts only) or `{"sample_size": 5}` (with properties). Never `-1`: it is refused under `--safe`. You can also skip it; the schema is in "Tools and `--safe`" below.**

# Using the golmok MCP server (notes for AI agents)

`data/golmok.rl` is a Relate graph of Seoul events, long-running restaurants, attractions, and the public record
behind each fact. The `golmok` MCP server (`.mcp.json`) serves it read-only with `--safe`.

## Coverage: say "not in the graph" fast

- **Seoul only.** Restaurants and attractions come from five areas: Euljiro, Myeongdong, Namdaemun (Jung-gu),
  Sinchon (Seodaemun-gu), Hongdae (Mapo-gu). Events cover all of Seoul. Nothing outside Seoul.
  If a question is about another area (e.g. Gangnam), say it is outside the graph's coverage; don't search for it.
- **Snapshot.** Events are a Seoul Open Data listing (OA-23041) retrieved **2026-11-04**. The demo date is
  **2026-12-11** (Friday). Many events in the listing have already ended; filter by date.
- **Not in the graph at all:** opening hours of places, menus, prices, reservations, English menus, reviews.
  Event schedules exist only as the listing's free text (`Event.schedule`) plus a derived per-weekday field.

## Tools and `--safe`

1. `get_schema`: pass `sample_size` 0 or 5 (see the first line). `sample_size: -1` is refused under `--safe`.
   The schema is also below, so you can skip it.
   Labels: Event, Venue, District, Kind, Place (also `:Restaurant` / `:Attraction`), Area, Heritage, Course,
   Source. Relationships: HELD_AT, IN_DISTRICT, OF_KIND, NEAR {meters, walkMin}, IN_AREA, PART_OF,
   HAS_HERITAGE, HAS_STOP {order}, SOURCED_FROM {retrievedOn, fields}, SIMILAR_TO {score}.
2. **Every `read_cypher` that returns rows needs `LIMIT`**, including aggregates: `RETURN s.name, count(*)` is
   refused without `LIMIT` just like a plain `MATCH … RETURN`. Add `LIMIT 50` (or less) to everything.
3. Pass the date as a parameter: `read_cypher` takes `parameters`, e.g. `{"date": "2026-12-11"}`, and the query
   starts `WITH date($date) AS day`. Never use `date()` (today's real date is not the data's date).

## Dates and schedules

4. An event is on a day when `e.startDate <= day <= e.endDate` **and** its weekday is listed in its schedule:
   `split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] <> '-'`. `latestTimeByDay` holds seven values, Monday to
   Sunday: the latest time the schedule lists for that weekday ("HH:MM"), `"?"` (listed, no time) or `"-"`
   (not listed, or a closing day). It is parsed by Golmok from the free text; quote `e.schedule` too.
   "Tonight" = listed that weekday with a latest time after 18:00 (or `"?"`).
5. `NEAR` holds straight-line metres (up to 1,000 m) and a rough `walkMin` (70 m per minute). For other
   distances use `point.distance(a.location, b.location)`; Venue, Event and most Place nodes have `location`.

## Search without a model

6. There is no embedding model behind MCP. For "something like X", follow `SIMILAR_TO`, or run vector `SEARCH`
   with a stored embedding: `MATCH (a:Event {id: $id}) MATCH (e:Event) SEARCH e IN (VECTOR INDEX event_embedding
   FOR a.embedding WHERE e.endDate >= date($date) LIMIT 5) SCORE AS score RETURN … LIMIT 5`.
7. For a keyword (Korean or English), use the full-text index:
   `MATCH (e:Event) SEARCH e IN (FULLTEXT INDEX event_text FOR $keyword LIMIT 20) SCORE AS score RETURN … LIMIT 20`
   (`event_text` covers title, English title, kind, venue and schedule; `place_text` covers place names,
   category and address). See `queries/06_keyword.cypher`.

## Answers

8. **Only state facts you can reach through `SOURCED_FROM`.** For every fact you give, cite `Source.url` and the
   `retrievedOn` date of that `SOURCED_FROM`; `SOURCED_FROM.fields` lists which facts that source supplied.
9. **If a fact is not in the graph, say it is unknown** and give the official URL to check: `Event.officialUrl`
   for events, the `Source.url` of the place otherwise. Do not fill gaps from memory.
10. If nothing in the graph fits the question's limits (walk time, licence year, area), say so and stop. Don't
    recommend the nearest thing outside the limits as if it fitted; if you mention it, say it is outside.
11. Names: `nameKo` is the Korean original. `name` / `nameEn` is English; `nameEnSource` says where it came
    from (`public source`, `machine-translated`, or `romanized by Golmok`). Say "machine-translated" when you use
    such a name. Give the Korean name too. Restaurants have `licensedSince` (licence date; "open since" in the
    licence record) and `yearsInBusiness` (as of 2026-12-11).
12. **Re-check receipts.** Some facts carry a `(:Verification)-[:VERIFIES]->(fact)` receipt: someone fetched the
    official page later and recorded `outcome` (`confirmed` / `changed` / `unreachable`), `checkedAt`, `note`, `url`.
    Use the latest one (`ORDER BY v.checkedAt DESC, v.id DESC LIMIT 1`). If it is `changed`, say so and quote its `note`
    (the official page now lists something else); do not present the stored value as current. If it is
    `confirmed`, you may say "re-checked on <date>". `queries/07_receipts.cypher` lists them all. You cannot write
    receipts from this read-only server; the verifier does that (`VERIFIER_NOTES.md`).

13. **Recommendation eligibility:** exclude an Event when its latest receipt on/before `$date` is `changed` or
    `unreachable`, including the starting event and every intermediate stop. Preserve facts and receipts. Use
    `01`, `02`, `05` as the executable policy; `07` remains a historical receipt list. Unchecked listings can be
    candidates but are not confirmed visits. Confirmed receipts cover `fieldsChecked` (title/date only), never
    schedule, fee, location or restaurant hours. A start event may be a departure location after its listed closing
    time; label that explicitly rather than promising a visit.
14. **Lock lifecycle:** stop the persistent read-only MCP before the verifier opens; close the verifier before
    restarting readers. Python CLI commands retry brief lock conflicts up to 10 s; stock Relate MCP does not.
    `python scripts/check_lock_handoff.py` reproduces the handoff on a disposable copy, without a model call.

## Copyable canonical receipt exclusion

Use this ordered lookup from `queries/01_tonight.cypher`, with `{"date": "2026-12-11"}` as parameters.
It picks the latest receipt per Event on/before the query date, breaking timestamp ties by receipt id.
For walk paths, apply `NOT e.id IN excluded` to the start and every intermediate/destination Event
(see `queries/05_walk_chain.cypher`); course extensions use the same exclusion in `02`.
Unchecked events remain candidates, not confirmed visits. Never use an unordered `head()` of receipts.

```cypher
WITH date($date) AS day
WITH day, COLLECT {
  MATCH (cv:Verification)-[:VERIFIES]->(fact:Event)
  WHERE cv.checkedOn <= day
  WITH fact, cv ORDER BY cv.checkedAt DESC, cv.id DESC
  WITH fact, collect(cv)[0] AS latest
  WHERE latest.outcome IN ['changed', 'unreachable']
  RETURN fact.id LIMIT 10000
} AS excluded
MATCH (e:Event)
WHERE NOT e.id IN excluded
RETURN e.id AS eventId
ORDER BY eventId
LIMIT 50;
```

This is the receipt filter only; add the date, weekday, evening and walk constraints from the canonical queries
before recommending an event. Notes guide model behavior but do not guarantee that an ad-hoc query follows policy.
