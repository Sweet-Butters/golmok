"""Natural-language questions: local embedding -> vector SEARCH inside the "Tonight" rules -> path + sources.

The candidate set follows queries/01_tonight.cypher: open on $d, listed that weekday with a latest time after 18:00
(or "?"), not excluded by a re-check receipt, and with a restaurant licensed 30+ years before $d within a
10-minute walk. Vector SEARCH similarity ranks the events inside that set, in the same statement.
If nothing passes, `ask` says so and returns a separately labelled fallback (semantic matches open that day,
receipt exclusion still applied, evening and walk NOT checked); it never mixes the two.
"""
from __future__ import annotations

import re

from .common import AS_OF
from .db import open_read_only, rows
from .eligibility import EXCLUDED_EVENTS

# Same constants as queries/01_tonight.cypher.
EVENING_AFTER = "18:00"
WALK_MIN = 10
YEARS = 30
POOL = 1000  # SEARCH ranks every event open on $d; the graph rules below cut it down (209 events in total)

_HEAD = "WITH date($d) AS day\nWITH day, " + EXCLUDED_EVENTS + " AS excluded\n" + """
MATCH (e:Event)
  SEARCH e IN (VECTOR INDEX event_embedding FOR $q
               WHERE e.startDate <= date($d) AND e.endDate >= date($d) %s
               LIMIT $pool) SCORE AS score
WITH day, e, score, excluded, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime
WHERE NOT e.id IN excluded
"""

_RETURN = """
RETURN e.id AS eventId, e.name AS name, e.nameKo AS nameKo, e.kind AS kind, e.free AS free,
       toString(e.startDate) AS startDate, toString(e.endDate) AS endDate, e.schedule AS schedule,
       lastTime AS runsUntil, v.nameKo AS venue, dist.name AS district, round(score, 3) AS score,
       es.url AS eventSource, toString(esf.retrievedOn) AS eventRetrievedOn,
       p.name AS restaurant, p.nameKo AS restaurantKo, duration.between(p.licensedSince, day).years AS years,
       toString(p.licensedSince) AS licensedSince, n.meters AS meters, n.walkMin AS walkMin,
       ps.url AS placeSource, toString(psf.retrievedOn) AS placeRetrievedOn
ORDER BY score DESC, eventId
LIMIT $k
"""

_PLACE = """
  MATCH (e)-[n:NEAR]->(p:Restaurant)-[psf:SOURCED_FROM]->(ps:Source)
  WHERE n.walkMin <= $walk AND duration.between(p.licensedSince, day).years >= $years
    AND psf.fields CONTAINS 'license_date'
  RETURN p, n, ps, psf ORDER BY n.meters LIMIT 1
"""

# Tonight rules (01) as filters, vector score as the ranking: one statement.
ASK_CYPHER = _HEAD + """  AND lastTime <> '-' AND (lastTime = '?' OR lastTime > $after)
MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(dist:District)
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
CALL (e, day) {""" + _PLACE + "}" + _RETURN

# Fallback: open on $d and not receipt-excluded; evening and walk are NOT required (restaurant shown if one exists).
FALLBACK_CYPHER = _HEAD + """MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(dist:District)
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
OPTIONAL CALL (e, day) {""" + _PLACE + "}" + _RETURN

FREE_WORDS = re.compile(r"\bfree\b|무료", re.IGNORECASE)

# Area names in a question. Area nodes are the source of truth; these add Korean names and common aliases.
AREA_ALIASES = {"hongdae": ["홍대", "Hongik", "홍익"], "myeongdong": ["명동"], "euljiro": ["을지로"],
                "namdaemun": ["남대문"], "sinchon": ["신촌"]}
# Places visitors ask about that have no Area node in this store (no restaurants collected there).
OTHER_AREAS = {"Itaewon": ["이태원"], "Gangnam": ["강남"], "Seongsu": ["성수"], "Jamsil": ["잠실"],
               "Insadong": ["인사동"], "DDP": ["Dongdaemun", "동대문"]}

