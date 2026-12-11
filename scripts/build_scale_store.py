"""Seoul-wide scale store: the same Golmok schema and provenance, built from two public bulk files.

    python scripts/build_scale_store.py download   # fetch both CSVs into data/scale/raw/ (no login, no API key)
    python scripts/build_scale_store.py verify     # check the raw files against data/scale/manifest.json
    python scripts/build_scale_store.py build      # write data/scale/golmok_seoul.rl (never touches data/golmok.rl)
    python scripts/build_scale_store.py bench      # Tonight / walk chain / point.distance latency -> data/scale/results.json
    python scripts/build_scale_store.py all        # download (if missing) + verify + build + bench

Sources (Seoul Open Data Plaza, "sheet" CSV download, public, no login):
  OA-16094  서울시 일반음식점 인허가 정보 (LOCALDATA general-restaurant licence records, Seoul rows)
  OA-23041  서울시 문화행사 정보 (the same event listing the demo store uses)

The demo store (data/golmok.rl), the browser store and web/public/data are not read or written here, except
that the build reuses golmok's Cypher constants, schedule parser, romanizer and graph_counts.
Restaurant coordinates are Korean TM (EPSG:5174, Bessel, modified central belt); they are converted to WGS84
with pyproj and an explicit towgs84 so the result does not depend on the local PROJ grid database.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from golmok.build import LABELS, _x, graph_counts  # noqa: E402
from golmok.common import (AS_OF, DB_PATH, DISTRICTS_EN, EMBED_DIMS, KINDS_KO, NEAR_MAX_METERS,  # noqa: E402
                           SIMILAR_K, WALK_METERS_PER_MIN, parse_schedule, romanize, short_hash, slug, venue_key)

SCALE_DIR = ROOT / "data" / "scale"
RAW_DIR = SCALE_DIR / "raw"
OUT = SCALE_DIR / "golmok_seoul.rl"
MANIFEST = SCALE_DIR / "manifest.json"
RESULTS = SCALE_DIR / "results.json"

DOWNLOAD_URL = "https://datafile.seoul.go.kr/bigfile/iot/sheet/csv/download.do"
DATASETS = {
    "restaurants": {"infId": "OA-16094", "file": "OA-16094_seoul_general_restaurants.csv",
                    "page": "https://data.seoul.go.kr/dataList/OA-16094/S/1/datasetView.do",
                    "title": "서울시 일반음식점 인허가 정보 (LOCALDATA general-restaurant licences, Seoul)"},
    "events": {"infId": "OA-23041", "file": "OA-23041_seoul_cultural_events.csv",
               "page": "https://data.seoul.go.kr/dataList/OA-23041/S/1/datasetView.do",
               "title": "서울시 문화행사 정보 (Seoul cultural events)"},
}
PUBLISHER = "Seoul Open Data Plaza"
# EPSG:5174 (Korean 1985 / Modified Central Belt) with the standard Bessel -> WGS84 shift.
TM_5174 = ("+proj=tmerc +lat_0=38 +lon_0=127.0028902777778 +k=1 +x_0=200000 +y_0=500000 +ellps=bessel "
           "+towgs84=-115.80,474.99,674.11,1.16,-2.31,-1.63,6.43 +units=m +no_defs")
KIND_OF = {"전시/미술": "exhibition", "클래식": "classical concert", "연극": "theatre", "콘서트": "concert",
           "국악": "Korean traditional music", "뮤지컬/오페라": "musical / opera", "영화": "film", "무용": "dance",
           "교육/체험": "education / experience", "독주/독창회": "recital", "기타": "other"}
KIND_KO_EXTRA = {"education / experience": "교육 체험", "recital": "독주회 독창회", "other": "기타"}
CATEGORY_OF = {"한식": "korean", "중국식": "chinese", "일식": "japanese", "경양식": "western", "분식": "snack bar",
               "호프/통닭": "pub / chicken", "통닭(치킨)": "chicken", "까페": "cafe", "뷔페식": "buffet",
               "패스트푸드": "fast food", "횟집": "raw fish", "식육(숯불구이)": "grill", "탕류(보신용)": "soup",
               "외국음식전문점(인도,태국등)": "foreign", "정종/대포집/소주방": "pub", "김밥(도시락)": "gimbap",
               "냉면집": "naengmyeon", "복어취급": "pufferfish", "출장조리": "catering", "기타": "other"}
BATCH = 5000


# ---------------------------------------------------------------- download / verify
def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(refresh: bool = False) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"files": {}}
    for key, ds in DATASETS.items():
        path = RAW_DIR / ds["file"]
        if path.exists() and not refresh:
            print(f"keep {path.name} (exists; --refresh to download again)")
            continue
        form = {"srvType": "S", "infId": ds["infId"], "serviceKind": "1", "pageNo": "1", "strOrderby": "",
                "filterCol": "필터선택", "txtFilter": ""}
        req = urllib.request.Request(DOWNLOAD_URL, data=urllib.parse.urlencode(form).encode(), method="POST",
                                     headers={"User-Agent": "golmok-scale-build/1 (public bulk file)",
                                              "Referer": ds["page"]})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=1800) as r, open(path, "wb") as fh:
            while chunk := r.read(1 << 20):
                fh.write(chunk)
        print(f"got  {path.name} {path.stat().st_size:,} bytes in {time.time() - t0:.0f}s")
        time.sleep(3)  # one request at a time, politely
        manifest["files"][key] = {"file": ds["file"], "dataset": ds["infId"], "title": ds["title"],
                                  "page": ds["page"], "downloadUrl": DOWNLOAD_URL, "method": "POST",
                                  "form": form, "encoding": "cp949",
                                  "retrievedOn": date.today().isoformat(), "bytes": path.stat().st_size,
                                  "sha256": _sha256(path)}
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifest


def record_existing(retrieved_on: str) -> dict:
    """Write manifest entries for raw files that were downloaded by hand (same URL and form)."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"files": {}}
    for key, ds in DATASETS.items():
        path = RAW_DIR / ds["file"]
        form = {"srvType": "S", "infId": ds["infId"], "serviceKind": "1", "pageNo": "1", "strOrderby": "",
                "filterCol": "필터선택", "txtFilter": ""}
        manifest["files"][key] = {"file": ds["file"], "dataset": ds["infId"], "title": ds["title"],
                                  "page": ds["page"], "downloadUrl": DOWNLOAD_URL, "method": "POST", "form": form,
                                  "encoding": "cp949", "retrievedOn": retrieved_on,
                                  "bytes": path.stat().st_size, "sha256": _sha256(path)}
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifest


