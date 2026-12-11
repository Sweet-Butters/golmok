"""Closest options when `ask` has no strict answer for the request (area, date): presentation only.

Tonight's strict answers are never changed. When none of them fits the request, this adds at most two labelled
options from the graph, each saying which rule it breaks:
  (a) the evening event nearest the named area on that date (distance from the area's restaurants, or from a venue
      named after the place when the store has no Area node for it);
  (b) the 30+ year restaurant nearest that event when none is within the walk limit (stored NEAR edge: straight-line
      metres and walk estimate, up to NEAR_MAX_METERS);
  (c) when that date has no strict pair in the area, the next date that has one.
"""
from __future__ import annotations

import datetime as dt

from .common import WALK_METERS_PER_MIN
from .db import open_read_only, rows
from .eligibility import EXCLUDED_EVENTS

LOOKAHEAD_DAYS = 60  # (c) searches this many days after the requested date
LABEL = "Closest options (outside tonight's rules)"

_EVENING = "WITH date($d) AS day\nWITH day, " + EXCLUDED_EVENTS + """ AS excluded
MATCH (e:Event)
WHERE e.startDate <= day AND e.endDate >= day AND NOT e.id IN excluded AND e.location IS NOT NULL %s
WITH day, e, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime
WHERE lastTime <> '-' AND (lastTime = '?' OR lastTime > $after)
"""

_EVENT_FIELDS = """e.id AS eventId, e.name AS name, e.nameKo AS nameKo, e.kind AS kind, e.free AS free,
       lastTime AS runsUntil, v.nameKo AS venue, dist.name AS district,
       es.url AS eventSource, toString(esf.retrievedOn) AS eventRetrievedOn"""

_STRICT_PLACE = """
  MATCH (e)-[n:NEAR]->(p:Restaurant)-[psf:SOURCED_FROM]->(ps:Source)
  WHERE n.walkMin <= $walk AND duration.between(p.licensedSince, day).years >= $years
    AND psf.fields CONTAINS 'license_date'
  RETURN p, n, ps, psf ORDER BY n.meters LIMIT 1
"""

_PLACE_FIELDS = """p.name AS restaurant, p.nameKo AS restaurantKo, duration.between(p.licensedSince, day).years AS years,
       toString(p.licensedSince) AS licensedSince, ps.url AS placeSource, toString(psf.retrievedOn) AS placeRetrievedOn"""

# (a) anchors: the area's restaurants (Area node) or venues named after the place (no Area node).
_ANCHOR_AREA = "MATCH (anchor:Restaurant)-[:IN_AREA]->(:Area {id: $area}) WHERE anchor.location IS NOT NULL\n"
_ANCHOR_VENUE = "MATCH (anchor:Venue) WHERE anchor.id IN $venues\n"

_NEAREST_EVENT = """WITH day, e, lastTime, min(point.distance(e.location, anchor.location)) AS m
ORDER BY m, e.id LIMIT 1
MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(dist:District)
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
OPTIONAL CALL (e, day) {""" + _STRICT_PLACE + """}
RETURN """ + _EVENT_FIELDS + """, toInteger(round(m)) AS metersFromArea,
       """ + _PLACE_FIELDS + """, n.meters AS meters, n.walkMin AS walkMin
"""

# (b) nearest restaurant licensed 30+ years over the stored NEAR edges (up to NEAR_MAX_METERS), any walk time.
NEAREST_OLD_PLACE = """WITH date($d) AS day
MATCH (e:Event {id: $id})-[n:NEAR]->(p:Restaurant)-[psf:SOURCED_FROM]->(ps:Source)
WHERE psf.fields CONTAINS 'license_date' AND duration.between(p.licensedSince, day).years >= $years
RETURN """ + _PLACE_FIELDS + """, n.meters AS meters, n.walkMin AS walkMin
ORDER BY meters, restaurant LIMIT 1
"""