AREAS_CYPHER = "MATCH (a:Area) RETURN a.id AS id, a.name AS name ORDER BY a.name"
# An answer is in or near an area when a restaurant IN_AREA of it is within the walk limit of the event.
EVENT_AREAS_CYPHER = """
MATCH (e:Event)-[n:NEAR]->(:Restaurant)-[:IN_AREA]->(a:Area)
WHERE e.id IN $ids AND n.walkMin <= $walk
RETURN e.id AS eventId, collect(DISTINCT a.id) AS areaIds
"""


def _alias_hit(alias: str, question: str) -> int:
    """Position of alias in question, or -1. Latin aliases need word starts/ends; Korean ones match as substrings."""
    if alias.isascii():
        m = re.search(r"(?<![A-Za-z])" + re.escape(alias) + r"(?![a-z])", question, re.IGNORECASE)
        return m.start() if m else -1
    return question.find(alias)


def find_area(question: str, areas: list[dict]) -> dict | None:
    """First area named in the question: {"id", "name", "inGraph"}; None when no area is named."""
    names = [({"id": a["id"], "name": a["name"], "inGraph": True},
              [a["id"], a["name"]] + AREA_ALIASES.get(a["id"], [])) for a in areas]
    graph_names = {a["name"].lower() for a in areas} | {a["id"].lower() for a in areas}
    names += [({"id": None, "name": n, "inGraph": False}, [n] + al)
              for n, al in OTHER_AREAS.items() if n.lower() not in graph_names]
    hits = [(pos, area) for area, aliases in names for pos in [_alias_hit(x, question) for x in aliases] if pos >= 0]
    return min(hits, key=lambda h: h[0])[1] if hits else None


def check_area(question: str, res: dict, db=None) -> dict:
    """Post-check only: if the question names an area, say whether any shown answer is in or near it.

    Adds area_requested / area_matched / area_covered / areas_covered to res (unchanged when no area is named).
    """
    kw = {"path": db} if db else {}
    shown = res["answers"] or res["fallback"]
    with open_read_only(**kw) as conn:
        areas = rows(conn, AREAS_CYPHER)
        area = find_area(question, areas)
        if area is None:
            return res
        near = {r["eventId"]: r["areaIds"] for r in rows(
            conn, EVENT_AREAS_CYPHER, {"ids": [a["eventId"] for a in shown], "walk": res["rules"]["walkMin"]})}
    names = {a["id"]: a["name"] for a in areas}
    for a in shown:
        a["areas"] = [names[i] for i in near.get(a["eventId"], [])]
    res.update({"area_requested": area["name"], "area_covered": area["inGraph"],
                "area_matched": bool(area["inGraph"] and any(area["id"] in near.get(a["eventId"], []) for a in shown)),
                "areas_covered": [a["name"] for a in areas]})
    return res


def ask_vector(q: list[float], date: str = AS_OF, k: int = 5, free: bool = False, years: int = YEARS,
               walk: int = WALK_MIN, after: str = EVENING_AFTER, db=None) -> dict:
    """Run the filtered search for a query vector; fall back (labelled) only when nothing passes the rules."""
    params = {"q": q, "d": date, "k": k, "pool": POOL, "years": years, "walk": walk, "after": after}
    free_clause = "AND e.free = true" if free else ""
    kw = {"path": db} if db else {}
    with open_read_only(**kw) as conn:
        answers = rows(conn, ASK_CYPHER % free_clause, params)
        fallback = [] if answers else rows(conn, FALLBACK_CYPHER % free_clause, params)
    return {"date": date, "rules": {"free": free, "eveningAfter": after, "walkMin": walk, "licensedYears": years,
                                    "receiptExclusion": True},
            "answers": answers, "fallback": fallback}


def ask(question: str, date: str = AS_OF, k: int = 5, free: bool | None = None, years: int = YEARS,
        walk: int = WALK_MIN) -> dict:
    from .embed import embed
    if free is None:
        free = bool(FREE_WORDS.search(question))
    res = check_area(question, ask_vector(embed([question])[0], date=date, k=k, free=free, years=years, walk=walk))
    return with_closest(question, res)


