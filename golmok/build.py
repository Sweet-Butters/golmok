"""Build data/golmok.rl from data/source/*.json.

The build writes to a temporary store, checks it, closes the writer and only
then moves it into place, so readers (CLI, MCP, Python) never see a half-built
file and never share the store with a writer. Re-check receipts (Verification
nodes) in the store being replaced are copied into the new one.
"""
from __future__ import annotations

import json
import math
import os
import time
from collections import Counter
from pathlib import Path

import relate

from .common import (AREAS, DB_PATH, DISTRICTS_EN, EMBED_DIMS, HERITAGE, KINDS_KO, NEAR_MAX_METERS,
                     OUT_OF_COVERAGE_AREAS, ROOT, SIMILAR_K, SOURCE_DIR, WALK_METERS_PER_MIN, parse_schedule,
                     romanize, short_hash, slug, source_policy, venue_key)

MT = "machine-translated"

LABELS = ["Event", "Venue", "District", "Kind", "Place", "Area", "Heritage", "Course", "Source"]


def _load(name: str):
    return json.loads((ROOT / SOURCE_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _source_rows(owner_label: str, owner_id: str, sources: list[dict]):
    for s in sources:
        yield {"label": owner_label, "owner": owner_id, "sid": "s_" + short_hash(s["url"]), "url": s["url"],
               "publisher": s["publisher"], "retrievedOn": s["retrievedOn"], "fields": ", ".join(s["fields"])}


def prepare() -> dict:
    """Turn source JSON into row lists for UNWIND."""
    events, places, courses = _load("events"), _load("places"), _load("courses")
    places = [p for p in places if p["area"] not in OUT_OF_COVERAGE_AREAS]
    names_path = ROOT / SOURCE_DIR / "names_en.json"
    names = json.loads(names_path.read_text(encoding="utf-8")) if names_path.exists() else {}
    ven_ko, ven_en = names.get("venuesKo", {}), names.get("venues", {})
    ev_en, pl_en = names.get("events", {}), names.get("places", {})
    districts: dict[str, dict] = {}

    def district(ko: str) -> str:
        en = DISTRICTS_EN.get(ko, romanize(ko))
        districts.setdefault(en, {"id": en, "name": en, "nameKo": ko})
        return en

    venues: dict[str, dict] = {}
    kinds: dict[str, dict] = {}
    ev_rows, src_rows = [], []
    rooms: dict[str, set] = {}
    for e in events:
        rooms.setdefault(venue_key(e), set()).add(e["venueKo"])
    for e in events:
        vid = venue_key(e)
        dist = district(e["districtKo"])
        building = ven_ko.get(vid) or sorted(rooms[vid])[0]
        venues.setdefault(vid, {"id": vid, "name": ven_en.get(vid) or romanize(building), "nameKo": building,
                                "nameEn": ven_en.get(vid), "nameEnSource": MT if vid in ven_en else "romanized by Golmok",
                                "rooms": " | ".join(sorted(rooms[vid])),
                                "lat": e["lat"], "lon": e["lon"], "district": dist})
        kid = slug(e["kind"])
        kinds.setdefault(kid, {"id": kid, "name": e["kind"], "nameKo": KINDS_KO.get(e["kind"], "")})
        kind_title = e["kind"][:1].upper() + e["kind"][1:]
        title_en = ev_en.get(e["id"])
        text = f"{e['nameKo']}. {title_en or ''}. {KINDS_KO.get(e['kind'], '')} ({e['kind']})"
        latest, parsed = parse_schedule(e["schedule"])
        ev_rows.append({
            "id": e["id"], "name": title_en or f"{kind_title} at {venues[vid]['name']}", "nameKo": e["nameKo"],
            "nameEn": title_en, "nameEnSource": MT if title_en else None,
            "latestTimeByDay": latest, "scheduleParsed": parsed,
            "nameRomanized": romanize(e["nameKo"]), "kind": e["kind"], "kindKo": KINDS_KO.get(e["kind"], ""),
            "startDate": e["startDate"], "endDate": e["endDate"], "schedule": e["schedule"], "free": e["free"],
            "venueKo": e["venueKo"], "officialUrl": e["officialUrl"], "lat": e["lat"], "lon": e["lon"],
            "venue": vid, "kindId": kid, "text": text})
        src_rows += _source_rows("Event", e["id"], e["sources"])

    areas: dict[str, dict] = {}
    pl_rows, heritage_rows = [], []
    for p in places:
        an, adk = AREAS.get(p["area"], (p["area"].title(), None))
        areas.setdefault(p["area"], {"id": p["area"], "name": an, "district": district(adk) if adk else None})
        name_en = p["nameEn"] or pl_en.get(p["id"])
        name_src = "public source" if p["nameEn"] else (MT if name_en else "romanized by Golmok")
        name = name_en or (romanize(p["nameKo"]) if p["nameKo"] else p["id"])
        text = f"{p['nameKo'] or ''} {name_en or ''}. {p['type']} {p['category'] or ''}"
        pl_rows.append({
            "id": p["id"], "type": p["type"], "name": name, "nameKo": p["nameKo"], "nameEn": name_en,
            "nameEnSource": name_src,
            "category": p["category"], "addressKo": p["addressKo"], "lat": p["lat"], "lon": p["lon"],
            "licensedSince": p["licensedSince"], "yearsInBusiness": p["yearsInBusiness"],
            "lastCheckedOn": p["lastCheckedOn"], "area": p["area"], "text": text})
        for h in p["heritage"]:
            heritage_rows.append({"place": p["id"], "heritage": h})
        src_rows += _source_rows("Place", p["id"], p["sources"])

    co_rows, stop_rows = [], []
    for c in courses:
        co_rows.append({"id": c["id"], "name": c["titleEn"], "nameKo": c["titleKo"], "theme": c["theme"],
                        "area": c["area"], "curatedBy": c["curatedBy"]})
        for s in c["stops"]:
            stop_rows.append({"course": c["id"], "place": s["placeId"], "order": s["order"]})
        src_rows += _source_rows("Course", c["id"], c["sources"])

    merged: dict[tuple, dict] = {}  # one SOURCED_FROM per (owner, source); merge field lists
    for r in src_rows:
        key = (r["label"], r["owner"], r["sid"])
        if key in merged:
            m = merged[key]
            m["fields"] = ", ".join(sorted(set(m["fields"].split(", ")) | set(r["fields"].split(", "))))
            m["retrievedOn"] = max(m["retrievedOn"], r["retrievedOn"])
        else:
            merged[key] = dict(r)
    src_rows = list(merged.values())
    sources = {}
    for r in src_rows:
        kind, days = source_policy(r["url"])
        sources.setdefault(r["sid"], {"id": r["sid"], "url": r["url"], "publisher": r["publisher"],
                                      "name": r["publisher"], "kind": kind, "recheckDays": days})
    heritage = [{"id": k, "name": v[0], "nameKo": v[1], "designatedBy": v[2]} for k, v in HERITAGE.items()]
    return {"events": ev_rows, "places": pl_rows, "courses": co_rows, "stops": stop_rows,
            "venues": list(venues.values()), "districts": list(districts.values()), "kinds": list(kinds.values()),
            "areas": list(areas.values()), "sources": list(sources.values()), "sourced": src_rows,
            "heritage": heritage, "has_heritage": heritage_rows}


def _x(conn, q: str, params: dict | None = None):
    return list(conn.execute(q, params or {}))


def build(db_path: Path = DB_PATH, *, embed: bool = True, verbose: bool = True) -> dict:
    t0 = time.time()
    db_path = db_path if db_path.is_absolute() else ROOT / db_path
    rows = prepare()
    if embed:
        from .embed import embed as do_embed
        for key in ("events", "places"):
            vecs = do_embed([r["text"] for r in rows[key]])
            for r, v in zip(rows[key], vecs):
                r["embedding"] = v
    tmp = db_path.with_name(db_path.stem + ".building.rl")
    if tmp.exists():
        tmp.unlink()
    conn = relate.connect(str(tmp))
    try:
        for label in LABELS:
            _x(conn, f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
        _x(conn, "UNWIND $rows AS r CREATE (:District {id: r.id, name: r.name, nameKo: r.nameKo})",
           {"rows": rows["districts"]})
        _x(conn, "UNWIND $rows AS r CREATE (:Kind {id: r.id, name: r.name, nameKo: r.nameKo})", {"rows": rows["kinds"]})
        _x(conn, "UNWIND $rows AS r CREATE (:Heritage {id: r.id, name: r.name, nameKo: r.nameKo, designatedBy: r.designatedBy})",
           {"rows": rows["heritage"]})
        _x(conn, "UNWIND $rows AS r CREATE (:Source {id: r.id, name: r.name, url: r.url, publisher: r.publisher, kind: r.kind, recheckDays: r.recheckDays})",
           {"rows": rows["sources"]})
        _x(conn, """UNWIND $rows AS r
            CREATE (v:Venue {id: r.id, name: r.name, nameKo: r.nameKo, nameEn: r.nameEn, nameEnSource: r.nameEnSource,
                             rooms: r.rooms,
                             location: CASE WHEN r.lat IS NULL THEN null ELSE point({latitude: r.lat, longitude: r.lon}) END})
            WITH v, r MATCH (d:District {id: r.district}) CREATE (v)-[:IN_DISTRICT]->(d)""", {"rows": rows["venues"]})
        _x(conn, """UNWIND $rows AS r
            CREATE (a:Area {id: r.id, name: r.name})
            WITH a, r MATCH (d:District {id: r.district}) CREATE (a)-[:PART_OF]->(d)""", {"rows": rows["areas"]})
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
        _x(conn, f"""UNWIND $rows AS r
            CREATE (p:Place {{id: r.id, type: r.type, name: r.name, nameKo: r.nameKo, nameEn: r.nameEn,
                    nameEnSource: r.nameEnSource, category: r.category, addressKo: r.addressKo,
                    licensedSince: CASE WHEN r.licensedSince IS NULL THEN null ELSE date(r.licensedSince) END,
                    yearsInBusiness: r.yearsInBusiness, {emb}
                    lastCheckedOn: date(r.lastCheckedOn),
                    location: CASE WHEN r.lat IS NULL THEN null ELSE point({{latitude: r.lat, longitude: r.lon}}) END}})
            WITH p, r
            MATCH (a:Area {{id: r.area}}) CREATE (p)-[:IN_AREA]->(a)""", {"rows": rows["places"]})
        _x(conn, "MATCH (p:Place {type: 'restaurant'}) SET p:Restaurant")
        _x(conn, "MATCH (p:Place {type: 'attraction'}) SET p:Attraction")
        _x(conn, """UNWIND $rows AS r MATCH (p:Place {id: r.place}), (h:Heritage {id: r.heritage})
            CREATE (p)-[:HAS_HERITAGE]->(h)""", {"rows": rows["has_heritage"]})
        _x(conn, "UNWIND $rows AS r CREATE (:Course {id: r.id, name: r.name, nameKo: r.nameKo, theme: r.theme, "
                 "curatedBy: r.curatedBy})", {"rows": rows["courses"]})
        _x(conn, """UNWIND $rows AS r MATCH (c:Course {id: r.course}), (p:Place {id: r.place})
            CREATE (c)-[:HAS_STOP {order: r.order}]->(p)""", {"rows": rows["stops"]})
        for label in ("Event", "Place", "Course"):
            _x(conn, f"""UNWIND $rows AS r WITH r WHERE r.label = '{label}'
                MATCH (o:{label} {{id: r.owner}}), (s:Source {{id: r.sid}})
                CREATE (o)-[:SOURCED_FROM {{retrievedOn: date(r.retrievedOn), fields: r.fields}}]->(s)""",
               {"rows": rows["sourced"]})
        # NEAR: straight-line distance from each event to each place with public coordinates
        _x(conn, f"""MATCH (e:Event), (p:Place) WHERE p.location IS NOT NULL AND e.location IS NOT NULL
            WITH e, p, point.distance(e.location, p.location) AS m WHERE m <= {NEAR_MAX_METERS}
            CREATE (e)-[:NEAR {{meters: toInteger(round(m)),
                                walkMin: toInteger(ceil(m / {WALK_METERS_PER_MIN}.0))}}]->(p)""")
        # Indexes
        _x(conn, "CREATE FULLTEXT INDEX event_text IF NOT EXISTS FOR (e:Event) "
                 "ON EACH [e.name, e.nameKo, e.nameRomanized, e.kind, e.kindKo, e.venueKo, e.schedule]")
        _x(conn, "CREATE FULLTEXT INDEX place_text IF NOT EXISTS FOR (p:Place) "
                 "ON EACH [p.name, p.nameKo, p.category, p.addressKo]")
        if embed:
            _x(conn, f"""CREATE VECTOR INDEX event_embedding IF NOT EXISTS FOR (e:Event) ON (e.embedding)
                WITH [e.free, e.startDate, e.endDate]
                OPTIONS {{indexConfig: {{`vector.dimensions`: {EMBED_DIMS}, `vector.similarity_function`: 'cosine'}}}}""")
            _x(conn, f"""CREATE VECTOR INDEX place_embedding IF NOT EXISTS FOR (p:Place) ON (p.embedding)
                WITH [p.type, p.yearsInBusiness]
                OPTIONS {{indexConfig: {{`vector.dimensions`: {EMBED_DIMS}, `vector.similarity_function`: 'cosine'}}}}""")
            for label, idx in (("Event", "event_embedding"), ("Place", "place_embedding")):
                n = _x(conn, f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"]
                hits = _x(conn, f"""MATCH (a:{label}) WITH a LIMIT 1
                    MATCH (n:{label}) SEARCH n IN (VECTOR INDEX {idx} FOR a.embedding LIMIT 1000) SCORE AS s
                    RETURN count(n) AS n""")[0]["n"]
                if hits != n:
                    raise RuntimeError(f"vector check failed for {label}: SEARCH found {hits} of {n}")
                _x(conn, f"""MATCH (a:{label})
                    CALL (a) {{
                      MATCH (b:{label}) SEARCH b IN (VECTOR INDEX {idx} FOR a.embedding LIMIT {SIMILAR_K + 1}) SCORE AS s
                      WITH b, s WHERE b <> a
                      RETURN b, s ORDER BY s DESC LIMIT {SIMILAR_K}
                    }}
                    CREATE (a)-[:SIMILAR_TO {{score: round(s, 4)}}]->(b)""")
        # Re-check receipts are not in data/source: carry them over from the store being replaced.
        from .recheck import copy_receipts
        receipts = copy_receipts(db_path, conn)
        stats = graph_counts(conn)
        stats["receiptsCarriedOver"] = receipts
    finally:
        conn.close()
    os.replace(tmp, db_path)
    stats["seconds"] = round(time.time() - t0, 1)
    if verbose:
        print(json.dumps(stats, indent=1))
    return stats


def graph_counts(conn) -> dict:
    by_label = {r["label"]: r["n"] for r in _x(conn, "MATCH (n) UNWIND labels(n) AS label "
                                                    "RETURN label, count(*) AS n ORDER BY label")}
    by_type = {r["type"]: r["n"] for r in _x(conn, "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type")}
    nodes = _x(conn, "MATCH (n) RETURN count(n) AS n")[0]["n"]
    rels = _x(conn, "MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"]
    return {"nodes": nodes, "relationships": rels, "byLabel": by_label, "byType": by_type}
