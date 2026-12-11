# Scale check: all of Seoul in one Relate file

The demo store (`data/golmok.rl`) is a curated subset: 209 events, 51 restaurants in 5 areas, 503 nodes.
This page shows that the same schema, provenance model and queries work on Seoul-wide public data. The scale
store is a **separate file**. It does not replace the demo store, the browser store or any demo answer.

All numbers below were measured on 2026-12-12 (KST) on one Windows laptop. They come from
`data/scale/build_stats.json` and `data/scale/results.json`, which the script writes.

## Result

| | Demo store | Scale store |
|---|---|---|
| Events | 209 (listing snapshot 2026-11-04) | 294 (every event in the listing ending on/after 2026-12-11; downloaded 2026-12-12) |
| Restaurants | 51 in 5 areas | **109,260**: every open (`영업/정상`) Seoul general restaurant with coordinates |
| Nodes / relationships | 503 / 2,797 (facts; plus 8 receipts) | **110,213 / 572,971** |
| `NEAR` edges (straight line ≤ 1 km) | — | **352,087** |
| Build time | — | **63.8 s** (from the two CSV files to a checked `.rl` file) |
| File size | 2.0 MB | **100.3 MB** (not in git) |
| Tonight (`queries/01_tonight.cypher`), median of 5 | 5.7–7.5 ms | **237–325 ms** (4 dates, 10 rows each) |

Nodes by label: Place/Restaurant 109,260 · Area 459 · Event 294 · Venue 161 · District 25 · Kind 12 · Source 2.
Relationships: NEAR 352,087 · SOURCED_FROM 109,554 · IN_AREA 109,240 · SIMILAR_TO 882 · PART_OF 459 ·
HELD_AT 294 · OF_KIND 294 · IN_DISTRICT 161.

Of the 109,260 restaurants, 8,973 were licensed 30 or more years before 2026-12-11. The store keeps every open
restaurant. The 30-year rule is applied at query time on `licensedSince`, the same way as in the demo store.

## Method

