"""Score bench/runs/*.json against the Golmok graph and write bench/results.md and web/public/data/bench.json.

    python bench/score.py

Each answer ends with a JSON block (event, restaurant, sourceUrls, unknown). Four checks, each pass/fail:

- ongoing:        the recommended event is in the graph (Seoul Open Data OA-23041 snapshot), runs on the date
                  (date range, and the weekday is listed in its own schedule), and fits the question
                  (free / kind / district / venue).
- oldRestaurant:  the recommended restaurant is in the graph's licence records and was licensed before the
                  question's cut-off.
- publicSource:   the answer cites at least one URL on a public-sector domain.
- verified:       the structured answer passes the implemented graph checks: the event-restaurant pair is linked by NEAR within
                  the walk limit, a stated licence date matches the record, every cited URL is a Source or an
                  official event page in the graph, and facts the graph does not hold (b10: opening hours) are
                  reported as unknown.

If the graph holds no answer that fits a question, declining to recommend (event and restaurant null) passes
ongoing, oldRestaurant and verified. Limits: an event or restaurant that is real but not in this subset counts
as unverified. That is the point being measured (can the claim be checked against a public record?), but it
favours the Golmok arm by construction. results.md says so next to the numbers.

Arms: "without" and "with" are required; "flat" (same records as plain files, Read/Grep/Glob, no graph) is
scored when bench/runs/<id>_flat.json exists.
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
ARMS = ["without", "with", "flat"]
# Which agent notes each arm of the 10-question bench ran under (git commit of the notes file at run time).
NOTES_VERSIONS = {"without": "none (no tools, empty folder)",
                  "with": "AGENT_NOTES.md at f673314 (round 3: weekday and evening rules, coverage, stop when nothing "
                          "fits, get_schema on line 1)",
                  "flat": "bench/flat_notes.md at 470d3c5 (round 3: the same coverage, date, evening and answer rules as AGENT_NOTES.md, "
                          "worded for files)"}
ARM_NAMES = {"without": "Without Golmok (no tools)", "with": "With Golmok (graph over MCP)",
             "flat": "Flat files (same data, Read/Grep)"}


def norm(s: str | None) -> str:
    return re.sub(r"[\s\W_]+", "", (s or "").lower())


def load_graph() -> dict:
    with open_read_only() as conn:
        events = rows(conn, """MATCH (e:Event)-[:HELD_AT]->(v:Venue)-[:IN_DISTRICT]->(d:District)
            RETURN e.id AS id, e.nameKo AS nameKo, e.name AS name, e.kind AS kind, e.free AS free,
                   toString(e.startDate) AS start, toString(e.endDate) AS end, e.officialUrl AS url,
                   e.latestTimeByDay AS byDay,
                   v.nameKo AS venue, d.name AS district LIMIT 1000""")
        places = rows(conn, """MATCH (p:Restaurant)-[:IN_AREA]->(a:Area)
            RETURN p.id AS id, p.name AS name, p.nameKo AS nameKo, p.nameEn AS nameEn,
                   toString(p.licensedSince) AS licensed, a.id AS area LIMIT 1000""")
        near = rows(conn, """MATCH (e:Event)-[n:NEAR]->(p:Restaurant)
            RETURN e.id AS e, p.id AS p, n.walkMin AS walk LIMIT 5000""")
        urls = {r["u"] for r in rows(conn, "MATCH (s:Source) RETURN s.url AS u LIMIT 1000")}
        node_src = rows(conn, """MATCH (n)-[:SOURCED_FROM]->(s:Source) WHERE n:Event OR n:Restaurant
            RETURN n.id AS id, collect(s.url) AS urls LIMIT 1000""")
    urls |= {e["url"] for e in events if e["url"]}
    sources = {r["id"]: set(r["urls"]) for r in node_src}
    for e in events:  # an event's own official page also counts as its source
        if e["url"]:
            sources.setdefault(e["id"], set()).add(e["url"])
    return {"events": events, "places": places, "near": {(r["e"], r["p"]): r["walk"] for r in near}, "urls": urls,
            "sources": sources}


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


def listed_on(e: dict, day: str) -> bool:
    """The weekday of `day` is listed in the event's own schedule (or the schedule names no days)."""
    dow = dt.date.fromisoformat(day).weekday()
    return (e.get("byDay") or "?,?,?,?,?,?,?").split(",")[dow] != "-"


