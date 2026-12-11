"""Export graph.json, questions.json and meta.json for the web UI (see docs/CONTRACT.md).

Everything here is read from the committed data/golmok.rl, opened read-only.
"""
from __future__ import annotations

import datetime as dt
import json
from importlib.metadata import version
from pathlib import Path

from .common import AS_OF, DB_PATH, EMBED_DIMS, EMBED_MODEL, WEB_DATA_DIR
from .db import open_read_only, read_query, resolve, rows, timed

CONTRACT_VERSION = 1
KST = dt.timezone(dt.timedelta(hours=9))
LABELS = ["Event", "Venue", "District", "Kind", "Place", "Area", "Heritage", "Course", "Source"]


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


def export_graph(conn) -> dict:
    nodes = []
    for r in rows(conn, "MATCH (n) RETURN labels(n) AS labels, properties(n) AS p ORDER BY n.id"):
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
        nodes.append(node)
    edges = []
    for r in rows(conn, """MATCH (a)-[r]->(b)
        RETURN labels(a) AS la, a.id AS a, type(r) AS t, properties(r) AS p, labels(b) AS lb, b.id AS b
        ORDER BY t, a, b"""):
        s, t = nid(primary_label(r["la"]), r["a"]), nid(primary_label(r["lb"]), r["b"])
        edges.append({"id": eid(r["t"], s, t), "type": r["t"], "source": s, "target": t,
                      "props": {k: scalar(v) for k, v in sorted(r["p"].items())}})
    ids = [e["id"] for e in edges]
    assert len(ids) == len(set(ids)), "duplicate edge ids"
    return {"contractVersion": CONTRACT_VERSION, "nodes": nodes, "edges": edges}


def _src(url, publisher, retrieved):
    return {"url": url, "publisher": publisher, "retrievedOn": retrieved}