def with_closest(question: str, res: dict, db=None) -> dict:
    """Expose labelled options as `fallback`; preserve the old semantic results separately."""
    from .closest import closest_options
    options = closest_options(question, res, db=db)
    res.setdefault("semantic_fallback", res["fallback"])
    res["fallback"] = options
    return res


def _lines(i: int, a: dict, walk: int, years: int, elsewhere: str | None = None) -> list[str]:
    out = [f"{i}. {a['nameKo']}  [{a['kind']}, {'free' if a['free'] else 'paid'}, score {a['score']}]"
           + (f"  (other area: near {', '.join(a['areas']) or 'none of the covered areas'}, not {elsewhere})"
              if elsewhere else ""),
           f"   {a['startDate']} .. {a['endDate']}  {a['schedule'] or ''}".rstrip(),
           f"   runs until {a['runsUntil']} that day" if a["runsUntil"] not in (None, "-")
           else "   not listed on that weekday",
           f"   path: (Event)-[:HELD_AT]->(Venue {a['venue']})-[:IN_DISTRICT]->({a['district']})"]
    if a["restaurant"]:
        out.append(f"         (Event)-[:NEAR {a['meters']} m, {a['walkMin']} min]->(Restaurant {a['restaurant']} "
                   f"{a['restaurantKo']}, licensed {a['licensedSince']}, {a['years']} yrs)")
    else:
        out.append(f"         no restaurant licensed {years}+ years within a {walk}-minute walk")
    out.append(f"   source: {a['eventSource']} (retrieved {a['eventRetrievedOn']})")
    if a["restaurant"]:
        out.append(f"   source: {a['placeSource']} (retrieved {a['placeRetrievedOn']})")
    out.append("")
    return out


def format_answers(question: str, date: str, res: dict) -> str:
    """Strict answers (and the labelled semantic fallback), then the closest options when `ask` computed them."""
    text = _format_strict(question, date, res)
    if "semantic_fallback" not in res:
        return text
    from .closest import format_closest
    return "\n".join([text.rstrip("\n")] + format_closest(res["fallback"], res))


def _format_strict(question: str, date: str, res: dict) -> str:
    fallback = res.get("semantic_fallback", res["fallback"])
    r = res["rules"]
    rules = (f"{'free, ' if r['free'] else ''}open on {date}, runs past {r['eveningAfter']} that weekday, "
             f"restaurant licensed {r['licensedYears']}+ years within {r['walkMin']} min walk, receipt exclusion")
    out, elsewhere = [], None
    if "area_requested" in res and not res["area_matched"]:
        elsewhere = res["area_requested"]
        covers = ", ".join(res["areas_covered"])
        if res["area_covered"]:
            out.append(f"No answer in {elsewhere} under tonight's rules (data covers: {covers}). "
                       "Showing the best matches from other areas:")
        else:
            out.append(f"{elsewhere} is outside this demo store's coverage (data covers: {covers}). "
                       "Showing the best matches from other areas:")
    out += [f'Q: "{question}"  (date {date})', f"Rules (same as queries/01_tonight): {rules}",
            "Ranked by vector SEARCH similarity inside those rules.", ""]
    for i, a in enumerate(res["answers"], 1):
        out += _lines(i, a, r["walkMin"], r["licensedYears"], elsewhere)
    if res["answers"]:
        return "\n".join(out)
    out.append("No event matched tonight's rules on that date.")
    if not fallback:
        out.append("No event open on that date matched the search either. Try another date or fewer filters.")
        return "\n".join(out)
    out += ["", "FALLBACK (not tonight's answer): semantic matches open on that date, receipt exclusion applied,",
            "evening and walking distance NOT checked.", ""]
    for i, a in enumerate(fallback, 1):
        out += _lines(i, a, r["walkMin"], r["licensedYears"], elsewhere)
    return "\n".join(out)