# (c) first later date with a strict pair whose event is within the walk limit of a restaurant in the area.
NEXT_DATE = "UNWIND $days AS ds\nWITH date(ds) AS day\nWITH day, " + EXCLUDED_EVENTS + """ AS excluded
MATCH (e:Event)
WHERE e.startDate <= day AND e.endDate >= day AND NOT e.id IN excluded %s
WITH day, e, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime
WHERE lastTime <> '-' AND (lastTime = '?' OR lastTime > $after) %s
CALL (e, day) {""" + _STRICT_PLACE + """}
MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(dist:District)
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
RETURN toString(day) AS date, """ + _EVENT_FIELDS + """,
       """ + _PLACE_FIELDS + """, n.meters AS meters, n.walkMin AS walkMin
ORDER BY date, meters, eventId LIMIT 1
"""

_IN_AREA = "AND EXISTS { MATCH (e)-[n2:NEAR]->(:Restaurant)-[:IN_AREA]->(:Area {id: $area}) WHERE n2.walkMin <= $walk }"

VENUES_CYPHER = ("MATCH (v:Venue) WHERE v.location IS NOT NULL "
                 "RETURN v.id AS id, v.name AS name, v.nameKo AS nameKo, v.nameEn AS nameEn ORDER BY v.id")


def needed(res: dict) -> bool:
    """No strict answer for the request: none at all, or none in/near the named area."""
    return not res["answers"] or ("area_requested" in res and not res["area_matched"])


def _km(m: int) -> str:
    return f"{m} m" if m < 1000 else f"{m / 1000:.1f} km"


def closest_options(question: str, res: dict, db=None, limit: int = 2) -> list[dict]:
    """At most two labelled options for a result with no strict answer for the request; [] otherwise."""
    limit = max(0, min(limit, 2))
    if not needed(res):
        return []
    from .ask import AREAS_CYPHER, OTHER_AREAS, _alias_hit, find_area
    r = res["rules"]
    date = res["date"]
    params = {"d": date, "after": r["eveningAfter"], "walk": r["walkMin"], "years": r["licensedYears"]}
    free = "AND e.free = true" if r["free"] else ""
    kw = {"path": db} if db else {}
    out: list[dict] = []
    with open_read_only(**kw) as conn:
        area = find_area(question, rows(conn, AREAS_CYPHER))
        event = None
        if area is not None:
            if area["inGraph"]:
                anchor, where = _ANCHOR_AREA, {"area": area["id"]}
                anchor_note = f"nearest {area['name']} restaurant in the store"
            else:
                names = [area["name"]] + OTHER_AREAS.get(area["name"], [])
                venues = [v for v in rows(conn, VENUES_CYPHER)
                          if any(_alias_hit(x, f"{v['name']} | {v['nameKo']} | {v['nameEn']}") >= 0 for x in names)]
                anchor, where = (_ANCHOR_VENUE, {"venues": [v["id"] for v in venues]}) if venues else (None, None)
                anchor_note = "venue " + ", ".join(v["nameKo"] for v in venues) if venues else ""
            if anchor:
                found = rows(conn, (_EVENING % free) + anchor + _NEAREST_EVENT, {**params, **where})
                event = found[0] if found else None
        if event:
            near_area = event["metersFromArea"] <= r["walkMin"] * WALK_METERS_PER_MIN
            broken = []
            if not near_area:
                broken.append(f"{_km(event['metersFromArea'])} from {area['name']}, beyond a {r['walkMin']}-minute "
                              f"walk ({anchor_note})")
            if not event["restaurant"]:
                broken.append(f"no restaurant licensed {r['licensedYears']}+ years within a {r['walkMin']}-minute walk")
            if broken:
                out.append({"option": "nearest_evening_event", "rule_broken": "; ".join(broken),
                            "area": area["name"], "anchor": anchor_note, "date": date, **event})
            if not event["restaurant"]:
                place = rows(conn, NEAREST_OLD_PLACE, {"d": date, "id": event["eventId"], "years": r["licensedYears"]})
                if place:
                    p = place[0]
                    out.append({"option": "nearest_old_restaurant",
                                "rule_broken": f"{p['walkMin']} min walk; Tonight's limit is {r['walkMin']}",
                                "eventId": event["eventId"], "eventNameKo": event["nameKo"], **p})
        if len(out) < limit and (area is None or area["inGraph"]):
            pair_query = NEXT_DATE % (free, _IN_AREA if area else "")
            pair_params = {**params, "area": area["id"] if area else None}
            # The nearest event alone cannot prove that no other event has a strict pair today.
            if rows(conn, pair_query, {**pair_params, "days": [date]}):
                return out[:limit]
            d0 = dt.date.fromisoformat(date)
            days = [str(d0 + dt.timedelta(i)) for i in range(1, LOOKAHEAD_DAYS + 1)]
            nxt = rows(conn, pair_query, {**pair_params, "days": days})
            if nxt:
                n = nxt[0]
                where_txt = f" in {area['name']}" if area else ""
                out.append({"option": "next_date", "rule_broken": f"date {n['date']}, not {date}; "
                            f"nothing{where_txt} passes tonight's rules on {date}",
                            "area": area["name"] if area else None, **n})
    return out[:limit]