- **Sources.** Two Seoul Open Data Plaza files, downloaded without login or API key through the portal's "sheet" CSV
  download (one POST per file, CP949):
  - [OA-16094 서울시 일반음식점 인허가 정보](https://data.seoul.go.kr/dataList/OA-16094/S/1/datasetView.do): the
    LOCALDATA general-restaurant licence records for Seoul. 540,388 rows, of which 120,148 are open; 109,260 of those
    have coordinates. The national file (data.go.kr 15045016) links to `file.localdata.go.kr`, which returned 403
    on 2026-12-12.
  - [OA-23041 서울시 문화행사 정보](https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do): the same event
    listing the demo store uses. 19,861 rows; 294 end on or after 2026-12-11.
- **Coordinates.** The licence file's `좌표정보(X/Y)` is Korean TM EPSG:5174 (Bessel, modified central belt). The script
  converts it with pyproj and an explicit `towgs84=-115.80,474.99,674.11,1.16,-2.31,-1.63,6.43`. Checked against the
  40 demo-store restaurants found in the file (matched by name and licence date): median 0.0 m, max 0.1 m. Treating
  the data as EPSG:2097 (`lon_0=127`) shifts every point by 254 m.
- **Same schema and provenance.** The labels, properties and relationship types are the ones `golmok/build.py`
  creates. Every Event and Place has `SOURCED_FROM {retrievedOn, fields}` to a `Source` node for its dataset, and the
  restaurant `fields` include `license_date`, so `01_tonight` runs unchanged. Area nodes are the 법정동 from the
  street address (459), under their District. Event `latestTimeByDay` comes from the same `parse_schedule`.
- **NEAR.** A Python grid only proposes event–restaurant pairs within ~1 km. The metres themselves come from
  `point.distance` in Cypher, and `walkMin = ceil(m / 70)`, exactly as in `golmok/build.py`.
- **Embeddings.** Events only: 294 texts with the same local fastembed model (8.6 s), vector index, and SIMILAR_TO.
  The 109,260 places are not embedded and have no place vector index.
- **No paid calls.** Restaurant names are romanized letter by letter (`nameEnSource: "romanized by Golmok"`), not
  translated. Events have no English titles.

## Queries on the scale store (median of 5 runs, in-process `relate` 1.6.0)

**Tonight (01), unchanged query, all of Seoul:** 10 rows on each date. Median 296.3 ms (2026-12-11), 302.3 ms (12-12),
325.2 ms (12-18), 236.8 ms (12-24). Sample for 2026-12-11: the youth theatre piece "[청소년극 단막극 연작]
동물X사람X공룡" at 아르코꿈밭극장 with 유가네닭갈비 대학로점 (licensed 1990-03-03), 1 minute away in a straight line.
Sources: OA-23041 and OA-16094, both retrieved 2026-12-12.

**Tonight around an area** (01's rules plus `point.distance(e.location, here) <= 2000`). The demo store has no
restaurants in Itaewon, Gangnam, Seongsu or Jamsil, so it cannot answer for those areas:

| Area | 2026-12-11 (Fri) | 2026-12-12 (Sat) | Sample |
|---|---|---|---|
| Hongdae | 2 rows, 12.8 ms | 2 rows, 13.9 ms | 장보윤 개인전 at 갤러리 지하 + 장가네 감자탕 (32 years, 3 min) |
| Itaewon | 0 rows, 1.9 ms | 1 row, 2.9 ms | 12-12: 국립중앙박물관 "그리스가 로마에게, 로마가 그리스에게" + 치킨주막 (30 years, 9 min) |
| Gangnam | 0 rows, 2.2 ms | 1 row, 7.7 ms | 12-12: "연희 판타지아" at 예림당 아트홀 + 목포세발낙지 (32 years, 2 min) |
| Seongsu | 1 row, 3.2 ms | 1 row, 3.3 ms | |
| Jamsil | 3 rows, 14.0 ms | 3 rows, 17.2 ms | |
| Euljiro | 5 rows, 254.6 ms | 5 rows, 193.1 ms | |

Zero rows means that no free evening event within 2 km had a 30+-year restaurant within 10 minutes on that date. The
graph did not fail.

**point.distance:** 30+-year restaurants within 300 m of a point, scanning all 109,260 restaurants: 82.6–127.0 ms
(6 points), for example 안동장 (licensed 1967-10-10), 52 m from Euljiro.

**Walk chain (05):**

| Legs | Result |
|---|---|
| 1 leg (event → restaurant → event) | 47.7 ms (5 rows) and 278.6 ms (8 rows) from two starting events |
| 2 legs | Stopped after about 28 s with Relate's 256 MB single-value safety limit (`DataError`; the limit can be raised with `--expression-memory-limit`) |
| 1–3 legs (the committed query) | Did not finish within the 60 s cap |

**The multi-leg walk chain is not supported at this scale yet.** Around each event there are hundreds of 30+-year
restaurants within 10 minutes. The `collect(p)` over every path explodes before the shortest-chain cut, so the query
needs a per-leg cut (keep the nearest k restaurants per hop) before it can run Seoul-wide.

**MCP at scale:** `relate serve --mcp stdio --database data/scale/golmok_seoul.rl --read-only --safe` offered only
`read_cypher` and `get_schema`. Results:

- A count query returned 109,260 restaurants and 294 events (149.8 ms round trip).
- `01_tonight` returned 10 rows (453.8 ms).
- An unbounded `MATCH … RETURN` was refused by `--safe`.

The probe is in `scripts/build_scale_store.py mcp`, and its output is in `data/scale/mcp_check.json`.

## 100-task coverage, demo store vs scale store

The same 100 scripted tasks (seed 20261212; 11 areas, 10 dates between 2026-12-05 and 2027-01-31, five interests,
free/paid, 5/10/15-minute walk, 30-year rule on/off) were run through the natural-language `ask` path on both stores.
A task counts as answered when one of the top 5 answers matches its area, interest, walk limit and rule.

| | Demo store | Scale store |
|---|---|---|
| Answered | 3 / 100 | 7 / 100 |
| Areas the demo store covers (46 tasks) | 2 | 2 |
| Areas it does not cover (54 tasks) | 1 | 5 |
| Graph has a qualifying pair at all | 3% | 14% |
| Median seconds per question (fresh process, model load included) | 4.37 | 5.32 |

The task generator and per-task results for this comparison are not in this repository; treat these counts as a measured note, not a replayable benchmark.

Most misses on the scale store (83 of 93) are tasks where no event in the listing matches the area and interest on
that evening. Restaurants are not what limits the answers. The listing has 294 current events for all of Seoul. Two
things differ from the demo run:

- On the scale store, a task counts as being in its area when the event or the restaurant is within 1 km of the
  same area centre. The scale store's Area nodes are 법정동, not the demo's five named areas.
- Tasks dated 2026-12-05 and 12-09 fall before the store's as-of date, so those two dates under-count.

## Limits

- Walk minutes are straight-line metres / 70, not a routed walk.
- Events are a snapshot: the listing downloaded on 2026-12-12, events ending on or after 2026-12-11.
- No receipts at scale yet. The store has no `Verification` nodes, and nothing in it has been re-checked against an
  official page. Receipts and the 23 → 28 minute reroute exist only in the demo store.
- "Licensed 30+ years" reads the licence date (`인허가일자`) of the current licence record. That is the licence of the
  premises, so it is not proof that the same owner or the same restaurant has run there since then.
- Open means `영업상태명 = 영업/정상` in the licence record. Opening hours, menus and prices are not in the data.
- 10,888 open restaurants have no coordinates and are left out.
- Restaurant names are romanized, not translated, and only events are embedded.
- The 1–3-leg walk chain does not run at this size (see above).
- The store (100 MB) and the raw files (238 MB) are not in git. The script rebuilds them.

## Reproduce

`verify` and `build` need the raw files from `download` first; `build` also needs `pyproj`.

```
pip install -r requirements.txt -r requirements-embed.txt pyproj
python scripts/build_scale_store.py download   # both CSVs into data/scale/raw/ (~4 min, one request per file)
python scripts/build_scale_store.py verify     # sha256 against data/scale/manifest.json
python scripts/build_scale_store.py build      # data/scale/golmok_seoul.rl, about 64 s
python scripts/build_scale_store.py bench      # data/scale/results.json
python scripts/build_scale_store.py mcp        # needs the relate CLI; data/scale/mcp_check.json
```

Files downloaded on 2026-12-12 (`data/scale/manifest.json`):

| File | Bytes | sha256 |
|---|---|---|
| OA-16094_seoul_general_restaurants.csv | 224,625,117 | `a5876b7c46ef70c90fbd6c58d6d138f1676338025a6d5cbb588c91bbc50b38b4` |
| OA-23041_seoul_cultural_events.csv | 13,535,484 | `617ef5fc722c6342ea277e2f904ab10f6af2be6c97ac9e7226740d152209c331` |

The portal regenerates these files as its data changes, so a later download will have a different checksum and
slightly different counts. `verify` reports the difference.

Data terms: both datasets are published on Seoul Open Data Plaza. The event listing is under KOGL Type 1
(attribution; see `DATA_SOURCES.md`). The licence records are the LOCALDATA records listed there.
