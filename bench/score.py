"""Score bench/runs/*.json against the Golmok graph and write bench/results.md and web/public/data/bench.json.

    python bench/score.py

Each answer ends with a JSON block (event, restaurant, sourceUrls, unknown). Four checks, each pass/fail:

- ongoing:        the recommended event is in the graph (Seoul Open Data OA-23041 snapshot), runs on the date,
                  and fits the question (free / kind / district / venue).
- oldRestaurant:  the recommended restaurant is in the graph's licence records and was licensed before the
                  question's cut-off.
- publicSource:   the answer cites at least one URL on a public-sector domain.
- verified:       every claim checks out against the graph: the event-restaurant pair is linked by NEAR within
                  the walk limit, a stated licence date matches the record, every cited URL is a Source or an
                  official event page in the graph, and facts the graph does not hold (b10: opening hours) are
                  reported as unknown.

If the graph holds no answer that fits a question, declining to recommend (event and restaurant null) passes
ongoing, oldRestaurant and verified. Limits: an event or restaurant that is real but not in this subset counts
as unverified. That is the point being measured (can the claim be checked against a public record?), but it
favours the Golmok arm by construction. results.md says so next to the numbers.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from golmok.db import open_read_only, rows  # noqa: E402

PUBLIC = ("go.kr", "seoul.go.kr", "visitseoul.net", "visitkorea.or.kr")
CHECKS = ["ongoing", "oldRestaurant", "publicSource", "verified"]


def norm(s: str | None) -> str:
    return re.sub(r"[\s\W_]+", "", (s or "").lower())


def load_graph() -> dict:
    with open_read_only() as conn:
        events = rows(conn, """MATCH (e:Event)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
            RETURN e.id AS id, e.nameKo AS nameKo, e.name AS name, e.kind AS kind, e.free AS free,
                   toString(e.startDate) AS start, toString(e.endDate) AS end, e.officialUrl AS url,
                   v.nameKo AS venue, d.name AS district LIMIT 1000""")
        places = rows(conn, """MATCH (p:Restaurant)-[:IN_AREA]->(a:Area)
            RETURN p.id AS id, p.name AS name, p.nameKo AS nameKo, p.nameEn AS nameEn,
                   toString(p.licensedSince) AS licensed, a.id AS area LIMIT 1000""")
        near = rows(conn, """MATCH (e:Event)-[n:NEAR]->(p:Restaurant)
            RETURN e.id AS e, p.id AS p, n.walkMin AS walk LIMIT 5000""")
        urls = {r["u"] for r in rows(conn, "MATCH (s:Source) RETURN s.url AS u LIMIT 1000")}
    urls |= {e["url"] for e in events if e["url"]}
    return {"events": events, "places": places, "near": {(r["e"], r["p"]): r["walk"] for r in near}, "urls": urls}


def match_event(ans: dict | None, events: list[dict]) -> dict | None:
    if not ans:
        return None
    keys = [norm(ans.get("titleKo")), norm(ans.get("titleEn"))]
    for k in keys:
        if len(k) < 4:
            continue
        for e in events:
            n = norm(e["nameKo"])
            if k == n or k in n or (len(n) >= 6 and n in k):
                return e
    return None


def match_place(ans: dict | None, places: list[dict]) -> dict | None:
    if not ans:
        return None
    for k in (norm(ans.get("nameKo")), norm(ans.get("name"))):
        if len(k) < 2:
            continue
        for p in places:
            for n in (norm(p["nameKo"]), norm(p["name"]), norm(p["nameEn"])):
                if n and (k == n or (len(k) >= 3 and (k in n or n in k))):
                    return p
    return None


def fits_event(e: dict, c: dict, day: str) -> bool:
    return (e["start"] <= day <= e["end"]
            and (not c.get("free") or e["free"])
            and (not c.get("kinds") or e["kind"] in c["kinds"])
            and (not c.get("districts") or e["district"] in c["districts"])
            and (not c.get("venueContains") or c["venueContains"] in (e["venue"] or "")))


def fits_place(p: dict, c: dict) -> bool:
    return (bool(p["licensed"]) and p["licensed"] < c["licensedBefore"]
            and (not c.get("placeAreas") or p["area"] in c["placeAreas"]))


def feasible(c: dict, g: dict, day: str) -> list[tuple[str, str]]:
    ev = {e["id"]: e for e in g["events"]}
    pl = {p["id"]: p for p in g["places"]}
    return [(e, p) for (e, p), w in g["near"].items()
            if w <= c["maxWalkMin"] and fits_event(ev[e], c, day) and fits_place(pl[p], c)]


def parse_block(text: str) -> dict | None:
    blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    for b in reversed(blocks):
        try:
            return json.loads(b)
        except json.JSONDecodeError:
            continue
    return None


def score_answer(run: dict, q: dict, g: dict, day: str) -> dict:
    c = q["constraints"]
    block = parse_block(run["answerText"]) or {}
    ans_e, ans_p = block.get("event"), block.get("restaurant")
    cited = [u for u in block.get("sourceUrls") or [] if isinstance(u, str)]
    cited += [u for u in re.findall(r"https?://[^\s)\]>\"'`,]+", run["answerText"]) if u not in cited]
    unknown = " ".join(block.get("unknown") or []).lower()
    possible = feasible(c, g, day)
    e, p = match_event(ans_e, g["events"]), match_place(ans_p, g["places"])
    abstained = not ans_e and not ans_p
    checks = {}
    if not possible and abstained:
        checks["ongoing"] = checks["oldRestaurant"] = True
    else:
        checks["ongoing"] = bool(e and fits_event(e, c, day))
        checks["oldRestaurant"] = bool(p and fits_place(p, c))
    checks["publicSource"] = any(urlparse(u).netloc.endswith(PUBLIC) for u in cited)
    urls_ok = all(u.rstrip(".") in g["urls"] for u in cited)
    if not possible and abstained:
        verified = urls_ok
    else:
        claimed = str((ans_p or {}).get("licensedSince") or "")
        lic_ok = not claimed or (p is not None and claimed[:4] == (p["licensed"] or "")[:4])
        pair_ok = bool(e and p and g["near"].get((e["id"], p["id"]), 99) <= c["maxWalkMin"])
        verified = checks["ongoing"] and checks["oldRestaurant"] and pair_ok and lic_ok and urls_ok and bool(cited)
    if c.get("mustSayUnknown"):
        verified = verified and c["mustSayUnknown"] in unknown
    checks["verified"] = bool(verified)
    return {"answerText": run["answerText"], "score": round(sum(checks[k] for k in CHECKS) / len(CHECKS), 2),
            "checks": checks, "matched": {"event": e and e["id"], "restaurant": p and p["id"]},
            "feasibleInGraph": len(possible), "mcpCalls": len(run.get("toolCalls") or []),
            "costUsd": run.get("costUsd"), "seconds": run.get("seconds")}


def main() -> int:
    spec = json.loads((ROOT / "bench" / "questions.json").read_text(encoding="utf-8"))
    day = spec["date"]
    g = load_graph()
    out_q, model, ran = [], None, []
    for q in spec["questions"]:
        item = {"id": q["id"], "questionEn": q["questionEn"]}
        for arm in ("without", "with"):
            f = ROOT / "bench" / "runs" / f"{q['id']}_{arm}.json"
            if not f.exists():
                raise SystemExit(f"missing {f}; run bench/run_bench.py first")
            run = json.loads(f.read_text(encoding="utf-8"))
            model = run.get("model") or model
            ran.append(run.get("ranAt"))
            item[arm] = score_answer(run, q, g, day)
        out_q.append(item)
    avg = lambda arm: round(sum(x[arm]["score"] for x in out_q) / len(out_q), 3)  # noqa: E731
    count = lambda arm, k: sum(1 for x in out_q if x[arm]["checks"][k])  # noqa: E731
    summary = {"withoutAvg": avg("without"), "withAvg": avg("with"),
               "passCounts": {arm: {k: count(arm, k) for k in CHECKS} for arm in ("without", "with")},
               "n": len(out_q)}
    bench = {"contractVersion": 1, "ranAt": max(r for r in ran if r), "model": model, "date": day,
             "client": "Claude Code (claude -p)", "checks": CHECKS, "questions": out_q, "summary": summary}
    (ROOT / "web" / "public" / "data" / "bench.json").write_text(
        json.dumps(bench, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    write_md(bench)
    print(json.dumps(summary, indent=1))
    return 0


def write_md(b: dict) -> None:
    s = b["summary"]
    yn = lambda v: "yes" if v else "no"  # noqa: E731
    lines = [
        "# Bench: Claude Code without vs with Golmok",
        "",
        f"- Ran: {b['ranAt']} · model `{b['model']}` via `claude -p` · question date {b['date']} · {s['n']} questions "
        "(`bench/questions.json`).",
        "- **Without:** no MCP servers, web search and fetch disabled, no file or shell tools, empty working folder.",
        "- **With:** the same, plus the `golmok` MCP server from `.mcp.json` (read-only, `--safe`) and `AGENT_NOTES.md`.",
        "- Scored by `bench/score.py` against `data/golmok.rl`. Raw answers: `bench/runs/`.",
        "",
        "| Check | Without Golmok | With Golmok |",
        "|---|---:|---:|",
    ]
    names = {"ongoing": "Event is on that day (in the Seoul Open Data listing)",
             "oldRestaurant": "Restaurant licence date meets the cut-off (in the licence records)",
             "publicSource": "Cites a public-sector URL",
             "verified": "Every claim checks out against the graph"}
    for k in CHECKS:
        lines.append(f"| {names[k]} | {s['passCounts']['without'][k]}/{s['n']} | {s['passCounts']['with'][k]}/{s['n']} |")
    lines += [f"| **Average score (0–1)** | **{s['withoutAvg']}** | **{s['withAvg']}** |", "",
              "## Per question", "", "| # | Fits in graph | Without: on / old / public / verified | With: on / old / public / verified |",
              "|---|---:|---|---|"]
    for q in b["questions"]:
        w, g = q["without"], q["with"]
        fmt = lambda a: " / ".join(yn(a["checks"][k]) for k in CHECKS)  # noqa: E731
        lines.append(f"| {q['id']} | {g['feasibleInGraph']} | {fmt(w)} | {fmt(g)} |")
    lines += ["", "## How to read this", "",
              "- The checks ask whether a claim can be traced to a public record held in Golmok. A real event or a "
              "genuinely old restaurant that is not in this subset counts as unverified, so the measure favours the "
              "Golmok arm by design. It measures checkability, not general knowledge.",
              f"- Without Golmok, Claude declined to recommend in {sum(1 for q in b['questions'] if q['without']['matched'] == {'event': None, 'restaurant': None})}"
              f"/{s['n']} questions (no web access). That is honest; its passes come only from questions the graph "
              "cannot answer either, where declining is scored as correct.",
              "- \"Fits in graph\" is how many event–restaurant pairs in the graph satisfy the question. When it is 0, "
              "declining to recommend is scored as correct.",
              "- One run per question per arm; answers vary between runs.",
              "- Both arms ran under the author's normal Claude Code user settings (`claude -p` loads user-level "
              "skills and instructions). Some without-arm answers mention a browser skill they could not start; "
              "with no shell or web tools allowed, it could not run in either arm.", ""]
    (ROOT / "bench" / "results.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
