"""Export graph.json, questions.json and meta.json for the web UI (see docs/CONTRACT.md).

Everything here is read from the committed data/golmok.rl, opened read-only.
"""
from __future__ import annotations

import datetime as dt
import json
from importlib.metadata import version
from pathlib import Path

from .common import (AS_OF, DB_PATH, EMBED_DIMS, EMBED_MODEL, EXTEND_MAX_METERS, NEAR_MAX_METERS, SNAPSHOT_DATE,
                     WEB_DATA_DIR)
from .db import default_params, open_read_only, read_query, resolve, rows, statement, timed

CONTRACT_VERSION = 1
DATA_NOTE = (f"Event listings are a snapshot of Seoul Open Data (OA-23041) retrieved {SNAPSHOT_DATE}; the demo date is "
             f"{AS_OF}. Every query takes the date as the $date parameter.")
KST = dt.timezone(dt.timedelta(hours=9))
LABELS = ["Event", "Venue", "District", "Kind", "Place", "Area", "Heritage", "Course", "Source", "Verification"]
RECEIPT_TYPES = ["VERIFIES", "USED_SOURCE"]   # re-check receipts: exported under graph.json "verifications"


def nid(label: str, key: str) -> str:
    return f"{label}:{key}"


def eid(rtype: str, src: str, tgt: str) -> str:
    return f"{rtype}:{src}->{tgt}"


def primary_label(labels: list[str]) -> str:
    for lab in LABELS:
        if lab in labels:
            return lab
    raise ValueError(f"unexpected labels {labels}")


def scalar(v):
    if v is None or isinstance(v, (str, bool, int, float)):
        return v
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v)


def _node(r: dict) -> dict:
    label = primary_label(r["labels"])
    p = dict(r["p"])
    p.pop("embedding", None)
    loc = p.pop("location", None)
    node = {"id": nid(label, p["id"]), "label": label, "name": p.get("name") or p["id"]}
    if p.get("nameKo"):
        node["nameKo"] = p["nameKo"]
    if loc is not None:
        node["lat"], node["lon"] = round(loc.y, 6), round(loc.x, 6)
    skip = {"id", "name", "nameKo"}
    node["props"] = {k: scalar(v) for k, v in sorted(p.items()) if k not in skip}
    extra = [x for x in r["labels"] if x != label]
    if extra:
        node["props"]["extraLabels"] = ", ".join(extra)
    return node


def _edges(conn, where: str) -> list[dict]:
    out = []
    for r in rows(conn, f"""MATCH (a)-[r]->(b) WHERE {where}
        RETURN labels(a) AS la, a.id AS a, type(r) AS t, properties(r) AS p, labels(b) AS lb, b.id AS b
        ORDER BY t, a, b""", {"receiptTypes": RECEIPT_TYPES}):
        s, t = nid(primary_label(r["la"]), r["a"]), nid(primary_label(r["lb"]), r["b"])
        out.append({"id": eid(r["t"], s, t), "type": r["t"], "source": s, "target": t,
                    "props": {k: scalar(v) for k, v in sorted(r["p"].items())}})
    return out


def export_graph(conn) -> dict:
    """The fact graph, plus re-check receipts kept apart under the optional "verifications" key (same node and
    edge shapes), so a reader that knows only the fact labels sees the same graph as before."""
    nodes = [_node(r) for r in rows(conn, "MATCH (n) WHERE NOT n:Verification "
                                          "RETURN labels(n) AS labels, properties(n) AS p ORDER BY n.id")]
    edges = _edges(conn, "NOT type(r) IN $receiptTypes")
    v_nodes = [_node(r) for r in rows(conn, "MATCH (n:Verification) RETURN labels(n) AS labels, properties(n) AS p "
                                            "ORDER BY n.checkedAt, n.id")]
    v_edges = _edges(conn, "type(r) IN $receiptTypes")
    ids = [e["id"] for e in edges + v_edges]
    assert len(ids) == len(set(ids)), "duplicate edge ids"
    out = {"contractVersion": CONTRACT_VERSION, "nodes": nodes, "edges": edges}
    if v_nodes:
        out["verifications"] = {"nodes": v_nodes, "edges": v_edges}
    return out