def fits_event(e: dict, c: dict, day: str) -> bool:
    return (e["start"] <= day <= e["end"] and listed_on(e, day)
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
            "costUsd": run.get("costUsd"), "seconds": run.get("seconds"), "turns": run.get("numTurns"),
            "ranAt": run.get("ranAt")}


# ---------------------------------------------------------------- multi-hop mini-bench (round 3)
MH_CHECKS = ["hopsReal", "legsOk", "everyHopSourced", "answerCorrect"]
MH_ARMS = {"with": "graph", "flat": "flat"}  # run-file arm -> bench.json key


def on_evening(e: dict, day: str) -> bool:
    """Same rule as 01_tonight / 05_walk_chain: weekday listed, latest time after 18:00 or "?"."""
    t = (e.get("byDay") or "?,?,?,?,?,?,?").split(",")[dt.date.fromisoformat(day).weekday()]
    return t != "-" and (t == "?" or t > "18:00")


def on_day(e: dict, day: str) -> bool:
    return e["start"] <= day <= e["end"] and listed_on(e, day)


def mh_leg_ok(a: str, r: str, b: str, mh: dict, g: dict, day: str) -> list[str]:
    """Problems with one leg event a -> restaurant r -> event b ([] = fine)."""
    ev, pl, near = {e["id"]: e for e in g["events"]}, {p["id"]: p for p in g["places"]}, g["near"]
    out = []
    for e in (a, b):
        w = near.get((e, r))
        if w is None or w > mh["maxWalkMin"]:
            out.append(f"{e} -> {r}: {'no NEAR edge' if w is None else f'{w} min'} (limit {mh['maxWalkMin']})")
    if not (pl[r]["licensed"] and pl[r]["licensed"] <= mh["licensedBefore"]):
        out.append(f"{r} licensed {pl[r]['licensed']} (needs <= {mh['licensedBefore']})")
    if a == b:
        out.append(f"leg returns to the same event {a}")
    stops = [a, b] if mh["kind"] == "shared" else [b]
    for e in stops:
        if not (on_day(ev[e], day) and (not mh.get("evening") or on_evening(ev[e], day))):
            out.append(f"{e} is not on {'that evening' if mh.get('evening') else 'that day'}")
    if mh.get("sameDistrict") and ev[a]["district"] != ev[b]["district"]:
        out.append(f"{a} and {b} are in different districts")
    return out


def mh_truth(mh: dict, g: dict, day: str):
    """What the graph holds: route -> fewest legs (None if unreachable); reach -> set of destination ids;
    shared -> set of frozenset event pairs. Brute force over NEAR, independent of the Cypher queries."""
    by_r: dict[str, list[str]] = {}
    for (e, r) in g["near"]:
        by_r.setdefault(r, []).append(e)

    def step(a: str) -> set[str]:
        out = set()
        for (e, r) in g["near"]:
            if e == a:
                out |= {b for b in by_r[r] if not mh_leg_ok(a, r, b, mh, g, day)}
        return out
    if mh["kind"] == "route":
        frontier, seen = {mh["start"]}, {mh["start"]}
        for legs in range(1, 4):
            frontier = {b for a in frontier for b in step(a)} - seen
            if mh["end"] in frontier:
                return legs
            seen |= frontier
        return None
    if mh["kind"] == "reach":
        return step(mh["start"]) - {mh["start"]}
    return {frozenset((a, b)) for a in {e["id"] for e in g["events"]} for b in step(a) if a != b}


