"""Natural-language questions: local embedding -> vector SEARCH -> graph traversal -> path + sources."""
from __future__ import annotations

import re

from .common import AS_OF
from .db import open_read_only, rows
from .eligibility import EXCLUDED_EVENTS

ASK_CYPHER = "WITH date($d) AS day\nWITH day, " + EXCLUDED_EVENTS + " AS excluded\n" + """
MATCH (e:Event)
  SEARCH e IN (VECTOR INDEX event_embedding FOR $q
               WHERE e.startDate <= date($d) AND e.endDate >= date($d) %s
               LIMIT $k) SCORE AS score
WITH e, score, excluded WHERE NOT e.id IN excluded
MATCH (e)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(dist:District)
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
OPTIONAL CALL (e) {
  MATCH (e)-[n:NEAR]->(p:Restaurant)-[psf:SOURCED_FROM]->(ps:Source)
  WHERE p.yearsInBusiness >= $years AND n.walkMin <= $walk AND psf.fields CONTAINS 'license_date'
  RETURN p, n, ps, psf ORDER BY n.meters LIMIT 1
}
RETURN e.id AS eventId, e.name AS name, e.nameKo AS nameKo, e.kind AS kind, e.free AS free,
       toString(e.startDate) AS startDate, toString(e.endDate) AS endDate, e.schedule AS schedule,
       v.nameKo AS venue, dist.name AS district, round(score, 3) AS score,
       es.url AS eventSource, toString(esf.retrievedOn) AS eventRetrievedOn,
       p.name AS restaurant, p.nameKo AS restaurantKo, p.yearsInBusiness AS years,
       toString(p.licensedSince) AS licensedSince, n.meters AS meters, n.walkMin AS walkMin,
       ps.url AS placeSource, toString(psf.retrievedOn) AS placeRetrievedOn
ORDER BY score DESC
"""

FREE_WORDS = re.compile(r"\bfree\b|무료", re.IGNORECASE)


def ask(question: str, date: str = AS_OF, k: int = 5, free: bool | None = None, years: int = 30,
        walk: int = 7) -> list[dict]:
    from .embed import embed
    if free is None:
        free = bool(FREE_WORDS.search(question))
    q = embed([question])[0]
    cypher = ASK_CYPHER % ("AND e.free = true" if free else "")
    with open_read_only() as conn:
        return rows(conn, cypher, {"q": q, "d": date, "k": k, "years": years, "walk": walk})


def format_answers(question: str, date: str, answers: list[dict]) -> str:
    out = [f'Q: "{question}"  (date {date})', ""]
    if not answers:
        out.append("No event open on that date matched. Try another date or fewer filters.")
    for i, a in enumerate(answers, 1):
        out.append(f"{i}. {a['nameKo']}  [{a['kind']}, {'free' if a['free'] else 'paid'}, score {a['score']}]")
        out.append(f"   {a['startDate']} .. {a['endDate']}  {a['schedule'] or ''}".rstrip())
        path = f"   path: (Event)-[:HELD_AT]->(Venue {a['venue']})-[:IN_DISTRICT]->({a['district']})"
        out.append(path)
        if a["restaurant"]:
            out.append(f"         (Event)-[:NEAR {a['meters']} m, {a['walkMin']} min]->(Restaurant {a['restaurant']} "
                       f"{a['restaurantKo']}, licensed {a['licensedSince']}, {a['years']} yrs)")
        else:
            out.append("         no restaurant licensed 30+ years within a 7-minute walk")
        out.append(f"   source: {a['eventSource']} (retrieved {a['eventRetrievedOn']})")
        if a["restaurant"]:
            out.append(f"   source: {a['placeSource']} (retrieved {a['placeRetrievedOn']})")
        out.append("")
    return "\n".join(out)
