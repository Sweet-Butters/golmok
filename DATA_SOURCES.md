# Data sources and licenses

Golmok contains a filtered subset of public data. Terms for the demo subset were read on the dataset pages on 2026-12-11. The Seoul-wide source added on 2026-12-12 (KST) is listed separately below.
The MIT license in `LICENSE` covers the code only. The data keeps the terms of its source.

| Data in the graph | Source | Provider | Terms (quoted from the page) | Retrieved |
|---|---|---|---|---|
| 209 cultural events: Korean title, kind, dates, schedule, venue, district, free/paid, coordinates, official page link | [서울시 문화행사 정보 (OA-23041)](https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do), Seoul Open Data Plaza | Seoul Metropolitan Government | 공공누리 1유형: 출처표시 (상업적 이용 및 변경 가능) — KOGL Type 1, attribution | 2026-11-04 |
| Restaurant name, address, coordinates, licence date, category | [행정안전부_식품_일반음식점 (15045016)](https://www.data.go.kr/data/15045016/fileData.do), files served from file.localdata.go.kr | Ministry of the Interior and Safety | 이용허락범위 제한 없음 (no restriction) | 2026-09-12/13 |
| Seoul-wide scale store only (not committed; samples in `data/scale/results.json`): restaurant name, address, coordinates, licence date, status | [서울시 일반음식점 인허가 정보 (OA-16094)](https://data.seoul.go.kr/dataList/OA-16094/S/1/datasetView.do), Seoul Open Data Plaza | Seoul Metropolitan Government (LOCALDATA) | as shown on the dataset page | 2026-12-12 |
| Attraction names (Korean/English), English address | [한국관광공사_영문 관광정보서비스_GW (15101753)](https://www.data.go.kr/data/15101753/openapi.do) and [국문 관광정보 서비스_GW (15101578)](https://www.data.go.kr/data/15101578/openapi.do) (TourAPI) | Korea Tourism Organization | 이용허락범위 제한 없음. Images carry KOGL 1/3; **no images are used** | 2026-09-16 |
| "Baeknyeon Gage" (century store) designation | [소상공인시장진흥공단_전국 백년가게 지정리스트 (15132695)](https://www.data.go.kr/data/15132695/fileData.do) | Small Enterprise and Market Service | 이용허락범위 제한 없음 | 2026-09-12/13 |
| A few attraction names | english.visitseoul.net, english.visitkorea.or.kr, www.heritage.go.kr, mediahub.seoul.go.kr, www.chuncheon.go.kr official pages | Seoul Tourism Organization, Korea Tourism Organization, Korea Heritage Service, Seoul, Chuncheon | Names of places only (facts); each page is linked as a `Source` node | 2026-09-13 |

Attribution (KOGL Type 1): 본 저작물은 서울특별시에서 공공누리 제1유형으로 개방한 "서울시 문화행사 정보(작성자: 서울특별시)"를
이용하였으며, 해당 저작물은 서울 열린데이터광장(https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do)에서
무료로 내려받을 수 있습니다. This project uses "Seoul cultural events" by the Seoul Metropolitan Government under
Korea Open Government License (KOGL) Type 1, available at the URL above. Golmok changed the data (filtered fields,
added English labels, distances and similarity edges). Golmok is not endorsed by the Seoul Metropolitan Government
or any other data provider listed here.

The licence data is published at data.go.kr. The per-district download links on file.localdata.go.kr that
the `Source` nodes point to are the ones used at collection time; localdata.go.kr did not answer when checked
on 2026-12-11, so they may no longer resolve.

## How the subset was made (`scripts/export_source.py`)

The data was collected in September–November 2026 for the author's earlier travel project (TripPups).
Each place record there lists its sources and which fields each source supplied. The export keeps a field
only if a source on a public-sector domain supplied it:
`data.go.kr`, `localdata.go.kr`, `*.seoul.go.kr`, `visitseoul.net`, `visitkorea.or.kr`, `heritage.go.kr`, `chuncheon.go.kr`.

Dropped entirely:
- every field that came from Naver Place or Kakao Map (opening hours, menus, prices, tips, foreigner-friendliness,
  and coordinates for 12 attractions), and their URLs; they are not `Source` nodes either;
- the 7 place records marked `sample`, and 2 places with no public-sourced name;
- the "Seoul Oraegage" designation (from oraegage.co.kr, not on the allow-list);
- licence management numbers, free-text tips, photos, and course notes;
- anything from news or university pages.

Result in `data/source`: 209 events, 99 places (54 restaurants, 45 attractions; 87 with public coordinates), 2 courses.
The graph leaves out the 9 places in Chuncheon and on Nami Island (Gangwon-do, outside Seoul), so it holds
90 places (51 restaurants, 39 attractions). The two walking courses (title, theme, stop order) are the author's
own curation from the earlier project; only stops that survived the filter are kept. Their `Source` is the
committed course file itself (kind "author curation"), not a public record.

## Derived values (computed by Golmok, not from a source)
- English names: `nameEn` on events, venues and places that have no public-sourced English name were
  machine-translated once with `claude -p` (`scripts/translate_names.py` → `data/source/names_en.json`) and carry
  `nameEnSource: "machine-translated"`. TourAPI / Visit Seoul names carry `"public source"`. `nameRomanized`:
  letter-by-letter Revised Romanization, no sound-change rules.
- Venues: rooms that share one coordinate in the listing are one `Venue` (182 room strings → 143 buildings); the
  Korean building name was picked from those room strings by `claude -p` and the room strings are kept in `rooms`.
- `Event.latestTimeByDay`: Monday..Sunday, the latest time the listing's free-text `schedule` gives for each
  weekday, `"-"` for days not listed or closed and `"?"` for days listed without a time; parsed by
  `golmok.common.parse_schedule` (heuristic; the raw `schedule` text is kept next to it).
- `yearsInBusiness`: whole years from the licence date to 2026-12-11.
- `NEAR {meters, walkMin}`: straight-line distance (`point.distance`) up to 1,000 m; `walkMin = ceil(meters / 70)`.
- `SIMILAR_TO {score}`: top-3 cosine neighbours from local embeddings
  (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, Apache-2.0).

## Known gaps
- This is a snapshot. Event listings were retrieved on 2026-11-04 and are not refreshed. The demo date is
  2026-12-11; every query takes the date as the `$date` parameter (defaults in `queries/params.json`).
- No opening hours, menus, prices or reservations for places (those came only from platforms and were removed).
- DDP: the nearest restaurant licensed 30+ years ago in this public subset is 881 m away (Ojang-dong); there are no
  public-sourced restaurants right next to DDP in the data we collected, and we did not add any.
- No English event titles exist in the source; `englishInfo` was empty for all 209 events.
- Restaurants were picked as long-running ones in a few central areas (Euljiro, Myeongdong, Namdaemun, Sinchon, Hongdae),
  so `NEAR` results cluster there.