def mh_match(h: dict, g: dict) -> tuple[str | None, str]:
    """Graph id of a hop (by id, else by Korean/English name) and its kind ('event' or 'restaurant')."""
    kind = "restaurant" if str(h.get("type", "")).lower().startswith("rest") else "event"
    ids = {e["id"] for e in g["events"]} if kind == "event" else {p["id"] for p in g["places"]}
    if h.get("id") in ids:
        return h["id"], kind
    if kind == "event":
        e = match_event({"titleKo": h.get("nameKo"), "titleEn": h.get("name")}, g["events"])
        return (e and e["id"]), kind
    p = match_place({"nameKo": h.get("nameKo"), "name": h.get("name")}, g["places"])
    return (p and p["id"]), kind


def score_multihop(run: dict, q: dict, g: dict, day: str) -> dict:
    mh = q["multihop"]
    block = parse_block(run["answerText"])
    chains = [c for c in ((block or {}).get("chains") or []) if isinstance(c, dict)]
    truth = mh_truth(mh, g, day)
    feasible = bool(truth)
    problems: list[str] = []
    parsed = []  # (ids, ok_structure)
    real = sourced = legs_ok = True
    for ci, c in enumerate(chains, 1):
        hops = [h for h in (c.get("hops") or []) if isinstance(h, dict)]
        m = [mh_match(h, g) for h in hops]
        kinds_ok = len(m) >= 3 and len(m) % 2 == 1 and all(k == ("event" if i % 2 == 0 else "restaurant")
                                                            for i, (_, k) in enumerate(m))
        if not kinds_ok or any(i is None for i, _ in m):
            real = False
            problems.append(f"chain {ci}: stops not all found in the data, or not event/restaurant alternating")
            parsed.append(None)
            continue
        ids = [i for i, _ in m]
        for i in range(0, len(ids) - 2, 2):
            pr = mh_leg_ok(ids[i], ids[i + 1], ids[i + 2], mh, g, day)
            if pr:
                legs_ok = False
                problems += [f"chain {ci}: {x}" for x in pr]
        events = ids[0::2]
        if len(set(events)) != len(events):
            legs_ok = False
            problems.append(f"chain {ci}: visits an event twice")
        claimed = c.get("walkMinutes") or []
        actual = []
        for i in range(0, len(ids) - 2, 2):
            actual += [g["near"].get((ids[i], ids[i + 1])), g["near"].get((ids[i + 2], ids[i + 1]))]
        if claimed and (len(claimed) != len(actual) or any(
                not isinstance(x, (int, float)) or y is None or abs(x - y) > 1 for x, y in zip(claimed, actual))):
            legs_ok = False
            problems.append(f"chain {ci}: stated walk minutes {claimed} vs graph {actual} (tolerance 1 min)")
        for h, i in zip(hops, ids):
            if str(h.get("sourceUrl") or "").rstrip(".") not in g["sources"].get(i, set()):
                sourced = False
                problems.append(f"chain {ci}: {i} cites {h.get('sourceUrl')!r}, not a source of that record")
        parsed.append(ids)
    valid = [ids for ids in parsed if ids and not any(
        mh_leg_ok(ids[i], ids[i + 1], ids[i + 2], mh, g, day) for i in range(0, len(ids) - 2, 2))
        and len(set(ids[0::2])) == len(ids[0::2])]
    if not chains:
        correct = not feasible
        real = sourced = legs_ok = not feasible  # declining: credit only when the graph holds nothing
        if feasible:
            problems.append("declined, but the graph holds an answer")
    elif mh["kind"] == "route":
        good = [v for v in valid if v[0] == mh["start"] and v[-1] == mh["end"] and len(v) // 2 == truth]
        correct = feasible and bool(good) and len(valid) == len(chains)
        if not good:
            problems.append(f"no valid {truth}-leg route from {mh['start']} to {mh['end']}")
    elif mh["kind"] == "reach":
        got = {v[-1] for v in valid if v[0] == mh["start"] and len(v) // 2 == mh["legs"]}
        correct = feasible and got == truth and len(valid) == len(chains)
        if got != truth:
            problems.append(f"destinations {sorted(got)} vs graph {sorted(truth or [])}")
    else:
        good = [v for v in valid if len(v) == 3 and frozenset((v[0], v[2])) in truth]
        correct = feasible and bool(good) and len(valid) == len(chains)
        if not good:
            problems.append("no valid shared-restaurant pair")
    checks = {"hopsReal": bool(real), "legsOk": bool(legs_ok), "everyHopSourced": bool(sourced),
              "answerCorrect": bool(correct)}
    truth_out = sorted(truth) if isinstance(truth, set) and mh["kind"] == "reach" else (
        sorted(sorted(x) for x in truth) if isinstance(truth, set) else truth)
    return {"answerText": run["answerText"], "score": round(sum(checks.values()) / len(MH_CHECKS), 2),
            "checks": checks, "chains": [v for v in parsed if v], "problems": problems, "truth": truth_out,
            "feasibleInGraph": feasible, "toolCalls": len(run.get("toolCalls") or []),
            "costUsd": run.get("costUsd"), "seconds": run.get("seconds"), "turns": run.get("numTurns"),
            "ranAt": run.get("ranAt"), "model": run.get("model")}


def multihop_section(g: dict) -> dict | None:
    f = ROOT / "bench" / "questions_multihop.json"
    d = ROOT / "bench" / "runs" / "multihop"
    if not f.exists() or not d.exists():
        return None
    spec = json.loads(f.read_text(encoding="utf-8"))
    day = spec["date"]
    out_q = []
    for q in spec["questions"]:
        item = {"id": q["id"], "questionEn": q["questionEn"], "kind": q["multihop"]["kind"]}
        for arm, key in MH_ARMS.items():
            runs = [score_multihop(json.loads(r.read_text(encoding="utf-8")), q, g, day)
                    for r in sorted(d.glob(f"{q['id']}_{arm}_r*.json"))]
            if not runs:
                continue
            item[key] = {"score": round(sum(r["score"] for r in runs) / len(runs), 3), "nRuns": len(runs),
                         "checks": {k: sum(r["checks"][k] for r in runs) for k in MH_CHECKS},
                         "answerText": runs[0]["answerText"], "runs": runs}
            item["truth"] = runs[0]["truth"]
            item["feasibleInGraph"] = runs[0]["feasibleInGraph"]
        out_q.append(item)
    keys = [k for k in MH_ARMS.values() if all(k in x for x in out_q)]
    per_arm = {}
    for k in keys:
        allruns = [r for x in out_q for r in x[k]["runs"]]
        tot = lambda f: sum(r[f] or 0 for r in allruns)  # noqa: E731
        per_arm[k] = {"avg": round(sum(r["score"] for r in allruns) / len(allruns), 3), "nRuns": len(allruns),
                      "passCounts": {c: sum(r["checks"][c] for r in allruns) for c in MH_CHECKS},
                      "costUsd": round(tot("costUsd"), 2), "seconds": round(tot("seconds"), 1), "turns": tot("turns"),
                      "costUsdPerAnswer": round(tot("costUsd") / len(allruns), 3),
                      "secondsPerAnswer": round(tot("seconds") / len(allruns), 1),
                      "turnsPerAnswer": round(tot("turns") / len(allruns), 1)}
    ran = [r["ranAt"] for x in out_q for k in keys for r in x[k]["runs"] if r["ranAt"]]
    models = sorted({r["model"] for x in out_q for k in keys for r in x[k]["runs"] if r["model"]})
    return {"date": day, "checks": MH_CHECKS, "arms": keys,
            "armNames": {"graph": "Graph (Golmok over MCP)", "flat": "Flat files (same data, Read/Grep)"},
            "ranFrom": min(ran) if ran else None, "ranAt": max(ran) if ran else None, "models": models,
            "questions": out_q,
            "summary": {"graphAvg": per_arm.get("graph", {}).get("avg"), "flatAvg": per_arm.get("flat", {}).get("avg"),
                        "n": len(out_q), "perArm": per_arm}}


def main() -> int:
    spec = json.loads((ROOT / "bench" / "questions.json").read_text(encoding="utf-8"))
    day = spec["date"]
    g = load_graph()
    out_q, model, ran = [], None, []
    arms = [a for a in ARMS if a != "flat" or all((ROOT / "bench" / "runs" / f"{q['id']}_flat.json").exists()
                                                  for q in spec["questions"])]
    for q in spec["questions"]:
        item = {"id": q["id"], "questionEn": q["questionEn"]}
        for arm in arms:
            f = ROOT / "bench" / "runs" / f"{q['id']}_{arm}.json"
            if not f.exists():
                raise SystemExit(f"missing {f}; run bench/run_bench.py first")
            run = json.loads(f.read_text(encoding="utf-8"))
            model = run.get("model") or model
            ran.append(run.get("ranAt"))
            item[arm] = score_answer(run, q, g, day)
        item["feasibleInGraph"] = item["with"]["feasibleInGraph"] > 0  # per question: does the graph hold an answer?
        out_q.append(item)
    avg = lambda arm: round(sum(x[arm]["score"] for x in out_q) / len(out_q), 3)  # noqa: E731
    count = lambda arm, k: sum(1 for x in out_q if x[arm]["checks"][k])  # noqa: E731
    summary = {"withoutAvg": avg("without"), "withAvg": avg("with"),
               "passCounts": {arm: {k: count(arm, k) for k in CHECKS} for arm in arms},
               "n": len(out_q)}
    if "flat" in arms:
        summary["flatAvg"] = avg("flat")
    summary["notes"] = notes(out_q, arms)
    summary["perArm"] = {}
    for arm in arms:
        tot = lambda k: sum(x[arm][k] or 0 for x in out_q)  # noqa: E731
        summary["perArm"][arm] = {"costUsd": round(tot("costUsd"), 2), "seconds": round(tot("seconds"), 1),
                                  "turns": tot("turns"), "n": len(out_q),
                                  "costUsdPerAnswer": round(tot("costUsd") / len(out_q), 3),
                                  "secondsPerAnswer": round(tot("seconds") / len(out_q), 1),
                                  "turnsPerAnswer": round(tot("turns") / len(out_q), 1)}
        times = [x[arm]["ranAt"] for x in out_q if x[arm].get("ranAt")]
        summary["perArm"][arm].update({"ranFrom": min(times) if times else None, "ranTo": max(times) if times else None,
                                       "notesVersion": NOTES_VERSIONS.get(arm)})
    bench = {"contractVersion": 1, "ranAt": max(r for r in ran if r), "model": model, "date": day,
             "client": "Claude Code (claude -p)", "checks": CHECKS, "arms": arms, "armNames": ARM_NAMES,
             "questions": out_q, "summary": summary, "notes": summary["notes"]}
    mh = multihop_section(g)
    if mh:
        bench["multihop"] = mh
        print(json.dumps(mh["summary"], indent=1))
    (ROOT / "web" / "public" / "data" / "bench.json").write_text(
        json.dumps(bench, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    write_md(bench)
    print(json.dumps(summary, indent=1))
    return 0


def notes(out_q: list[dict], arms: list[str]) -> dict:
    """Plain statements a skeptical reader needs next to the averages."""
    unanswerable = [q["id"] for q in out_q if not q["feasibleInGraph"]]
    out = {"unanswerableInGraph": unanswerable}
    for arm in arms:
        credit = [q["id"] for q in out_q if q[arm]["feasibleInGraph"] == 0
                  and q[arm]["checks"]["ongoing"] and q[arm]["checks"]["oldRestaurant"]
                  and q[arm]["matched"] == {"event": None, "restaurant": None}]
        over = [q["id"] for q in out_q if q[arm]["feasibleInGraph"] == 0
                and q[arm]["matched"] != {"event": None, "restaurant": None}]
        declined = [q["id"] for q in out_q if not parse_block(q[arm]["answerText"] or "") or
                    (not (parse_block(q[arm]["answerText"]) or {}).get("event")
                     and not (parse_block(q[arm]["answerText"]) or {}).get("restaurant"))]
        out[arm] = {"declined": declined, "abstentionCredit": credit, "overAnswered": over,
                    "abstentionShareOfScore": round(sum(q[arm]["score"] for q in out_q if q["id"] in credit) /
                                                    max(sum(q[arm]["score"] for q in out_q), 1e-9), 3)}
    return out


def write_md(b: dict) -> None:
    s, arms = b["summary"], b["arms"]
    yn = lambda v: "yes" if v else "no"  # noqa: E731
    avg = {"without": s["withoutAvg"], "with": s["withAvg"], "flat": s.get("flatAvg")}
    lines = [
        "# Bench: Claude Code without Golmok, with Golmok, and with the same data as flat files",
        "",
        f"- Ran: up to {b['ranAt']} · model `{b['model']}` via `claude -p` · question date {b['date']} · {s['n']} "
        "questions (`bench/questions.json`) · one run per question per arm.",
        "- **Without:** no MCP servers, web search and fetch disabled, no file or shell tools, empty working folder.",
        "- **With:** the same, plus the `golmok` MCP server from `.mcp.json` (read-only, `--safe`) and `AGENT_NOTES.md`.",
        "- **Flat:** the same records the graph is built from (`data/source` JSON, plus one-line-per-record CSV), "
        "Read/Grep/Glob allowed, no shell, no graph, no precomputed distances; `bench/flat_notes.md` as `CLAUDE.md` "
        "(the same citation and \"say unknown\" rules as `AGENT_NOTES.md`)." if "flat" in arms else "",
        "- Scored by `bench/score.py` against the immutable snapshot in `data/golmok.rl`, without receipt eligibility. Raw answers: `bench/runs/`. All four b11 prose answers call a two-leg chain “4 legs”; their JSON routes still pass. See the separate [46-answer semantic review](semantic_review.md). This score is not current-world availability or full prose accuracy.",
        "",
        "| Check | " + " | ".join(ARM_NAMES[a] for a in arms) + " |",
        "|---|" + "---:|" * len(arms),
    ]
    names = {"ongoing": "Event is on that day (in the Seoul Open Data listing, weekday listed in its schedule)",
             "oldRestaurant": "Restaurant licence date meets the cut-off (in the licence records)",
             "publicSource": "Cites a public-sector URL",
             "verified": "Structured answer passes graph checks"}
    for k in CHECKS:
        lines.append(f"| {names[k]} | " + " | ".join(f"{s['passCounts'][a][k]}/{s['n']}" for a in arms) + " |")
    lines += ["| **Average score (0–1)** | " + " | ".join(f"**{avg[a]}**" for a in arms) + " |", "",
              "## Per question", "",
              "| # | Fits in graph | " + " | ".join(f"{a.capitalize()}: on / old / public / verified" for a in arms) + " |",
              "|---|---:|" + "---|" * len(arms)]
    for q in b["questions"]:
        fmt = lambda x: " / ".join(yn(x["checks"][k]) for k in CHECKS)  # noqa: E731
        lines.append(f"| {q['id']} | {q['with']['feasibleInGraph']} | " + " | ".join(fmt(q[a]) for a in arms) + " |")
    n = s["notes"]
    lines += ["", "## How to read this", "",
              "- The checks ask whether a claim can be traced to a public record held in Golmok. A real event or a "
              "genuinely old restaurant that is not in this subset counts as unverified, so the measure favours the "
              "Golmok arm by design. It measures checkability, not general knowledge.",
              f"- {len(n['unanswerableInGraph'])} questions ({', '.join(n['unanswerableInGraph'])}) have no fitting "
              "event-restaurant pair in the graph. On those, declining to recommend is scored as correct "
              "(\"abstention credit\").",
              f"- **Without Golmok, the whole score is abstention credit.** Claude declined to recommend in "
              f"{len(n['without']['declined'])}/{s['n']} questions (no web access). Its passes are "
              f"{', '.join(n['without']['abstentionCredit']) or 'none'}: "
              f"{round(100 * n['without']['abstentionShareOfScore'])}% of its score.",
              f"- **With Golmok, Claude over-answered {len(n['with']['overAnswered'])} of the "
              f"{len(n['unanswerableInGraph'])} unanswerable questions** "
              f"({', '.join(n['with']['overAnswered']) or 'none'}): it recommended something the graph cannot back "
              "within the question's limits instead of declining.",
              ]
    if "flat" in arms:
        lines.append(f"- **Flat files:** declined {len(n['flat']['declined'])}/{s['n']}, over-answered "
                     f"{len(n['flat']['overAnswered'])} unanswerable question(s) "
                     f"({', '.join(n['flat']['overAnswered']) or 'none'}); abstention credit is "
                     f"{round(100 * n['flat']['abstentionShareOfScore'])}% of its score. The flat arm has the same "
                     "records but no `NEAR` edges, so it must work out walking distance from coordinates by itself, "
                     "with no shell to compute.")
    pa = s["perArm"]
    lines += ["", "## Cost and time (totals over the 10 questions, from `bench/runs/*.json`)", "",
              "| Arm | Score | Cost (USD) | Seconds | Turns |", "|---|---:|---:|---:|---:|"]
    for a in arms:
        lines.append(f"| {ARM_NAMES[a]} | {avg[a]} | ${pa[a]['costUsd']:.2f} | {pa[a]['seconds']} | {pa[a]['turns']} |")
    lines += ["", "When each arm ran, and under which notes:", "", "| Arm | Ran (KST) | Agent notes |", "|---|---|---|"]
    for a in arms:
        lines.append(f"| {ARM_NAMES[a]} | {(pa[a].get('ranFrom') or '')[:16]} – {(pa[a].get('ranTo') or '')[11:16]} "
                     f"| {pa[a].get('notesVersion')} |")
    lines += ["", "Caveats: one run per question per arm; the arms ran at different times, so latency and cost include "
              "load differences; we did not measure tokens. Treat cost and time as indicative, not a benchmark result.",
              ""]
    lines += ["- \"Fits in graph\" is how many event–restaurant pairs in the graph satisfy the question.",
              "- One run per question per arm; answers vary between runs. n = 10 is small.",
              "- The with and flat arms both ran in round 3 (2026-12-11 afternoon) against the current graph, under "
              "notes with the same rules (`AGENT_NOTES.md` and `bench/flat_notes.md`, which differ only in tools and "
              "wording). The with arm ran alongside the multi-hop runs, so its time includes that load. The without "
              "arm has no notes; it was recorded in the morning against the first build (same records) and is "
              "re-scored with the weekday-aware check. Earlier runs of both data arms are in git history.",
              "- \"Event is on that day\": flat 10/10 vs graph 9/10 is one question, b07, which the graph cannot "
              "answer (no event near a Sinchon restaurant within 10 minutes). The graph arm said no Sinchon event fits "
              "but still named a restaurant; a half-answer fails the event check. The flat arm named an event that is "
              "on that day but more than 10 minutes from its restaurant, so it passes the event check and fails "
              "\"structured answer passes graph checks\". Neither arm is better at dates; on an unanswerable question this check "
              "rewards naming any event that is on.",
              "- All arms ran under the author's normal Claude Code user settings (`claude -p` loads user-level "
              "skills and instructions). Some without-arm answers mention a browser skill they could not start; "
              "with no shell or web tools allowed, it could not run in any arm.", ""]
    lines += multihop_md(b.get("multihop"))
    (ROOT / "bench" / "results.md").write_text("\n".join(x for x in lines if x is not None), encoding="utf-8",
                                               newline="\n")


def multihop_md(m: dict | None) -> list[str]:
    if not m:
        return []
    s, keys = m["summary"], m["arms"]
    pa = s["perArm"]
    names = {"hopsReal": "Every stop is a real record (event or restaurant in the data)",
             "legsOk": "Every walk is within the limit, every restaurant old enough, every event on (graph's own "
                       "walkMin; stated minutes within 1 of it)",
             "everyHopSourced": "Every stop cites a source of that record",
             "answerCorrect": "JSON answer passes (fewest legs / destinations / pair / declines)"}
    out = ["## Multi-hop mini-bench (round 3)", "",
           f"Four questions (`bench/questions_multihop.json`) that need chains of event → restaurant → event. "
           f"Graph arm: Golmok over MCP with `AGENT_NOTES.md`; flat arm: the same records as files with "
           f"`bench/flat_notes.md`, which carries the same coverage, date, evening and answer rules. Both arms ran at the "
           f"same time ({(m.get('ranFrom') or '')[:16]} – {(m.get('ranAt') or '')[11:16]} KST), same model "
           f"({', '.join('`' + x + '`' for x in m['models'])}), {pa[keys[0]]['nRuns'] // s['n']} run(s) per question "
           "per arm. Scored by `score_multihop` in `bench/score.py`: the scorer finds the true answer by brute force "
           "over the graph's `NEAR` edges (not with the Cypher queries), then checks every stop and every walk.", "",
           "| Check | " + " | ".join(m["armNames"][k] for k in keys) + " |", "|---|" + "---:|" * len(keys)]
    for c in m["checks"]:
        out.append(f"| {names[c]} | " + " | ".join(f"{pa[k]['passCounts'][c]}/{pa[k]['nRuns']}" for k in keys) + " |")
    out.append("| **Average score (0–1)** | " + " | ".join(f"**{pa[k]['avg']}**" for k in keys) + " |")
    out.append("| Total cost / time / turns | " + " | ".join(
        f"${pa[k]['costUsd']:.2f} / {pa[k]['seconds']:.0f} s / {pa[k]['turns']}" for k in keys) + " |")
    out.append("| Per answer: cost / time / turns | " + " | ".join(
        f"${pa[k]['costUsdPerAnswer']:.2f} / {pa[k]['secondsPerAnswer']} s / {pa[k]['turnsPerAnswer']}"
        for k in keys) + " |")
    out += ["", "| # | Kind | What the graph holds | " + " | ".join(f"{k.capitalize()} (per run)" for k in keys) + " |",
            "|---|---|---|" + "---|" * len(keys)]
    for q in m["questions"]:
        cells = []
        for k in keys:
            cells.append(", ".join(f"{r['score']}" + (f" ({'; '.join(r['problems'][:2])})" if r["problems"] else "")
                                   for r in q[k]["runs"]))
        t = q.get("truth")
        truth = (f"{t} legs" if isinstance(t, int) else "nothing" if not t else
                 ", ".join(t) if isinstance(t[0], str) else "; ".join(" + ".join(x) for x in t))
        out.append(f"| {q['id']} | {q['kind']} | {truth} | " + " | ".join(cells) + " |")
    out += ["", "### Recorded cost per question (USD, each run)", "",
            "| Question | Graph | Flat |", "|---|---:|---:|"]
    for q in m["questions"]:
        out.append(f"| {q['id']} | " + " | ".join(
            ", ".join(f"${r['costUsd']:.3f}" for r in q[k]["runs"]) for k in keys) + " |")
    out += ["", "The graph saved about 39% query-time cost and 33% time in this recorded aggregate only. "
            "b14 is cheaper with flat files in both runs. Graph receives derived weekday fields, NEAR distance tables and indexes; "
            "flat uses raw records with Read/Grep/Glob and no calculation tools. Preprocessing cost is excluded. "
            "n=4 questions × 2 repeats is not 8 independent scenarios. Tokens, cache use and tool payload sizes were not recorded. "
            "A baseline with the same derived tables and a calculation tool remains unmeasured. No general graph-versus-SQL claim follows.", ""]
    out += ["", "- n = 4 questions is tiny. The data is small too: on 2026-12-11 only 5 of the 39 events listed for "
            "that Friday have any chain at all, so these questions are close to the whole multi-hop space of this "
            "snapshot, and both arms can read all of it.", ""]
    return out


if __name__ == "__main__":
    raise SystemExit(main())
