"""Export an allowlisted, public-source-only subset of the TripPups data.

Run once on the author's machine. Paths come from the command line; nothing
here points at a local folder.

    python scripts/export_source.py --events <local-events.json> \
        --places <places.json> --courses <courses.json> --out data/source

Rules (see DATA_SOURCES.md):
* Events: every record comes from Seoul Open Data Plaza dataset OA-23041.
  We keep only the dataset fields we use and write our own English name.
* Places: a field is kept only if a source on a public-sector domain supplied
  it (verification.sources[].fields). Naver/Kakao and other private sources are
  dropped, including as Source records. Records with status "sample" are dropped.
  A place needs a public-sourced Korean or English name to be kept; it gets
  coordinates only if a public source supplied lat and lng.
* Courses: the author's own curation (stop order) is kept; free-text notes are
  dropped. Stops that point to dropped places are removed.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

PUBLIC_DOMAINS = (
    "data.go.kr",
    "localdata.go.kr",
    "seoul.go.kr",
    "visitseoul.net",
    "visitkorea.or.kr",
    "heritage.go.kr",
    "chuncheon.go.kr",
)
PUBLISHERS = {
    "data.seoul.go.kr": "Seoul Open Data Plaza",
    "culture.seoul.go.kr": "Seoul Culture Portal",
    "file.localdata.go.kr": "LOCALDATA (Ministry of the Interior and Safety)",
    "www.data.go.kr": "Public Data Portal (data.go.kr)",
    "english.visitseoul.net": "Visit Seoul (Seoul Tourism Organization)",
    "english.visitkorea.or.kr": "VisitKorea (Korea Tourism Organization)",
    "www.heritage.go.kr": "Korea Heritage Service",
    "mediahub.seoul.go.kr": "Seoul Media Hub",
    "www.chuncheon.go.kr": "Chuncheon City",
}
AS_OF = date(2026, 12, 11)
HERITAGE_PUBLIC = {"baeknyeon"}
COURSE_FILE_URL = "https://github.com/Sweet-Butters/golmok/blob/main/data/source/courses.json"  # 'orae' comes from oraegage.co.kr, not on the allowlist


def is_public(url: str | None) -> bool:
    if not url:
        return False
    host = urlparse(url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in PUBLIC_DOMAINS)


def publisher(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return PUBLISHERS.get(host, host)


def load(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def export_events(raw: list[dict]) -> list[dict]:
    out = []
    for e in raw:
        pt = e.get("point") or {}
        if not is_public(e.get("sourceUrl")):
            continue
        out.append({
            "id": e["id"],
            "nameKo": e["nameKo"],
            "kind": e["kind"],
            "startDate": e["startDate"],
            "endDate": e["endDate"],
            "schedule": e.get("schedule"),
            "venueKo": e["venue"],
            "districtKo": e["district"],
            "free": bool(e["free"]),
            "lat": pt.get("lat"),
            "lon": pt.get("lng"),
            "officialUrl": e.get("officialUrl") if is_public(e.get("officialUrl")) else None,
            "sources": [{
                "url": e["sourceUrl"],
                "publisher": publisher(e["sourceUrl"]),
                "retrievedOn": e["checkedAt"],
                "fields": ["nameKo", "kind", "startDate", "endDate", "schedule",
                           "venue", "district", "free", "lat", "lon"],
            }],
        })
    return out


def years_between(d0: str, d1: date) -> int:
    y, m, d = (int(x) for x in d0.split("-"))
    return d1.year - y - ((d1.month, d1.day) < (m, d))


def export_places(raw: list[dict]) -> tuple[list[dict], dict]:
    out, stats = [], {"in": len(raw), "sample": 0, "no_public_name": 0, "no_public_coords": 0}
    for p in raw:
        ver = p.get("verification") or {}
        if ver.get("status") == "sample":
            stats["sample"] += 1
            continue
        fields: set[str] = set()
        sources = []
        for s in ver.get("sources", []):
            if not is_public(s.get("url")):
                continue
            f = [x for x in s.get("fields", []) if x != "license_mgt_no"]
            if not f:
                continue
            fields |= set(f)
            sources.append({"url": s["url"], "publisher": publisher(s["url"]),
                            "retrievedOn": s["retrieved_on"], "fields": sorted(f)})
        if not ({"name_ko", "name_en"} & fields):
            stats["no_public_name"] += 1
            continue
        has_xy = {"lat", "lng"} <= fields
        if not has_xy:
            stats["no_public_coords"] += 1
        heritage = [h for h in p.get("heritage", []) if h in HERITAGE_PUBLIC] if "heritage" in fields else []
        rec = {
            "id": p["id"],
            "type": p["type"],
            "area": p["area"],
            "nameKo": p["name_ko"] if "name_ko" in fields else None,
            "nameEn": p["name_en"] if "name_en" in fields else None,
            "category": p["category"] if "category" in fields else None,
            "addressKo": p["address_ko"] if "address_ko" in fields else None,
            "lat": p["lat"] if has_xy else None,
            "lon": p["lng"] if has_xy else None,
            "licensedSince": p["license_date"] if "license_date" in fields else None,
            "yearsInBusiness": (years_between(p["license_date"], AS_OF)
                                if "license_date" in fields and p.get("license_date") else None),
            "heritage": heritage,
            "lastCheckedOn": ver.get("last_checked_on"),
            "sources": sources,
        }
        out.append(rec)
    stats["out"] = len(out)
    return out, stats


def export_courses(raw: list[dict], kept_ids: set[str]) -> list[dict]:
    out = []
    for c in raw:
        stops = [s for s in c["stops"] if s["place_id"] in kept_ids]
        # The stop order is the author's own curation, so the course's source is the committed course file,
        # not the public records of the places on it (those are linked from each Place).
        srcs = [{"url": COURSE_FILE_URL, "publisher": "Golmok author (TripPups course curation)",
                 "retrievedOn": c.get("verification", {}).get("last_checked_on"),
                 "fields": ["title", "theme", "stop order"]}]
        out.append({
            "id": c["id"],
            "titleEn": c["title_en"],
            "titleKo": c["title_ko"],
            "theme": c["theme"],
            "area": c["area"],
            "curatedBy": "author (TripPups prior work)",
            "stops": [{"order": i + 1, "originalOrder": s["order"], "placeId": s["place_id"]}
                      for i, s in enumerate(stops)],
            "sources": srcs,
        })
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--events", required=True)
    ap.add_argument("--places", required=True)
    ap.add_argument("--courses", required=True)
    ap.add_argument("--out", default="data/source")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    events = export_events(load(a.events))
    places, pstats = export_places(load(a.places))
    courses = export_courses(load(a.courses), {p["id"] for p in places})
    for name, data in (("events", events), ("places", places), ("courses", courses)):
        (out / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    blob = json.dumps([events, places, courses], ensure_ascii=False).lower()
    bad = [w for w in ("naver", "kakao", "license_mgt_no", "local_tip") if w in blob]
    print(f"events={len(events)} places={len(places)} courses={len(courses)} place_stats={pstats}")
    if bad:
        print("FORBIDDEN STRINGS FOUND:", bad, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