def q_tonight(res: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(res, 1):
        e, v, p = nid("Event", r["eventId"]), nid("Venue", r["venueId"]), nid("Place", r["placeId"])
        es, ps, k = nid("Source", r["eventSourceId"]), nid("Source", r["placeSourceId"]), nid("Kind", _kind_id(r["kind"]))
        out.append({
            "rank": i,
            "summaryEn": (f"{r['event']} ({r['kind']}, free) at {r['venue']} -> {r['walkMin']} min walk "
                          f"({r['meters']} m) -> {r['restaurant']} {r['restaurantKo']}, licensed {r['licensedSince']} "
                          f"({r['years']} years)"),
            "score": round(1 - r["meters"] / 700, 3),
            "path": {"nodeIds": [k, e, v, p, es, ps],
                     "edgeIds": [eid("OF_KIND", e, k), eid("HELD_AT", e, v), eid("NEAR", e, p),
                                 eid("SOURCED_FROM", e, es), eid("SOURCED_FROM", p, ps)]},
            "sources": [_src(r["eventSource"], "Seoul Open Data Plaza", r["eventRetrievedOn"]),
                        _src(r["placeSource"], r["placePublisher"], r["placeRetrievedOn"])],
        })
    return out


def _kind_id(kind: str) -> str:
    from .common import slug
    return slug(kind)


def q_extend(res: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(res, 1):
        c, p = nid("Course", r["courseId"]), nid("Place", r["placeId"])
        past, now = nid("Event", r["pastEventId"]), nid("Event", r["eventId"])
        v, d, s = nid("Venue", r["venueId"]), nid("District", r["district"]), nid("Source", r["sourceId"])
        out.append({
            "rank": i,
            "summaryEn": (f"Course stop {r['stopOrder']} {r['stopPlace']} <- {r['pastMeters']} m <- past event "
                          f"{r['pastEvent']} -> similar ({r['similarity']}) -> {r['event']} at {r['venue']} "
                          f"({r['district']}), {r['startDate']} .. {r['endDate']}{', free' if r['free'] else ''}"),
            "score": r["similarity"],
            "path": {"nodeIds": [c, p, past, now, v, d, s],
                     "edgeIds": [eid("HAS_STOP", c, p), eid("NEAR", past, p), eid("SIMILAR_TO", past, now),
                                 eid("HELD_AT", now, v), eid("IN_DISTRICT", v, d), eid("SOURCED_FROM", now, s)]},
            "sources": [_src(r["source"], "Seoul Open Data Plaza", r["retrievedOn"])],
        })
    return out


def q_audit(res: list[dict]) -> list[dict]:
    out = []
    total = sum(r["staleFacts"] for r in res) or 1
    for i, r in enumerate(res, 1):
        s = nid("Source", r["sourceId"])
        node_ids, edge_ids = [s], []
        for ex in r["examples"]:
            o = nid(ex["label"], ex["id"])
            node_ids.append(o)
            edge_ids.append(eid("SOURCED_FROM", o, s))
        out.append({
            "rank": i,
            "summaryEn": (f"{r['staleFacts']} facts ({', '.join(r['kinds'])}) rest on {r['publisher']}, "
                          f"last retrieved {r['newestRetrieval']} ({r['daysSinceOldest']} days before {AS_OF})"),
            "score": round(r["staleFacts"] / total, 3),
            "path": {"nodeIds": node_ids, "edgeIds": edge_ids},
            "sources": [_src(r["url"], r["publisher"], r["oldestRetrieval"])],
        })
    return out


QUESTIONS = [
    ("tonight", "Tonight", "01_tonight.cypher",
     "Free traditional music or exhibitions tonight, plus a 30+ year-old restaurant within a 7-minute walk, with sources",
     "오늘 무료 전통음악/전시 + 걸어서 7분 안의 30년 넘은 식당, 출처 포함", {"date": AS_OF}, q_tonight),
    ("extend_course", "Extend a course", "02_extend_course.cypher",
     "What is on this week that fits the Sinchon walking course? Follow SIMILAR_TO from events held next to its stops",
     "신촌 course의 stop 근처에서 열렸던 행사와 비슷한, 이번 주에 열리는 행사", {"date": AS_OF, "until": "2026-12-17"},
     q_extend),
    ("trust_audit", "Trust audit", "03_trust_audit.cypher",
     "Which facts have not been re-checked in 30 days, and which source do they rest on?",
     "30일 넘게 재확인 안 된 사실은 무엇이고 어느 출처인가", {"date": AS_OF, "staleAfterDays": 30}, q_audit),
]


def export_questions(conn) -> dict:
    out = []
    ran = dt.datetime.now(KST).replace(microsecond=0).isoformat()
    for qid, title, fname, en, ko, params, fn in QUESTIONS:
        text = read_query(fname)
        res, ms = timed(conn, text)
        out.append({"id": qid, "title": title, "questionEn": en, "questionKo": ko, "cypher": text,
                    "queryFile": f"queries/{fname}", "params": params, "ranAt": ran, "elapsedMs": ms,
                    "answers": fn(res)})
    return {"contractVersion": CONTRACT_VERSION, "questions": out}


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
        "counts": {"nodes": len(graph["nodes"]), "relationships": len(graph["edges"]),
                   "byLabel": by_label, "byType": by_type},
        "indexes": indexes,
        "embeddingModel": EMBED_MODEL,
        "embeddingDims": EMBED_DIMS,
        "mcp": "relate serve --mcp stdio --database data/golmok.rl --read-only --safe",
    }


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


def export(out_dir: Path = WEB_DATA_DIR) -> dict:
    with open_read_only() as conn:
        graph = export_graph(conn)
        questions = export_questions(conn)
        meta = export_meta(conn, graph)
    check(graph, questions)
    out = resolve(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in (("graph", graph), ("questions", questions), ("meta", meta)):
        (out / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {"out": str(out_dir), "nodes": len(graph["nodes"]), "edges": len(graph["edges"]),
               "answers": {q["id"]: len(q["answers"]) for q in questions["questions"]}}
    return summary