def verify() -> bool:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ok = True
    for key, m in manifest["files"].items():
        got = _sha256(RAW_DIR / m["file"])
        same = got == m["sha256"]
        ok &= same
        print(f"{'ok  ' if same else 'DIFF'} {m['file']} sha256 {got}"
              + ("" if same else f" (manifest {m['sha256']}; the portal file changed since {m['retrievedOn']})"))
    return ok


# ---------------------------------------------------------------- prepare rows
def _csv(name: str):
    with open(RAW_DIR / DATASETS[name]["file"], encoding="cp949", errors="replace", newline="") as fh:
        yield from csv.DictReader(fh)


def _years(d0: str, d1: date) -> int:
    y, m, d = (int(x) for x in d0.split("-"))
    return d1.year - y - ((d1.month, d1.day) < (m, d))


def prepare(as_of: str, retrieved: dict) -> dict:
    from pyproj import Transformer
    to_wgs = Transformer.from_crs(TM_5174, "EPSG:4326", always_xy=True)
    asof = date.fromisoformat(as_of)
    districts: dict[str, dict] = {}

    def district(ko: str) -> str:
        en = DISTRICTS_EN.get(ko, romanize(ko))
        districts.setdefault(en, {"id": en, "name": en, "nameKo": ko})
        return en

    stats = Counter()
    # ---- events: every listing row whose end date is on/after as_of (current and upcoming)
    ev_src = {"sid": "s_" + short_hash(DATASETS["events"]["page"]), "url": DATASETS["events"]["page"]}
    raw_events = []
    for r in _csv("events"):
        stats["eventRows"] += 1
        end = r["종료일"][:10]
        if end < as_of:
            continue
        stats["eventsCurrent"] += 1
        url = r["문화포털상세URL"]
        if "cultcode=" not in url:
            stats["eventsNoId"] += 1
            continue
        try:
            lat, lon = float(r["위도(X좌표)"]), float(r["경도(Y좌표)"])
        except ValueError:
            lat = lon = None
        if lat is not None and not (37.3 < lat < 37.8 and 126.6 < lon < 127.3):
            lat = lon = None  # outside Seoul's box: keep the event, no location
        raw_events.append({"id": "seoul-" + url.split("cultcode=")[1].split("&")[0], "nameKo": r["공연/행사명"],
                           "kindKo": r["분류"], "kind": "festival" if r["분류"].startswith("축제")
                           else KIND_OF.get(r["분류"], "other"),
                           "startDate": r["시작일"][:10], "endDate": end, "schedule": r["행사시간"] or None,
                           "venueKo": r["장소"].strip() or "(unknown venue)", "districtKo": r["자치구"].strip(),
                           "free": r["유무료"].strip() == "무료", "lat": lat, "lon": lon, "officialUrl": url})
    rooms: dict[str, set] = defaultdict(set)
    for e in raw_events:
        rooms[venue_key(e)].add(e["venueKo"])
    venues, kinds, ev_rows = {}, {}, []
    for e in raw_events:
        vid = venue_key(e)
        dist = district(e["districtKo"]) if e["districtKo"] else None
        building = sorted(rooms[vid])[0]
        venues.setdefault(vid, {"id": vid, "name": romanize(building), "nameKo": building, "nameEn": None,
                                "nameEnSource": "romanized by Golmok", "rooms": " | ".join(sorted(rooms[vid])),
                                "lat": e["lat"], "lon": e["lon"], "district": dist})
        kid = slug(e["kind"])
        kko = KINDS_KO.get(e["kind"]) or KIND_KO_EXTRA.get(e["kind"], "")
        kinds.setdefault(kid, {"id": kid, "name": e["kind"], "nameKo": kko})
        latest, parsed = parse_schedule(e["schedule"])
        kind_title = e["kind"][:1].upper() + e["kind"][1:]
        ev_rows.append({**e, "name": f"{kind_title} at {venues[vid]['name']}", "nameEn": None, "nameEnSource": None,
                        "nameRomanized": romanize(e["nameKo"]), "kindKo": kko, "latestTimeByDay": latest,
                        "scheduleParsed": parsed, "venue": vid, "kindId": kid,
                        "text": f"{e['nameKo']}. {kko} ({e['kind']}). {e['venueKo']}"})
    # ---- restaurants: open ("영업/정상") licences with coordinates
    pl_src = {"sid": "s_" + short_hash(DATASETS["restaurants"]["page"]), "url": DATASETS["restaurants"]["page"]}
    areas: dict[str, dict] = {}
    pl_rows, seen = [], set()
    for r in _csv("restaurants"):
        stats["restaurantRows"] += 1
        if r["영업상태명"].strip() != "영업/정상":
            continue
        stats["restaurantsOpen"] += 1
        x, y = r["좌표정보(X)"].strip(), r["좌표정보(Y)"].strip()
        lic = r["인허가일자"].strip()[:10]
        if not x or not y:
            stats["restaurantsOpenNoCoords"] += 1
            continue
        if len(lic) != 10:
            stats["restaurantsOpenNoLicenceDate"] += 1
            continue
        lon, lat = to_wgs.transform(float(x), float(y))
        if not (37.3 < lat < 37.8 and 126.6 < lon < 127.3):
            stats["restaurantsOpenOutsideSeoulBox"] += 1
            continue
        pid = "lic-" + r["관리번호"].strip()
        if pid in seen:
            stats["restaurantsDuplicateId"] += 1
            continue
        seen.add(pid)
        jibun, road = r["지번주소"].strip(), r["도로명주소"].strip()
        parts = (jibun or road).split()
        gu = parts[1] if len(parts) > 1 and parts[1].endswith("구") else None
        dong = parts[2] if jibun and len(parts) > 2 else None
        area_id = None
        if gu:
            dist = district(gu)
            if dong:
                area_id = slug(f"{dist} {romanize(dong)}")
                areas.setdefault(area_id, {"id": area_id, "name": f"{romanize(dong)} ({dist})", "nameKo": dong,
                                           "district": dist})
        cat_ko = r["업태구분명"].strip()
        name_ko = r["사업장명"].strip()
        pl_rows.append({"id": pid, "type": "restaurant", "name": romanize(name_ko), "nameKo": name_ko,
                        "nameEn": None, "nameEnSource": "romanized by Golmok",
                        "category": CATEGORY_OF.get(cat_ko, romanize(cat_ko) if cat_ko else None),
                        "categoryKo": cat_ko or None, "addressKo": road or jibun, "lat": round(lat, 7),
                        "lon": round(lon, 7), "licensedSince": lic, "yearsInBusiness": _years(lic, asof),
                        "lastCheckedOn": retrieved["restaurants"], "area": area_id})
    stats["restaurantsKept"] = len(pl_rows)
    stats["restaurants30y"] = sum(1 for p in pl_rows if p["yearsInBusiness"] >= 30)
    stats["events"] = len(ev_rows)
    sources = [
        {"id": ev_src["sid"], "url": ev_src["url"], "publisher": PUBLISHER, "name": PUBLISHER,
         "kind": "event listing", "recheckDays": 14},
        {"id": pl_src["sid"], "url": pl_src["url"], "publisher": PUBLISHER + " (LOCALDATA licence records)",
         "name": PUBLISHER, "kind": "licence record", "recheckDays": 365},
    ]
    ev_fields = "district, endDate, free, kind, lat, lon, nameKo, schedule, startDate, venue"
    pl_fields = "address_ko, category, lat, license_date, lng, name_ko, years_in_business"
    return {"events": ev_rows, "places": pl_rows, "venues": list(venues.values()), "kinds": list(kinds.values()),
            "districts": list(districts.values()), "areas": list(areas.values()), "sources": sources,
            "evSource": {"sid": ev_src["sid"], "retrievedOn": retrieved["events"], "fields": ev_fields},
            "plSource": {"sid": pl_src["sid"], "retrievedOn": retrieved["restaurants"], "fields": pl_fields},
            "stats": dict(stats)}


