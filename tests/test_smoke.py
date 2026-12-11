"""Smoke tests. Need only requirements.txt (relate-db). Run: python -m unittest -v

Tests that need the `relate` CLI are skipped when it is not on PATH.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from golmok.common import ROOT
from golmok.db import default_params, open_read_only, read_query, rows, statement

DB = ROOT / "data" / "golmok.rl"
QUERIES = sorted((ROOT / "queries").glob("*.cypher"))
RELATE = shutil.which("relate")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class StoreTests(unittest.TestCase):
    def test_store_opens_read_only_and_is_not_modified(self):
        before = sha(DB)
        with open_read_only() as conn:
            n = rows(conn, "MATCH (n) RETURN count(n) AS n")[0]["n"]
        self.assertGreater(n, 400)
        self.assertEqual(before, sha(DB), "reading changed the committed store")

    def test_counts(self):
        with open_read_only() as conn:
            by_label = {r["l"]: r["n"] for r in rows(conn, "MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n")}
            by_type = {r["t"]: r["n"] for r in rows(conn, "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n")}
        for label in ["Event", "Venue", "District", "Kind", "Place", "Area", "Heritage", "Course", "Source"]:
            self.assertGreater(by_label.get(label, 0), 0, label)
        for t in ["HELD_AT", "IN_DISTRICT", "OF_KIND", "NEAR", "IN_AREA", "PART_OF", "HAS_HERITAGE", "HAS_STOP",
                  "SOURCED_FROM", "SIMILAR_TO"]:
            self.assertGreater(by_type.get(t, 0), 0, t)

    def test_every_vector_is_searchable(self):
        # count(embedding) also counts wrong-length vectors; SEARCH silently skips them.
        with open_read_only() as conn:
            for label, idx in (("Event", "event_embedding"), ("Place", "place_embedding")):
                n = rows(conn, f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"]
                hits = rows(conn, f"""MATCH (a:{label}) WITH a LIMIT 1
                    MATCH (n:{label}) SEARCH n IN (VECTOR INDEX {idx} FOR a.embedding LIMIT 1000) SCORE AS s
                    RETURN count(n) AS n""")[0]["n"]
                self.assertEqual(hits, n, label)

    def test_near_distance_matches_coordinates(self):
        with open_read_only() as conn:
            res = rows(conn, """MATCH (e:Event)-[n:NEAR]->(p:Place)
                RETURN n.meters AS m, point.distance(e.location, p.location) AS d LIMIT 50""")
        self.assertTrue(res)
        for r in res:
            self.assertLessEqual(abs(r["m"] - r["d"]), 1)


    def test_near_matches_haversine_from_source_json(self):
        import math
        ev = {e["id"]: e for e in json.loads((ROOT / "data/source/events.json").read_text(encoding="utf-8"))}
        pl = {p["id"]: p for p in json.loads((ROOT / "data/source/places.json").read_text(encoding="utf-8"))}
        with open_read_only() as conn:
            res = rows(conn, "MATCH (e:Event)-[n:NEAR]->(p:Place) RETURN e.id AS e, p.id AS p, n.meters AS m "
                             "ORDER BY e.id, p.id LIMIT 3")
        for r in res:
            a, b = ev[r["e"]], pl[r["p"]]
            la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
            h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
            meters = 2 * 6371008.8 * math.asin(math.sqrt(h))
            self.assertLess(abs(meters - r["m"]), 5, r)


class QueryTests(unittest.TestCase):
    def test_query_files_are_model_free_and_bounded(self):
        self.assertGreaterEqual(len(QUERIES), 3)
        for q in QUERIES:
            text = q.read_text(encoding="utf-8")
            code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("//"))
            used = set(re.findall(r"\$([A-Za-z_]\w*)", code))
            self.assertIn("date", used, f"{q.name} does not take $date")
            self.assertLessEqual(used, set(default_params(q.name)), f"{q.name}: parameter without a default")
            self.assertRegex(code, r"\bLIMIT\b", q.name)
            self.assertNotRegex(code, r"date\(\s*\)", f"{q.name} uses today's date instead of a fixed one")

    def test_query_files_return_rows(self):
        with open_read_only() as conn:
            for q in QUERIES:
                res = rows(conn, statement(q.read_text(encoding="utf-8")), default_params(q.name))
                if q.name == "07_receipts.cypher":  # empty until a re-check ran; tests/test_recheck.py covers it
                    continue
                self.assertTrue(res, f"{q.name} returned no rows")

    def run_query(self, name):
        with open_read_only() as conn:
            return rows(conn, statement(read_query(name)), default_params(name))

    def test_tonight_is_diverse_and_on_that_evening(self):
        res = self.run_query("01_tonight.cypher")
        per_event = {}
        for r in res:
            per_event[r["eventId"]] = per_event.get(r["eventId"], 0) + 1
            self.assertTrue(r["runsUntil"] == "?" or r["runsUntil"] > "18:00", r)
            self.assertLessEqual(r["walkMin"], 10)
            self.assertGreaterEqual(r["years"], 30)
        self.assertGreaterEqual(len(per_event), 3, "tonight should name at least 3 different events")
        self.assertLessEqual(max(per_event.values()), 2)

    def test_tonight_respects_weekday(self):
        # 2026-12-14 is a Monday: an event whose schedule closes on Mondays must not appear
        with open_read_only() as conn:
            res = rows(conn, statement(read_query("01_tonight.cypher")), {"date": "2026-12-14"})
            closed = {r["id"] for r in rows(conn, "MATCH (e:Event) WHERE split(e.latestTimeByDay, ',')[0] = '-' "
                                                  "RETURN e.id AS id LIMIT 1000")}
        self.assertFalse({r["eventId"] for r in res} & closed)

    def test_extend_course_is_walkable(self):
        res = self.run_query("02_extend_course.cypher")
        self.assertTrue(res)
        for r in res:
            self.assertLessEqual(r["meters"], 1200, r)

    def test_walk_chain_has_receipts_for_every_hop(self):
        res = self.run_query("05_walk_chain.cypher")
        self.assertTrue(res)
        self.assertGreater(max(r["legs"] for r in res), 1, "no multi-leg chain")
        for r in res:
            self.assertEqual(len(r["hops"]), 2 * r["legs"] + 1)
            for h in r["hops"]:
                self.assertTrue(h["receipts"], f"hop {h['id']} has no source")

    def test_walk_chain_is_evening_and_matches_export(self):
        res = self.run_query("05_walk_chain.cypher")
        for r in res:  # same rule as 01_tonight: listed that weekday until after 18:00, or "?"
            self.assertTrue(r["runsUntil"] == "?" or r["runsUntil"] > "18:00", r["schedule"])
        exported = next(q for q in json.loads((ROOT / "web" / "public" / "data" / "questions.json")
                                              .read_text(encoding="utf-8"))["questions"] if q["id"] == "walk_chain")
        self.assertEqual([r["nodeIds"] for r in res],
                         [[n.split(":", 1)[1] for n in a["path"]["nodeIds"]] for a in exported["answers"]],
                         "CLI rows differ from the exported rows (tie-break?)")

    @unittest.skipUnless(RELATE, "relate CLI not on PATH")
    def test_relate_cli_runs_query_files(self):
        for q in QUERIES:
            args = [a for k, v in default_params(q.name).items() for a in ("--param", f"{k}={json.dumps(v)}")]
            with q.open("rb") as fh:
                p = subprocess.run([RELATE, "query", "--database", "data/golmok.rl", "--read-only", "--json", *args],
                                   stdin=fh, capture_output=True, cwd=ROOT, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
            if "receipts" not in q.name:
                self.assertIn(b"eventId" if "audit" not in q.name else b"sourceId", p.stdout)

    @unittest.skipUnless(RELATE, "relate CLI not on PATH")
    def test_mcp_safe_mode_accepts_query_files(self):
        cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["golmok"]
        self.assertIn("--read-only", cfg["args"])
        self.assertIn("--safe", cfg["args"])
        self.assertNotRegex(json.dumps(cfg), r"[A-Za-z]:\\\\|/Users/|/home/")
        p = subprocess.Popen([RELATE] + cfg["args"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        try:
            def call(i, method, params=None):
                msg = {"jsonrpc": "2.0", "id": i, "method": method}
                if params is not None:
                    msg["params"] = params
                p.stdin.write(json.dumps(msg) + "\n")
                p.stdin.flush()
                return json.loads(p.stdout.readline())
            call(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "golmok-test", "version": "1"}})
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            tools = [t["name"] for t in call(2, "tools/list")["result"]["tools"]]
            self.assertNotIn("write_cypher", tools)
            for i, q in enumerate(QUERIES, 3):
                r = call(i, "tools/call", {"name": "read_cypher",
                                           "arguments": {"statement": statement(q.read_text(encoding="utf-8")),
                                                         "parameters": default_params(q.name)}})
                self.assertFalse(r["result"].get("isError"), f"{q.name}: {r['result']['content'][0]['text'][:300]}")
        finally:
            p.kill()
            p.wait()
            p.stdin.close()
            p.stdout.close()


class DataTests(unittest.TestCase):
    def test_source_json_has_no_private_platform_data(self):
        for f in (ROOT / "data" / "source").glob("*.json"):
            text = f.read_text(encoding="utf-8").lower()
            for word in ("naver", "kakao", "license_mgt_no", "local_tip", "sample"):
                self.assertNotIn(word, text, f"{f.name} contains {word}")
            self.assertIsNone(re.search(r"\b0\d{1,2}-\d{3,4}-\d{4}\b", text), f"{f.name} contains a phone number")

    def test_export_matches_contract(self):
        from golmok.export import export
        with tempfile.TemporaryDirectory() as d:
            export(Path(d))
            graph = json.loads((Path(d) / "graph.json").read_text(encoding="utf-8"))
            questions = json.loads((Path(d) / "questions.json").read_text(encoding="utf-8"))
            meta = json.loads((Path(d) / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["mode"], "single file")
        self.assertEqual(meta["storePath"], "data/golmok.rl")
        self.assertEqual([q["id"] for q in questions["questions"]], ["tonight", "extend_course", "trust_audit", "walk_chain"])
        self.assertEqual(meta["snapshotDate"], "2026-11-04")
        for n in graph["nodes"]:
            self.assertTrue(n["name"])
            self.assertTrue(all(not isinstance(v, (list, dict)) for v in n["props"].values()), n["id"])
        for q in questions["questions"]:
            self.assertEqual(q["cypher"], read_query(Path(q["queryFile"]).name))
        # receipts stay out of the fact graph; they ride along under the optional "verifications" keys
        self.assertNotIn("Verification", {n["label"] for n in graph["nodes"]})
        self.assertFalse({e["type"] for e in graph["edges"]} & {"VERIFIES", "USED_SOURCE"})
        v_ids = {n["id"] for n in graph.get("verifications", {}).get("nodes", [])}
        self.assertEqual(meta["verificationCount"], len(v_ids))
        for v in questions.get("verifications", []):
            self.assertIn(f"Verification:{v['id']}", v_ids)
            self.assertIn(v["outcome"], ("confirmed", "changed", "unreachable"))


if __name__ == "__main__":
    unittest.main()