def _src(url, publisher, retrieved, fields=None, **extra):
    out = {"url": url, "publisher": publisher, "retrievedOn": retrieved}
    if fields:
        out["fields"] = fields
    out.update({k: v for k, v in extra.items() if v is not None})
    return out


def _check(c: dict, fact_node: str) -> dict:
    """One re-check receipt (a Verification) in the shape of questions.json `verifications[]`."""
    out = {"id": c.get("id") or c.get("verificationId"), "factId": fact_node, "outcome": c["outcome"],
           "fieldsChecked": c.get("fieldsChecked"), "checkedAt": c["checkedAt"], "checker": c.get("checker"), "note": c.get("note"), "url": c.get("url")}
    if c.get("httpStatus") is not None:
        out["httpStatus"] = c["httpStatus"]
    return out


def _kind_id(kind: str) -> str:
    from .common import slug
    return slug(kind)


def q_tonight(res: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(res, 1):
        e, v, p = nid("Event", r["eventId"]), nid("Venue", r["venueId"]), nid("Place", r["placeId"])
        es, ps = nid("Source", r["eventSourceId"]), nid("Source", r["placeSourceId"])
        until = f"until {r['runsUntil']}" if r["runsUntil"] not in ("?", None) else "time not listed"
        out.append({
            "rank": i,
            "summaryEn": (f"{r['kind'].capitalize()} (free) \u201c{r['eventName']}\u201d ({r['event']}) at {r['venueName']} "
                          f"({r['venue']}), {until} that evening -> {r['walkMin']} min walk ({r['meters']} m) -> "
                          f"{r['restaurant']} ({r['restaurantKo']}), licensed in {r['licensedSince'][:4]} "
                          f"(licence record), {r['years']} years"),
            "labelsEn": {"kind": r["kind"], "event": r["eventName"], "venue": r["venueName"],
                         "place": r["restaurant"]},
            "nameEnSource": {"event": "machine-translated", "venue": "machine-translated",
                             "place": r["restaurantNameSource"]},
            "schedule": {"text": r["schedule"], "runsUntil": r["runsUntil"]},
            "score": round(1 - r["meters"] / 700, 3),
            "path": {"nodeIds": [e, v, p, es, ps],
                     "edgeIds": [eid("HELD_AT", e, v), eid("NEAR", e, p),
                                 eid("SOURCED_FROM", e, es), eid("SOURCED_FROM", p, ps)]},
            "sources": [_src(r["eventSource"], r["eventPublisher"], r["eventRetrievedOn"], r["eventFields"],
                             forNode=e),
                        _src(r["placeSource"], r["placePublisher"], r["placeRetrievedOn"], r["placeFields"],
                             forNode=p)],
        })
        if r.get("eventCheck"):
            out[-1]["verifications"] = [_check(c, e) for c in r["eventCheck"]]
    return out


def q_extend(res: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(res, 1):
        c, p = nid("Course", r["courseId"]), nid("Place", r["placeId"])
        now, v, s = nid("Event", r["eventId"]), nid("Venue", r["venueId"]), nid("Source", r["sourceId"])
        stop = f"stop {r['stopOrder']} {r['stopPlace']}" + (f" ({r['stopPlaceKo']})" if r["stopPlaceKo"] else "")
        event = (f"{r['kind']} \u201c{r['eventName']}\u201d ({r['event']}) at {r['venueName']} ({r['venue']}, "
                 f"{r['district']}), {r['startDate']} .. {r['endDate']}, {r['status']}{', free' if r['free'] else ''}")
        nodes = [c, p, v, now, s]
        edges = [eid("HAS_STOP", c, p), eid("HELD_AT", now, v), eid("SOURCED_FROM", now, s)]
        summary = f"{r['course']}: {stop} -> {r['meters']} m, about {r['walkMin']} min on foot -> {event}"
        route = "within a walk of a stop"
        out.append({"rank": i, "summaryEn": summary, "route": route, "status": r["status"],
                    "labelsEn": {"kind": r["kind"], "event": r["eventName"], "course": r["course"],
                                 "place": r["stopPlace"], "venue": r["venueName"]},
                    "walk": {"fromNodeId": p, "toNodeId": v, "meters": r["meters"], "walkMin": r["walkMin"],
                             "computed": "point.distance at query time (no stored edge)"},
                    "score": round(1 - r["meters"] / EXTEND_MAX_METERS, 3), "path": {"nodeIds": nodes, "edgeIds": edges},
                    "sources": [_src(r["source"], r["publisher"], r["retrievedOn"], r["fields"], forNode=now)]})
        if r.get("eventCheck"):
            out[-1]["verifications"] = [_check(c, now) for c in r["eventCheck"]]
    return out


def q_walk(res: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(res, 1):
        hops = r["hops"]
        ids = [nid(h["label"], h["id"]) for h in hops]
        edges = []
        for k in range(1, len(ids), 2):  # Event, Place, Event, Place, Event: each Place is reached by NEAR from both sides
            edges += [eid("NEAR", ids[k - 1], ids[k]), eid("NEAR", ids[k + 1], ids[k])]
        sources = [_src(x["url"], x["publisher"], x["retrievedOn"], x["fields"], forNode=ids[k])
                   for k, h in enumerate(hops) for x in h["receipts"]]
        names = " -> ".join(f"{h['name']}" + (f" ({h['nameKo']})" if h["nameKo"] and h["nameKo"] != h["name"] else "")
                            for h in hops)
        out.append({"rank": i, "summaryEn": f"{r['legs']} leg(s), {r['walkMin']} min on foot in all: {names}",
                    "labelsEn": {"event": r["eventName"]}, "legs": r["legs"], "legMinutes": r["legMinutes"],
                    "schedule": {"text": r["schedule"], "runsUntil": r["runsUntil"]},
                    "score": round(1 / r["legs"], 3), "path": {"nodeIds": ids, "edgeIds": edges},
                    "sources": sources})
        checks = [_check(c, ids[k]) for k, h in enumerate(hops) for c in (h.get("lastCheck") or [])]
        if checks:
            out[-1]["verifications"] = checks
    return out


def q_audit(res: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(res, 1):
        s = nid("Source", r["sourceId"])
        node_ids, edge_ids = [], []
        for ex in r["examples"]:
            o = nid(ex["label"], ex["id"])
            node_ids.append(o)
            edge_ids.append(eid("SOURCED_FROM", o, s))
        node_ids.append(s)
        verdict = (f"{r['staleFacts']} of {r['facts']} are due for a re-check" if r["needsRecheck"]
                   else "all within the re-check period")
        if r["checkedFacts"]:
            verdict += (f" ({r['checkedFacts']} re-checked: {r['confirmedFacts']} confirmed, {r['changedFacts']} "
                        f"changed, {r['unreachableFacts']} unreachable)")
        if r.get("retryDeferredFacts"):
            verdict += f"; {r['retryDeferredFacts']} still due, automatic retry tomorrow"
        if r["sourceKind"] == "event listing":
            verdict += "; confirmed refresh applies to title/dates only; schedule and other fields retain snapshot age"
        out.append({
            "rank": i,
            "summaryEn": (f"{r['publisher']} ({r['sourceKind']}, re-check every {r['recheckDays']} days): "
                          f"{r['facts']} facts on {', '.join(r['kinds'])}, {r['oldestDays']} days old; {verdict}"),
            "score": round(r["staleFacts"] / r["facts"], 3),
            "audit": {"facts": r["facts"], "staleFacts": r["staleFacts"], "oldestDays": r["oldestDays"],
                      "newestDays": r["newestDays"], "recheckDays": r["recheckDays"],
                      "sourceKind": r["sourceKind"], "needsRecheck": r["needsRecheck"],
                      "checkedFacts": r["checkedFacts"], "confirmedFacts": r["confirmedFacts"],
                      "changedFacts": r["changedFacts"], "unreachableFacts": r["unreachableFacts"],
                      "lastCheckedAt": r["lastCheckedAt"]},
            "path": {"nodeIds": node_ids, "edgeIds": edge_ids},
            "sources": [_src(r["url"], r["publisher"], r["oldestRetrieval"],
                             "; ".join(sorted({ex["fields"] for ex in r["examples"]})),
                             recheckDays=r["recheckDays"])],
        })
        if r["receipts"]:
            out[-1]["verifications"] = [_check(c, nid(c["label"], c["factId"])) for c in r["receipts"]]
    return out


QUESTIONS = [
    ("tonight", "Tonight", "01_tonight.cypher",
     "Which free events are on this evening (by their own weekly schedule), and which restaurants licensed 30+ years ago "
     "are within a 10-minute walk? At most two restaurants per event, with sources",
     "오늘 저녁(행사 자체 요일·시간 기준) 무료 행사 + 걸어서 10분 안의 30년 넘은 식당(행사당 최대 2곳), 출처 포함",
     q_tonight),
    ("extend_course", "Extend a course", "02_extend_course.cypher",
     f"What is on this week within a {EXTEND_MAX_METERS:,} m walk of a stop on one of our two walking courses?",
     f"이번 주 걷기 course의 stop에서 {EXTEND_MAX_METERS:,} m 안(걸어서)에서 열리는 행사",
     q_extend),
    ("trust_audit", "Trust audit", "03_trust_audit.cypher",
     "How old is each fact, and which ones are due for a re-check? (per-source period: events 14 days, licences 365, "
     "tourism data 180, course curation 365)",
     "사실마다 몇 일 됐고, 재확인할 때가 된 것은? (출처별 기준: 행사 14일, 인허가 365일, 관광 data 180일, course 365일)",
     q_audit),
    ("walk_chain", "Evening walk (multi-hop)", "05_walk_chain.cypher",
     "Starting from the SeMA Seosomun exhibition, which other events still on that evening (their own schedule lists "
     "that weekday until after 18:00) can I reach on foot through restaurants licensed 30+ years ago, one leg at a time "
     "(1-3 legs, each walk 10 minutes or less), with the source of every stop?",
     "서울시립미술관 서소문본관 전시에서 출발해, 30년 넘은 식당을 거쳐 걸어서(구간당 10분 이하, 1~3구간) 갈 수 있는 그날 저녁 행사"
     "(행사 자체 일정상 그 요일 18시 이후까지), 경로 전체 출처 포함",
     q_walk),
]


def export_questions(conn) -> dict:
    out = []
    ran = dt.datetime.now(KST).replace(microsecond=0).isoformat()
    for qid, title, fname, en, ko, fn in QUESTIONS:
        text = read_query(fname)
        params = default_params(fname)
        res, ms = timed(conn, text, params)
        out.append({"id": qid, "title": title, "questionEn": en, "questionKo": ko, "cypher": text,
                    "queryFile": f"queries/{fname}", "params": params, "ranAt": ran, "elapsedMs": ms,
                    "dataNote": DATA_NOTE, "answers": fn(res)})
    result = {"contractVersion": CONTRACT_VERSION, "questions": out}
    receipts = rows(conn, statement(read_query("07_receipts.cypher")), default_params("07_receipts.cypher"))
    if receipts:
        result["verifications"] = [{**_check({**c, "url": c["checkedUrl"]}, nid(c["factLabel"], c["factId"])), "method": c["method"],
                                    "factName": c["factName"], "factNameKo": c["factNameKo"],
                                    "storedDates": c["storedDates"], "sourceId": nid("Source", c["sourceId"]),
                                    "retrievedOn": c["retrievedOn"]} for c in receipts]
    return result


def export_meta(conn, graph: dict) -> dict:
    by_label = {}
    for n in graph["nodes"]:
        by_label[n["label"]] = by_label.get(n["label"], 0) + 1
    by_type = {}
    for e in graph["edges"]:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    indexes = []
    for r in rows(conn, "SHOW INDEXES"):
        if r["type"] in ("VECTOR", "FULLTEXT"):
            item = {"name": r["name"], "kind": r["type"].lower(), "label": (r["labelsOrTypes"] or [None])[0],
                    "properties": ", ".join(r["properties"] or [])}
            if r["type"] == "VECTOR":
                item["dims"] = EMBED_DIMS
            indexes.append(item)
    db = resolve(DB_PATH)
    return {
        "contractVersion": CONTRACT_VERSION,
        "relateVersion": version("relate-db"),
        "mode": "single file",
        "storePath": "data/golmok.rl",
        "storeBytes": db.stat().st_size,
        "builtAt": dt.datetime.fromtimestamp(db.stat().st_mtime, KST).replace(microsecond=0).isoformat(),
        "asOfDate": AS_OF,
        "snapshotDate": SNAPSHOT_DATE,
        "demoDate": AS_OF,
        "dataNote": DATA_NOTE,
        "coverage": {"region": "Seoul only (Chuncheon/Nami places are kept in data/source but left out of the graph)",
                     "restaurantAreas": "Euljiro, Myeongdong, Namdaemun (Jung-gu), Sinchon (Seodaemun-gu), Hongdae (Mapo-gu)",
                     "notInGraph": "opening hours of places, menus, prices, reservations",
                     "nearMaxMeters": NEAR_MAX_METERS},
        "counts": {"nodes": len(graph["nodes"]), "relationships": len(graph["edges"]),
                   "byLabel": by_label, "byType": by_type},
        "indexes": indexes,
        "embeddingModel": EMBED_MODEL,
        "embeddingDims": EMBED_DIMS,
        "mcp": "relate serve --mcp stdio --database data/golmok.rl --read-only --safe",
        "verifierMcp": "relate serve --mcp stdio --database data/golmok.rl --safe  (.mcp.verifier.json: writes, "
                       "but only CREATE of Verification receipts is allowed by its guard hook)",
        "verificationCount": len((graph.get("verifications") or {}).get("nodes", [])),
    }


def export_vectors(conn) -> dict:
    """Optional vectors.json: stored embeddings (rounded to 4 decimals) so the browser can build the vector indexes."""
    out = {"contractVersion": CONTRACT_VERSION, "model": EMBED_MODEL, "dims": EMBED_DIMS, "similarity": "cosine",
           "decimals": 4, "indexes": [
               {"name": "event_embedding", "label": "Event", "property": "embedding", "with": ["free", "startDate", "endDate"]},
               {"name": "place_embedding", "label": "Place", "property": "embedding", "with": ["type", "yearsInBusiness"]}],
           "vectors": {}}
    for label in ("Event", "Place"):
        for r in rows(conn, f"MATCH (n:{label}) WHERE n.embedding IS NOT NULL RETURN n.id AS id, n.embedding AS v "
                            "ORDER BY n.id"):
            out["vectors"][nid(label, r["id"])] = [round(float(x), 4) for x in r["v"].values]
    return out


def check(graph: dict, questions: dict) -> None:
    node_ids = {n["id"] for n in graph["nodes"]}
    edge_ids = {e["id"] for e in graph["edges"]}
    for e in graph["edges"]:
        assert e["source"] in node_ids and e["target"] in node_ids, e["id"]
    for q in questions["questions"]:
        assert q["answers"], f"question {q['id']} has no answers"
        for a in q["answers"]:
            missing = [x for x in a["path"]["nodeIds"] if x not in node_ids] + \
                      [x for x in a["path"]["edgeIds"] if x not in edge_ids]
            assert not missing, f"{q['id']} rank {a['rank']}: ids missing from graph.json: {missing}"
    v_ids = {n["id"].split(":", 1)[1] for n in (graph.get("verifications") or {}).get("nodes", [])}
    for v in questions.get("verifications", []):
        assert v["id"] in v_ids and v["factId"] in node_ids, v["id"]


def export(out_dir: Path = WEB_DATA_DIR) -> dict:
    with open_read_only() as conn:
        graph = export_graph(conn)
        questions = export_questions(conn)
        meta = export_meta(conn, graph)
        vectors = export_vectors(conn)
    check(graph, questions)
    assert all(v in {n["id"] for n in graph["nodes"]} for v in vectors["vectors"]), "vector for an unknown node"
    out = resolve(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in (("graph", graph), ("questions", questions), ("meta", meta)):
        (out / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                          newline="\n")
    (out / "vectors.json").write_text(json.dumps(vectors, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    summary = {"out": str(out_dir), "nodes": len(graph["nodes"]), "edges": len(graph["edges"]),
               "answers": {q["id"]: len(q["answers"]) for q in questions["questions"]}}
    return summary