def format_closest(options: list[dict], res: dict) -> list[str]:
    """The labelled section, or [] when there is nothing to add."""
    if not needed(res):
        return []
    out = ["", LABEL + ":"]
    if not options:
        place = f" for {res['area_requested']}" if "area_requested" in res else ""
        out.append(f"   no labelled option found in the graph{place}; later-date search is limited to "
                   f"covered areas and {LOOKAHEAD_DAYS} days.")
        return out
    for i, o in enumerate(options, 1):
        if o["option"] == "nearest_evening_event":
            out += [f"{i}. Evening event nearest {o['area']}: {o['nameKo']}  [{o['kind']}, "
                    f"{'free' if o['free'] else 'paid'}], {_km(o['metersFromArea'])} from {o['area']}",
                    f"   breaks: {o['rule_broken']}",
                    f"   {o['date']}, runs until {o['runsUntil']}; venue {o['venue']} ({o['district']})"]
            if o["restaurant"]:
                out.append(f"   restaurant: {o['restaurant']} {o['restaurantKo']}, licensed {o['licensedSince']}, "
                           f"{o['years']} yrs, {o['meters']} m, {o['walkMin']} min walk")
            out.append(f"   source: {o['eventSource']} (retrieved {o['eventRetrievedOn']})")
            if o["restaurant"]:
                out.append(f"   source: {o['placeSource']} (retrieved {o['placeRetrievedOn']})")
        elif o["option"] == "nearest_old_restaurant":
            out += [f"{i}. Nearest restaurant licensed {res['rules']['licensedYears']}+ years to {o['eventNameKo']}: {o['restaurant']} "
                    f"{o['restaurantKo']}, licensed {o['licensedSince']}, {o['years']} yrs",
                    f"   breaks: {o['rule_broken']} ({o['meters']} m straight line, about {o['walkMin']} min walk)",
                    f"   source: {o['placeSource']} (retrieved {o['placeRetrievedOn']})"]
        else:
            where = f" in {o['area']}" if o["area"] else ""
            out += [f"{i}. Next date with a pair that passes tonight's rules{where}: {o['date']}  {o['nameKo']}  [{o['kind']}, "
                    f"{'free' if o['free'] else 'paid'}], runs until {o['runsUntil']}",
                    f"   breaks: {o['rule_broken']}",
                    f"   restaurant: {o['restaurant']} {o['restaurantKo']}, licensed {o['licensedSince']}, "
                    f"{o['years']} yrs, {o['meters']} m, {o['walkMin']} min walk",
                    f"   source: {o['eventSource']} (retrieved {o['eventRetrievedOn']})",
                    f"   source: {o['placeSource']} (retrieved {o['placeRetrievedOn']})"]
    return out