# ---------------------------------------------------------------- NEAR candidates (grid), exact metres in Cypher
def near_candidates(events: list[dict], places: list[dict], radius: float) -> list[dict]:
    cell = radius / 111_000  # degrees latitude per cell ~= radius
    grid: dict[tuple, list] = defaultdict(list)
    for p in places:
        grid[(int(p["lat"] / cell), int(p["lon"] / cell))].append(p)
    out = []
    for e in events:
        if e["lat"] is None:
            continue
        ci, cj = int(e["lat"] / cell), int(e["lon"] / cell)
        coslat = math.cos(math.radians(e["lat"]))
        for di in range(-1, 2):
            for dj in range(-2, 3):  # a longitude cell is narrower in metres
                for p in grid.get((ci + di, cj + dj), ()):
                    dy = (p["lat"] - e["lat"]) * 111_195
                    dx = (p["lon"] - e["lon"]) * 111_195 * coslat
                    if dx * dx + dy * dy <= (radius * 1.02) ** 2:
                        out.append({"e": e["id"], "p": p["id"]})
    return out


def _batched(conn, q: str, rows: list[dict], size: int = BATCH):
    for i in range(0, len(rows), size):
        _x(conn, q, {"rows": rows[i:i + size]})


# ---------------------------------------------------------------- build
def build(as_of: str = AS_OF, embed: bool = True) -> dict:
    out = OUT.resolve()
    assert out != (ROOT / DB_PATH).resolve(), "refusing to write the demo store"
    import relate
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    retrieved = {k: v["retrievedOn"] for k, v in manifest["files"].items()}
    t0 = time.time()
    timings = {}
    rows = prepare(as_of, retrieved)
    timings["prepare"] = round(time.time() - t0, 1)
    if embed:  # events only: cheap (a few hundred texts). Places (100k+) are not embedded.
        t = time.time()
        from golmok.embed import embed as do_embed
        for r, v in zip(rows["events"], do_embed([r["text"] for r in rows["events"]])):
            r["embedding"] = v
        timings["embedEvents"] = round(time.time() - t, 1)
    tmp = out.with_name(out.stem + ".building.rl")
    if tmp.exists():
        tmp.unlink()
    conn = relate.connect(str(tmp))
    try:
        t = time.time()
        for label in LABELS:
            _x(conn, f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
        _x(conn, "UNWIND $rows AS r CREATE (:District {id: r.id, name: r.name, nameKo: r.nameKo})",
           {"rows": rows["districts"]})
        _x(conn, "UNWIND $rows AS r CREATE (:Kind {id: r.id, name: r.name, nameKo: r.nameKo})", {"rows": rows["kinds"]})
        _x(conn, "UNWIND $rows AS r CREATE (:Source {id: r.id, name: r.name, url: r.url, publisher: r.publisher, "
                 "kind: r.kind, recheckDays: r.recheckDays})", {"rows": rows["sources"]})
        _x(conn, """UNWIND $rows AS r
            CREATE (v:Venue {id: r.id, name: r.name, nameKo: r.nameKo, nameEn: r.nameEn, nameEnSource: r.nameEnSource,
                             rooms: r.rooms,
                             location: CASE WHEN r.lat IS NULL THEN null ELSE point({latitude: r.lat, longitude: r.lon}) END})
            WITH v, r MATCH (d:District {id: r.district}) CREATE (v)-[:IN_DISTRICT]->(d)""", {"rows": rows["venues"]})
        _batched(conn, """UNWIND $rows AS r
            CREATE (a:Area {id: r.id, name: r.name, nameKo: r.nameKo})
            WITH a, r MATCH (d:District {id: r.district}) CREATE (a)-[:PART_OF]->(d)""", rows["areas"])
        emb = "embedding: vector(r.embedding, %d, FLOAT32)," % EMBED_DIMS if embed else ""
        _x(conn, f"""UNWIND $rows AS r
            CREATE (e:Event {{id: r.id, name: r.name, nameKo: r.nameKo, nameRomanized: r.nameRomanized,
                    nameEn: r.nameEn, nameEnSource: r.nameEnSource,
                    latestTimeByDay: r.latestTimeByDay, scheduleParsed: r.scheduleParsed,
                    kind: r.kind, kindKo: r.kindKo, venueKo: r.venueKo,
                    startDate: date(r.startDate), endDate: date(r.endDate), schedule: r.schedule, free: r.free,
                    officialUrl: r.officialUrl, {emb}
                    location: CASE WHEN r.lat IS NULL THEN null ELSE point({{latitude: r.lat, longitude: r.lon}}) END}})
            WITH e, r
            MATCH (v:Venue {{id: r.venue}}), (k:Kind {{id: r.kindId}})
            CREATE (e)-[:HELD_AT]->(v), (e)-[:OF_KIND]->(k)""", {"rows": rows["events"]})
        timings["eventsVenues"] = round(time.time() - t, 1)
        t = time.time()
        _batched(conn, """UNWIND $rows AS r
            CREATE (p:Place:Restaurant {id: r.id, type: r.type, name: r.name, nameKo: r.nameKo, nameEn: r.nameEn,
                    nameEnSource: r.nameEnSource, category: r.category, categoryKo: r.categoryKo,
                    addressKo: r.addressKo, licensedSince: date(r.licensedSince),
                    yearsInBusiness: r.yearsInBusiness, lastCheckedOn: date(r.lastCheckedOn),
                    location: point({latitude: r.lat, longitude: r.lon})})""", rows["places"])
        timings["places"] = round(time.time() - t, 1)
        t = time.time()
        _batched(conn, """UNWIND $rows AS r MATCH (p:Place {id: r.id}), (a:Area {id: r.area})
            CREATE (p)-[:IN_AREA]->(a)""", [{"id": p["id"], "area": p["area"]} for p in rows["places"] if p["area"]])
        timings["inArea"] = round(time.time() - t, 1)
        t = time.time()
        es, ps = rows["evSource"], rows["plSource"]
        _x(conn, """MATCH (s:Source {id: $sid}) UNWIND $ids AS id MATCH (o:Event {id: id})
            CREATE (o)-[:SOURCED_FROM {retrievedOn: date($on), fields: $fields}]->(s)""",
           {"sid": es["sid"], "on": es["retrievedOn"], "fields": es["fields"], "ids": [e["id"] for e in rows["events"]]})
        ids = [p["id"] for p in rows["places"]]
        for i in range(0, len(ids), BATCH):
            _x(conn, """MATCH (s:Source {id: $sid}) UNWIND $ids AS id MATCH (o:Place {id: id})
                CREATE (o)-[:SOURCED_FROM {retrievedOn: date($on), fields: $fields}]->(s)""",
               {"sid": ps["sid"], "on": ps["retrievedOn"], "fields": ps["fields"], "ids": ids[i:i + BATCH]})
        timings["sourcedFrom"] = round(time.time() - t, 1)
        # NEAR: Python grid only proposes pairs; metres come from point.distance in Cypher, as in golmok.build.
        t = time.time()
        pairs = near_candidates(rows["events"], rows["places"], NEAR_MAX_METERS)
        rows["stats"]["nearCandidates"] = len(pairs)
        _batched(conn, f"""UNWIND $rows AS r MATCH (e:Event {{id: r.e}}), (p:Place {{id: r.p}})
            WITH e, p, point.distance(e.location, p.location) AS m WHERE m <= {NEAR_MAX_METERS}
            CREATE (e)-[:NEAR {{meters: toInteger(round(m)),
                                walkMin: toInteger(ceil(m / {WALK_METERS_PER_MIN}.0))}}]->(p)""", pairs, 20000)
        timings["near"] = round(time.time() - t, 1)
        t = time.time()
        _x(conn, "CREATE FULLTEXT INDEX event_text IF NOT EXISTS FOR (e:Event) "
                 "ON EACH [e.name, e.nameKo, e.nameRomanized, e.kind, e.kindKo, e.venueKo, e.schedule]")
        _x(conn, "CREATE FULLTEXT INDEX place_text IF NOT EXISTS FOR (p:Place) "
                 "ON EACH [p.name, p.nameKo, p.category, p.addressKo]")
        timings["fulltext"] = round(time.time() - t, 1)
        if embed:
            t = time.time()
            _x(conn, f"""CREATE VECTOR INDEX event_embedding IF NOT EXISTS FOR (e:Event) ON (e.embedding)
                WITH [e.free, e.startDate, e.endDate]
                OPTIONS {{indexConfig: {{`vector.dimensions`: {EMBED_DIMS}, `vector.similarity_function`: 'cosine'}}}}""")
            _x(conn, f"""MATCH (a:Event)
                CALL (a) {{
                  MATCH (b:Event) SEARCH b IN (VECTOR INDEX event_embedding FOR a.embedding LIMIT {SIMILAR_K + 1}) SCORE AS s
                  WITH b, s WHERE b <> a
                  RETURN b, s ORDER BY s DESC LIMIT {SIMILAR_K}
                }}
                CREATE (a)-[:SIMILAR_TO {{score: round(s, 4)}}]->(b)""")
            timings["vector"] = round(time.time() - t, 1)
        stats = graph_counts(conn)
    finally:
        conn.close()
    os.replace(tmp, out)
    stats["prepare"] = rows["stats"]
    stats["asOf"] = as_of
    stats["retrievedOn"] = retrieved
    stats["timings"] = timings
    stats["seconds"] = round(time.time() - t0, 1)
    stats["bytes"] = out.stat().st_size
    stats["embeddings"] = "events only (local fastembed); places not embedded" if embed else "none"
    return stats


# ---------------------------------------------------------------- bench
AREA_POINTS = {  # station exits used only to pick events "around" an area for the sample answers
    "Hongdae": (37.5572, 126.9245), "Itaewon": (37.5345, 126.9946), "Seongsu": (37.5446, 127.0557),
    "Jamsil": (37.5133, 127.1001), "Gangnam": (37.4979, 127.0276), "Euljiro": (37.5660, 126.9910),
}
TONIGHT = (ROOT / "queries" / "01_tonight.cypher").read_text(encoding="utf-8")
WALK = (ROOT / "queries" / "05_walk_chain.cypher").read_text(encoding="utf-8")
# Tonight (01) around a point: the same rules, plus point.distance from the area point (km radius).
TONIGHT_NEAR = """
WITH date($date) AS day, point({latitude: $lat, longitude: $lon}) AS here
MATCH (k:Kind)<-[:OF_KIND]-(e:Event)-[:HELD_AT]->(v:Venue)
WHERE e.free AND e.startDate <= day AND day <= e.endDate AND point.distance(e.location, here) <= $radius
WITH day, here, k, e, v, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime
WHERE lastTime <> '-' AND (lastTime = '?' OR lastTime > '18:00')
MATCH (e)-[n:NEAR]->(p:Restaurant)-[psf:SOURCED_FROM]->(ps:Source)
WHERE n.walkMin <= 10 AND duration.between(p.licensedSince, day).years >= 30 AND psf.fields CONTAINS 'license_date'
WITH day, here, k, e, v, lastTime, p, n, ps, psf ORDER BY n.meters
WITH day, here, k, e, v, lastTime, collect({p: p, n: n, ps: ps, psf: psf})[0] AS best
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
RETURN e.id AS eventId, e.nameKo AS event, k.name AS kind, e.schedule AS schedule, lastTime AS runsUntil,
       v.nameKo AS venue, toInteger(point.distance(e.location, here)) AS metersFromArea,
       best.p.nameKo AS restaurantKo, best.p.categoryKo AS categoryKo, toString(best.p.licensedSince) AS licensedSince,
       duration.between(best.p.licensedSince, day).years AS years, best.n.meters AS meters, best.n.walkMin AS walkMin,
       es.url AS eventSource, toString(esf.retrievedOn) AS eventRetrievedOn,
       best.ps.url AS placeSource, toString(best.psf.retrievedOn) AS placeRetrievedOn
ORDER BY metersFromArea, eventId
LIMIT 5
"""
DISTANCE = """
WITH point({latitude: $lat, longitude: $lon}) AS here
MATCH (p:Restaurant)
WHERE point.distance(p.location, here) <= 300 AND p.yearsInBusiness >= 30
RETURN p.nameKo AS restaurantKo, p.categoryKo AS categoryKo, toString(p.licensedSince) AS licensedSince,
       toInteger(point.distance(p.location, here)) AS meters
ORDER BY meters LIMIT 5
"""
COUNT_30 = "MATCH (p:Restaurant) WHERE p.yearsInBusiness >= 30 RETURN count(p) AS n"

WALK_LIMIT_S, WALK_LIMIT_MB = 60, 1500


def walk_once(sid: str, date_: str, legs: str) -> dict:
    """One walk-chain measurement (05_walk_chain.cypher with the quantifier set to {legs}); prints JSON."""
    import relate
    q = WALK.replace("){1,3}", "){" + legs + "}")
    conn = relate.connect(str(OUT), read_only=True)
    try:
        out, ms, all_ms = _median_ms(conn, q, {"date": date_, "eventId": sid, "maxWalkMin": 10})
    finally:
        conn.close()
    return {"start": sid, "date": date_, "legs": legs, "query": "queries/05_walk_chain.cypher" +
            ("" if legs == "1,3" else f" with {{{legs}}} instead of {{1,3}}"), "rows": len(out), "medianMs": ms,
            "ms": all_ms, "sample": [{"event": r["event"], "legs": r["legs"], "walkMin": r["walkMin"],
                                      "path": [h["nameKo"] for h in r["hops"]]} for r in out[:3]]}


def _guarded_walk(sid: str, date_: str, legs: str) -> dict:
    import subprocess
    p = subprocess.Popen([sys.executable, "-u", __file__, "walk1", sid, date_, legs], cwd=ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    t0, killed = time.time(), None
    while p.poll() is None:
        time.sleep(0.5)
        mb = None
        if os.name == "nt":
            line = subprocess.run(["tasklist", "/FI", f"PID eq {p.pid}", "/FO", "CSV", "/NH"], capture_output=True,
                                  text=True, encoding="cp949", errors="replace").stdout
            digits = "".join(ch for ch in line.split('","')[-1] if ch.isdigit()) if '","' in line else ""
            mb = int(digits) // 1024 if digits else None
        if time.time() - t0 > WALK_LIMIT_S or (mb and mb > WALK_LIMIT_MB):
            killed = f"stopped after {time.time() - t0:.0f} s"
            if os.name == "nt":  # the venv python.exe is a launcher: stop the whole process tree
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
            p.kill()
            break
    out, err = p.communicate()
    elapsed = round(time.time() - t0, 1)
    if killed:
        return {"start": sid, "date": date_, "legs": legs, "killed": killed, "limits": {"seconds": WALK_LIMIT_S,
                                                                                         "memoryMB": WALK_LIMIT_MB}}
    if p.returncode != 0 or not out.strip():
        last = (err.strip().splitlines() or ["(no stderr)"])[-1]
        return {"start": sid, "date": date_, "legs": legs, "error": last[:400], "secondsUntilError": elapsed}
    return json.loads(out.strip().splitlines()[-1])


def _median_ms(conn, q, params, n=5):
    from golmok.db import rows as run, statement
    s = statement(q)
    times, out = [], None
    for _ in range(n):
        t = time.perf_counter()
        out = run(conn, s, params)
        times.append((time.perf_counter() - t) * 1000)
    return out, round(statistics.median(times), 1), [round(x, 1) for x in times]


def bench(dates=("2026-12-11", "2026-12-12", "2026-12-18", "2026-12-24")) -> dict:
    import relate
    res = {"store": str(OUT.relative_to(ROOT)), "bytes": OUT.stat().st_size, "runs": 5, "tonight": [],
           "tonightByArea": [], "walkChain": [], "distance": []}
    conn = relate.connect(str(OUT), read_only=True)
    try:
        for d in dates:
            out, ms, all_ms = _median_ms(conn, TONIGHT, {"date": d})
            res["tonight"].append({"date": d, "rows": len(out), "medianMs": ms, "ms": all_ms,
                                   "sample": [{k: r[k] for k in ("event", "kind", "runsUntil", "venue", "restaurantKo",
                                                                 "licensedSince", "years", "meters", "walkMin",
                                                                 "eventSource", "eventRetrievedOn", "placeSource",
                                                                 "placeRetrievedOn")} for r in out[:3]]})
            print(f"tonight {d}: {len(out)} rows, median {ms} ms", flush=True)
        for area, (lat, lon) in AREA_POINTS.items():
            for d in dates[:2]:
                out, ms, all_ms = _median_ms(conn, TONIGHT_NEAR, {"date": d, "lat": lat, "lon": lon, "radius": 2000})
                res["tonightByArea"].append({"area": area, "date": d, "radiusM": 2000, "rows": len(out),
                                             "medianMs": ms, "ms": all_ms, "sample": out[:3]})
                print(f"tonight near {area} {d}: {len(out)} rows, median {ms} ms")
        # walk chain (05): in a child process with a time and memory limit, because on a dense graph the
        # 1..3-leg quantified path can grow without bound. Legs 1 and 2 are also measured, as variants of 05.
        starts = [r["eventId"] for r in _median_ms(conn, TONIGHT, {"date": dates[0]}, 1)[0]]
        for i, sid in enumerate(list(dict.fromkeys(starts))[:3]):
            for legs in (("1,1", "1,2", "1,3") if i == 0 else ("1,1",)):
                r = _guarded_walk(sid, dates[0], legs)
                res["walkChain"].append(r)
                print(f"walk chain from {sid} legs {{{legs}}}: {r.get('rows')} rows, median {r.get('medianMs')} ms"
                      f" {r.get('killed') or r.get('error') or ''}", flush=True)
        for area, (lat, lon) in AREA_POINTS.items():
            out, ms, all_ms = _median_ms(conn, DISTANCE, {"lat": lat, "lon": lon})
            res["distance"].append({"area": area, "rows": len(out), "medianMs": ms, "ms": all_ms, "sample": out[:3]})
            print(f"point.distance 300 m around {area}: {len(out)} rows, median {ms} ms")
        res["restaurants30y"] = _median_ms(conn, COUNT_30, {}, 1)[0][0]["n"]
    finally:
        conn.close()
    return res


def mcp_probe(relate_bin: str | None = None) -> dict:
    """Start `relate serve --mcp stdio --read-only --safe` on the scale store and call read_cypher, like
    scripts/check_mcp.py does for the demo store."""
    import shutil
    import subprocess
    exe = relate_bin or shutil.which("relate") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" /
                                                        "relate" / "relate.exe")
    args = [exe, "serve", "--mcp", "stdio", "--database", str(OUT.relative_to(ROOT)), "--read-only", "--safe"]
    p = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, encoding="utf-8", env={**os.environ, "RELATE_TELEMETRY": "0"})
    out = {"command": "relate serve --mcp stdio --database data/scale/golmok_seoul.rl --read-only --safe",
           "calls": []}

    def call(i, method, params=None):
        msg = {"jsonrpc": "2.0", "id": i, "method": method, **({"params": params} if params is not None else {})}
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    try:
        call(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "golmok-scale-check", "version": "1"}})
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        tools = [t["name"] for t in call(2, "tools/list", {})["result"]["tools"]]
        out["tools"] = tools
        probes = [("counts", "MATCH (p:Restaurant) WITH count(p) AS restaurants MATCH (e:Event) "
                             "RETURN restaurants, count(e) AS events LIMIT 1", {}),
                  ("tonight", TONIGHT, {"date": "2026-12-11"}),
                  ("tonightNearItaewon", TONIGHT_NEAR, {"date": "2026-12-11", "lat": AREA_POINTS["Itaewon"][0],
                                                        "lon": AREA_POINTS["Itaewon"][1], "radius": 2000}),
                  ("unboundedRefused", "MATCH (p:Restaurant) RETURN p.nameKo", {})]
        from golmok.db import statement
        for i, (name, q, params) in enumerate(probes, 3):
            t = time.perf_counter()
            r = call(i, "tools/call", {"name": "read_cypher",
                                       "arguments": {"statement": statement(q), "parameters": params}})
            ms = round((time.perf_counter() - t) * 1000, 1)
            text = r["result"]["content"][0]["text"]
            err = bool(r["result"].get("isError")) or text.startswith("Error")
            n = None
            if not err:
                data = json.loads(text)
                n = len(data.get("rows", data) if isinstance(data, dict) else data)
            out["calls"].append({"name": name, "error": err, "rows": n, "roundTripMs": ms,
                                 "text": text[:400] if err or name == "counts" else None})
            print(f"{'refused' if err else 'ok':8} {name}: rows={n} {ms} ms")
    finally:
        p.kill()
        p.wait()
    return out


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    if len(sys.argv) > 1 and sys.argv[1] == "walk1":  # internal: one guarded walk-chain measurement
        print(json.dumps(walk_once(*sys.argv[2:5]), ensure_ascii=False))
        return 0
    ap.add_argument("step", choices=["download", "record", "verify", "build", "bench", "mcp", "all"])
    ap.add_argument("--refresh", action="store_true", help="download again even if the raw file exists")
    ap.add_argument("--retrieved-on", default=date.today().isoformat(), help="for `record`")
    ap.add_argument("--as-of", default=AS_OF, help="events ending before this date are left out")
    ap.add_argument("--no-embed", action="store_true")
    a = ap.parse_args()
    if a.step in ("download", "all"):
        download(a.refresh)
    if a.step == "record":
        record_existing(a.retrieved_on)
    if a.step in ("verify", "all"):
        verify()
    if a.step in ("build", "all"):
        stats = build(a.as_of, embed=not a.no_embed)
        (SCALE_DIR / "build_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1) + "\n",
                                                    encoding="utf-8")
        print(json.dumps(stats, ensure_ascii=False, indent=1))
    if a.step in ("bench", "all"):
        res = bench()
        RESULTS.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    if a.step in ("mcp", "all"):
        res = mcp_probe()
        (SCALE_DIR / "mcp_check.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n",
                                                  encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
