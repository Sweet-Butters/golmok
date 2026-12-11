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
    return ask_vector(embed([question])[0], date=date, k=k, free=free, years=years, walk=walk)


def _lines(i: int, a: dict, walk: int, years: int) -> list[str]:
    out = [f"{i}. {a['nameKo']}  [{a['kind']}, {'free' if a['free'] else 'paid'}, score {a['score']}]",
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
    r = res["rules"]
    rules = (f"{'free, ' if r['free'] else ''}open on {date}, runs past {r['eveningAfter']} that weekday, "
             f"restaurant licensed {r['licensedYears']}+ years within {r['walkMin']} min walk, receipt exclusion")
    out = [f'Q: "{question}"  (date {date})', f"Rules (same as queries/01_tonight): {rules}",
           "Ranked by vector SEARCH similarity inside those rules.", ""]
    for i, a in enumerate(res["answers"], 1):
        out += _lines(i, a, r["walkMin"], r["licensedYears"])
    if res["answers"]:
        return "\n".join(out)
    out.append("No event matched tonight's rules on that date.")
    if not res["fallback"]:
        out.append("No event open on that date matched the search either. Try another date or fewer filters.")
        return "\n".join(out)
    out += ["", "FALLBACK (not tonight's answer): semantic matches open on that date, receipt exclusion applied,",
            "evening and walking distance NOT checked.", ""]
    for i, a in enumerate(res["fallback"], 1):
        out += _lines(i, a, r["walkMin"], r["licensedYears"])
    return "\n".join(out)
