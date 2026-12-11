"""Re-check with receipts: offline tests (the fetch is mocked) on a temporary copy of the store.

Run: python -m unittest -v tests.test_recheck
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import relate

from golmok.common import ROOT
from golmok.recheck import (CREATE_VERIFICATION, Fetched, Fetcher, StoreLocked, classify_event, copy_receipts,
                            fact_fingerprint, make_record, parse_robots, recheck, robots_allows, write_verification)

sys.path.insert(0, str(ROOT / "scripts"))
from verifier_guard import check as guard_check  # noqa: E402
from verifier_guard import check_parameters  # noqa: E402

DB = ROOT / "data" / "golmok.rl"
RELATE = shutil.which("relate")
EVENT = {"id": "seoul-159756", "nameKo": "[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들",
         "startDate": "2026-10-21", "endDate": "2027-02-21", "sourceId": "s_5b784e0d"}

# Receipts written by tests carry this fixed time (the demo date), never the wall clock.
CHECKED_AT = "2026-12-11T12:00:00+09:00"

CULTURE_ROBOTS = """# 일반 봇 대상 규칙
User-agent:Google-Extended
Allow: /

User-agent: *
Disallow: /
Allow: /culture/culture/
Allow: /en/
"""


def page(title: str, dates: str) -> str:
    return (f"<html><head><title>전시(상세)</title><script>var x='2020-01-01~2020-01-02';</script></head>"
            f"<body><h3>{title}</h3><ul><li>기간 {dates.replace('~', ' ~ ')}</li></ul></body></html>")


class FakeFetcher(Fetcher):
    """No network: answers from a dict url -> Fetched, or 'same' to echo the stored values back."""

    def __init__(self, by_id: dict[str, str] | None = None):
        super().__init__(min_interval=0)
        self.by_id = by_id or {}
        self.calls: list[str] = []
        self.facts: dict[str, dict] = {}

    def fetch(self, url: str) -> Fetched:
        self.calls.append(url)
        code = url.split("cultcode=")[1].split("&")[0]
        mode = self.by_id.get(f"seoul-{code}", "same")
        if mode == "404":
            return Fetched(url, 404, "<html>없음</html>")
        if mode == "timeout":
            return Fetched(url, None, error="TimeoutError: timed out")
        if mode == "robots":
            return Fetched(url, None, error="robots.txt disallows this URL", robots_allowed=False)
        f = self.facts[f"seoul-{code}"]
        dates = f"{f['startDate']}~{f['endDate']}" if mode == "same" else mode
        return Fetched(url, 200, page(f["nameKo"], dates))


def store_copy(tmp: str, name: str = "golmok.rl") -> Path:
    """A temporary copy of the committed store with its receipts removed (the tests count receipts from zero)."""
    p = Path(tmp) / name
    shutil.copyfile(DB, p)
    c = relate.connect(str(p))
    try:
        c.execute("MATCH (v:Verification) DETACH DELETE v")
    finally:
        c.close()
    return p


def facts_by_id(path: Path, ids: list[str]) -> dict[str, dict]:
    c = relate.connect(str(path), read_only=True)
    try:
        return {r["id"]: dict(r) for r in c.execute(
            "MATCH (e:Event) WHERE e.id IN $ids RETURN e.id AS id, e.nameKo AS nameKo, toString(e.startDate) AS "
            "startDate, toString(e.endDate) AS endDate, properties(e) AS props", {"ids": ids})}
    finally:
        c.close()


def count(path: Path, q: str) -> int:
    c = relate.connect(str(path), read_only=True)
    try:
        return list(c.execute(q))[0]["n"]
    finally:
        c.close()


class RobotsTests(unittest.TestCase):
    def test_longest_match_wins_not_first_rule(self):
        # Python's urllib.robotparser applies the first matching rule and would refuse everything here.
        rules = parse_robots(CULTURE_ROBOTS, "golmok-recheck/0.1")
        self.assertTrue(robots_allows(rules, "https://culture.seoul.go.kr/culture/culture/cultureEvent/view.do?cultcode=1"))
        self.assertFalse(robots_allows(rules, "https://culture.seoul.go.kr/admin/login.do"))

    def test_specific_agent_group(self):
        rules = parse_robots("User-agent: golmok-recheck\nDisallow: /x\n\nUser-agent: *\nDisallow: /\n", "golmok-recheck/0.1")
        self.assertTrue(robots_allows(rules, "https://a.b/y"))
        self.assertFalse(robots_allows(rules, "https://a.b/x/1"))


class ClassifyTests(unittest.TestCase):
    def test_outcomes(self):
        f = EVENT
        self.assertEqual(classify_event(Fetched("u", 200, page(f["nameKo"], "2026-10-21~2027-02-21")), f)[0], "confirmed")
        out, note = classify_event(Fetched("u", 200, page(f["nameKo"], "2026-10-21~2026-12-01")), f)
        self.assertEqual(out, "changed")
        self.assertIn("2026-10-21~2026-12-01", note)
        self.assertEqual(classify_event(Fetched("u", 200, page("다른 행사", "2026-10-21~2027-02-21")), f)[0], "changed")
        self.assertEqual(classify_event(Fetched("u", 404, ""), f)[0], "changed")
        self.assertEqual(classify_event(Fetched("u", 503, ""), f)[0], "unreachable")
        self.assertEqual(classify_event(Fetched("u", None, error="timeout"), f)[0], "unreachable")
        self.assertEqual(classify_event(Fetched("u", None, robots_allowed=False), f)[0], "unreachable")

    def test_dates_inside_script_tags_are_ignored(self):
        out, _ = classify_event(Fetched("u", 200, page(EVENT["nameKo"], "2026-10-21~2027-02-21")), EVENT)
        self.assertEqual(out, "confirmed")


class RecheckTests(unittest.TestCase):
    def test_changed_and_unreachable_stay_due_with_separate_retry_day(self):
        from golmok.recheck import STALE_EVENTS
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            ids = ["seoul-157652", "seoul-159756", "seoul-159958"]
            self.run_recheck(path, {ids[0]: "404", ids[1]: "timeout"}, ids=ids,
                             checked_at=lambda: "2026-12-11T12:00:00+09:00")
            c = relate.connect(str(path), read_only=True)
            try:
                explicit = [dict(r) for r in c.execute(STALE_EVENTS, {"ids": ids, "date": "2026-12-11", "limit": 500})]
                for r in explicit:
                    if r["id"] == ids[2]:
                        self.assertEqual((r["ageDays"], r["isDue"]), (0, False))
                    else:
                        self.assertEqual((r["ageDays"], r["isDue"], r["retryReady"], r["nextRetry"]),
                                         (37, True, False, "2026-12-12"))
                selected = lambda date: [dict(r) for r in c.execute(STALE_EVENTS, {"ids": None, "date": date, "limit": 500})]
                today, tomorrow = selected("2026-12-11"), selected("2026-12-12")
                self.assertEqual(len(today), 206)  # 208 due, with 2 deferred attempts
                self.assertEqual(len(tomorrow), 208)
                self.assertTrue(set(ids[:2]) <= {r["id"] for r in tomorrow})
                audit = list(c.execute((ROOT / "queries/03_trust_audit.cypher").read_text(encoding="utf-8").rstrip().rstrip(';'),
                                       {"date": "2026-12-11"}))
                ev = next(r for r in audit if r["sourceId"] == EVENT["sourceId"])
                self.assertEqual(ev["staleFacts"], len(today) + ev["retryDeferredFacts"])
                # Relevant current evening events with eligible restaurants outrank remote/ended records.
                first = tomorrow[0]
                self.assertTrue(first["current"] and first["evening"])
                self.assertGreater(first["nearRestaurants"], 0)
            finally:
                c.close()

    def test_reader_waits_for_writer_then_reads_new_receipt(self):
        import threading
        from golmok.db import open_read_only
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            holder = relate.connect(str(path))
            try:
                with self.assertRaisesRegex(StoreLocked, "one writer OR many readers"):
                    with open_read_only(path, wait_s=0.05):
                        pass
                write_verification(holder, make_record(EVENT, Fetched("https://example.org", 200), "confirmed", "lock test"))
                results = []
                def read_after_release():
                    try:
                        with open_read_only(path, wait_s=2) as reader:
                            results.append(list(reader.execute("MATCH (v:Verification) RETURN count(v) AS n"))[0]["n"])
                    except Exception as e:
                        results.append(e)
                thread = threading.Thread(target=read_after_release)
                thread.start()
                time.sleep(0.15)
                holder.close()
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())
                self.assertEqual(results, [1])
            finally:
                holder.close()

    def run_recheck(self, path: Path, modes: dict, **kw):
        # Pin the receipt timestamp to the demo date so assertions "as of 2026-12-11" do not depend on the clock.
        kw.setdefault("checked_at", lambda: CHECKED_AT)
        ids = kw.pop("ids", None)
        fetcher = FakeFetcher(modes)
        stale = facts_by_id(path, ids or [])
        fetcher.facts = stale
        if ids is None:  # pick up whatever recheck selects
            fetcher.facts = facts_by_id(path, [r["id"] for r in _all_event_ids(path)])
        return recheck(kw.pop("limit", 3), ids=ids, db_path=path, fetcher=fetcher, log=lambda *_: None, **kw), fetcher

    def test_recheck_adds_receipts_and_never_changes_facts(self):
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            ids = ["seoul-157652", "seoul-159756", "seoul-159958"]
            before_facts = facts_by_id(path, ids)
            c = relate.connect(str(path), read_only=True)
            fp_before = fact_fingerprint(c)
            c.close()
            res, fetcher = self.run_recheck(path, {"seoul-157652": "2026-05-06~2026-10-21", "seoul-159958": "404"},
                                            ids=ids)
            self.assertEqual(res["checked"], 3)
            self.assertEqual(res["outcomes"], {"changed": 2, "confirmed": 1})
            self.assertEqual(len(fetcher.calls), 3)
            c = relate.connect(str(path), read_only=True)
            try:
                self.assertEqual(fact_fingerprint(c), fp_before)
                n = list(c.execute("MATCH (v:Verification) RETURN count(v) AS n"))[0]["n"]
                self.assertEqual(n, 3)
                for r in c.execute("""MATCH (v:Verification)
                        RETURN v.outcome AS o, COUNT { (v)-[:VERIFIES]->(:Event) } AS ver,
                               COUNT { (v)-[:USED_SOURCE]->(:Source) } AS used, v.checker AS checker"""):
                    self.assertEqual((r["ver"], r["used"], r["checker"]), (1, 1, "script"))
                changed = list(c.execute("MATCH (v:Verification)-[:VERIFIES]->(e:Event {id: 'seoul-157652'}) "
                                         "RETURN v.note AS note, toString(e.endDate) AS end"))[0]
                self.assertIn("2026-10-21", changed["note"])
                self.assertEqual(changed["end"], "2026-12-31", "a 'changed' receipt must not touch the fact")
            finally:
                c.close()
            self.assertEqual(facts_by_id(path, ids), before_facts)

    def test_stale_selection_and_audit_use_latest_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            self.run_recheck(path, {}, ids=["seoul-159756"])
            c = relate.connect(str(path), read_only=True)
            try:
                audit = [dict(r) for r in c.execute((ROOT / "queries/03_trust_audit.cypher").read_text(
                    encoding="utf-8").strip().rstrip(";"), {"date": "2026-12-11"})]
                ev = next(a for a in audit if a["sourceId"] == "s_5b784e0d")
                self.assertEqual((ev["facts"], ev["staleFacts"], ev["confirmedFacts"]), (209, 208, 1))
                # the same receipt is invisible on an earlier date
                early = [dict(r) for r in c.execute((ROOT / "queries/03_trust_audit.cypher").read_text(
                    encoding="utf-8").strip().rstrip(";"), {"date": "2026-12-10"})]
                self.assertEqual(next(a for a in early if a["sourceId"] == "s_5b784e0d")["checkedFacts"], 0)
            finally:
                c.close()
            # a fact confirmed today is no longer stale, so the next run picks other facts
            res, _ = self.run_recheck(path, {}, limit=2, dry_run=True)
            self.assertNotIn("seoul-159756", [r["factId"] for r in res["results"]])

    def test_failed_transaction_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            conn = relate.connect(str(path))
            conn.autocommit = False
            rec = make_record({**EVENT}, Fetched("u", 200), "confirmed", "x", checked_at="not a datetime")
            with self.assertRaises(Exception):
                write_verification(conn, rec)
            conn.close()
            self.assertEqual(count(path, "MATCH (v:Verification) RETURN count(v) AS n"), 0)

    def test_fingerprint_catches_a_changed_fact(self):
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            c = relate.connect(str(path))
            before = fact_fingerprint(c)
            c.execute("MATCH (e:Event {id: 'seoul-159756'}) SET e.endDate = date('2027-03-01')")
            after = fact_fingerprint(c)
            c.close()
            self.assertNotEqual(before["sha256"], after["sha256"])

    def test_second_writer_is_refused_while_the_store_is_held(self):
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            holder = relate.connect(str(path))          # this process is the single writer
            try:
                with self.assertRaises(StoreLocked):
                    recheck(1, ids=["seoul-159756"], db_path=path, fetcher=FakeFetcher(), wait_s=0.3,
                            log=lambda *_: None)
                p = subprocess.run([sys.executable, "-m", "golmok", "recheck", "--limit", "1", "--db", str(path),
                                    "--wait", "0.3"], cwd=ROOT, capture_output=True, timeout=60)
                self.assertEqual(p.returncode, 5, p.stderr.decode("utf-8", "replace"))
                self.assertIn(b"storage locked", p.stderr)
                if RELATE:
                    q = subprocess.run([RELATE, "query", "--database", str(path), "CREATE (:X)"],
                                       capture_output=True, timeout=60)
                    self.assertEqual(q.returncode, 5)
            finally:
                holder.close()
            self.assertEqual(count(path, "MATCH (n:X) RETURN count(n) AS n"), 0)

    def test_receipts_survive_a_rebuild(self):
        with tempfile.TemporaryDirectory() as d:
            old = store_copy(d)
            self.run_recheck(old, {}, ids=["seoul-159756"])
            new = store_copy(d, "new.rl")
            c = relate.connect(str(new))
            try:
                self.assertEqual(copy_receipts(old, c), {"copied": 1, "skipped": 0})
            finally:
                c.close()
            self.assertEqual(count(new, "MATCH (:Verification)-[:VERIFIES]->(:Event {id: 'seoul-159756'}) "
                                        "RETURN count(*) AS n"), 1)


def _all_event_ids(path: Path) -> list[dict]:
    c = relate.connect(str(path), read_only=True)
    try:
        return [dict(r) for r in c.execute("MATCH (e:Event) RETURN e.id AS id")]
    finally:
        c.close()


class VerifierGuardTests(unittest.TestCase):
    def test_allows_only_receipt_creation(self):
        self.assertIsNone(guard_check(CREATE_VERIFICATION))
        for bad in ["MATCH (e:Event {id: 'x'}) SET e.endDate = date('2027-01-01')",
                    "MATCH (v:Verification) DETACH DELETE v",
                    "MATCH (e:Event {id: 'x'}) REMOVE e.free",
                    "MERGE (v:Verification {id: 'x'})",
                    "CREATE (:Event {id: 'fake'})",
                    "MATCH (a:Event), (b:Place) CREATE (a)-[:NEAR {meters: 1}]->(b)",
                    "CREATE INDEX x FOR (n:Event) ON (n.name)",
                    "MATCH (n) RETURN n LIMIT 1"]:
            self.assertIsNotNone(guard_check(bad), bad)

    def test_receipt_template_rejects_comment_and_unlabeled_bypasses(self):
        for bad in [
            "MATCH (e:Event) CREATE (v:Verification {url: 'https://example.org'}) SET e.name='tampered'",
            "MATCH (e:Event) CREATE (v:Verification {note: '/*'}) DELETE e",
            "CREATE ()", "CREATE (n)", "CREATE (v:Verification)-[:VERIFIES]->()",
            CREATE_VERIFICATION + " SET f.name = $note",
            CREATE_VERIFICATION + " CREATE (:Event {id: $id})",
            CREATE_VERIFICATION + " CREATE ()",
            CREATE_VERIFICATION.replace(":Verification", ":$($label)"),
        ]:
            self.assertIsNotNone(guard_check(bad), bad)
        self.assertIsNone(guard_check("// receipt only\n" + CREATE_VERIFICATION + ";"))
        self.assertIsNone(guard_check(CREATE_VERIFICATION.replace("MATCH", "MATCH  /* gap */")))

    def test_guarded_template_writes_receipt_with_literal_url_in_parameters(self):
        # Exercise the accepted template in Relate; URL/comment-like values never enter its statement text.
        with tempfile.TemporaryDirectory() as d:
            path = store_copy(d)
            c = relate.connect(str(path))
            try:
                before = fact_fingerprint(c)
                record = make_record(EVENT, Fetched(EVENT.get("officialUrl", "https://example.org"), 200,
                                     page(EVENT["nameKo"], "2026-10-21~2027-02-21")), "confirmed", "test receipt", checker="test")
                record["url"] = "https://example.org/SET?note=/*comment*/"
                self.assertIsNone(guard_check(CREATE_VERIFICATION))
                write_verification(c, record)
                self.assertEqual(fact_fingerprint(c), before)
            finally:
                c.close()

    def test_hook_exit_codes(self):
        for stmt, code in [(CREATE_VERIFICATION, 0), ("MATCH (e:Event) SET e.name = 'x'", 2)]:
            p = subprocess.run([sys.executable, str(ROOT / "scripts/verifier_guard.py")],
                               input=json.dumps({"tool_name": "mcp__golmok_verifier__write_cypher",
                                                 "tool_input": {"statement": stmt, "parameters": make_record(
                                                     EVENT, Fetched("https://example.org", 200), "confirmed", "test")}}),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, code, p.stderr)

    def test_receipt_bound_values_are_validated(self):
        rec = make_record(EVENT, Fetched("https://example.org", 200), "confirmed", "test")
        self.assertIsNone(check_parameters(rec))
        for patch in [{"outcome": "invented"}, {"checkedAt": "2026-12-11"}, {"httpStatus": True},
                      {"httpStatus": None}, {"fieldsChecked": "all fields"}, {"url": "javascript:alert(1)"},
                      {"extra": "unexpected"}, {"note": None}]:
            self.assertIsNotNone(check_parameters({**rec, **patch}), patch)

    def test_verifier_config(self):
        cfg = json.loads((ROOT / ".mcp.verifier.json").read_text(encoding="utf-8"))["mcpServers"]["golmok_verifier"]
        self.assertNotIn("--read-only", cfg["args"])
        self.assertIn("--safe", cfg["args"])
        hooks = json.loads((ROOT / "scripts/verifier_settings.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(hooks["PreToolUse"][0]["matcher"], "mcp__golmok_verifier__write_cypher")
        ro = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["golmok"]
        self.assertIn("--read-only", ro["args"])


# The last commit whose data/golmok.rl was written by `build` (no receipts yet). Update it after a rebuild.
FACTS_BASELINE_REV = "052f5bc"


class CommittedStoreTests(unittest.TestCase):
    def test_receipts_change_routes_without_changing_facts(self):
        from golmok.db import default_params, read_query, rows, statement
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "routing.rl"
            shutil.copyfile(DB, path)
            c = relate.connect(str(path))
            try:
                before = fact_fingerprint(c)
                def query(name, **params):
                    return rows(c, statement(read_query(name)), {**default_params(name), **params})
                walk = query("05_walk_chain.cypher")
                market = next(r for r in walk if r["eventId"] == "seoul-159960")
                self.assertEqual((market["legs"], market["walkMin"]), (2, 28))
                self.assertIn("seoul-159958", market["nodeIds"])
                self.assertFalse(any("seoul-157652" in r["nodeIds"] for r in walk))
                self.assertNotIn("seoul-157652", [r["eventId"] for r in query("01_tonight.cypher")])
                # A later confirmed receipt restores eligibility; a future receipt is invisible.
                fact = {**EVENT, "id": "seoul-157652"}
                for outcome, stamp, minutes in [("confirmed", "2026-12-11T20:00:00+09:00", 23),
                                                ("unreachable", "2026-12-12T20:00:00+09:00", 23),
                                                ("unreachable", "2026-12-11T21:00:00+09:00", 28)]:
                    write_verification(c, make_record(fact, Fetched("https://example.org", 200), outcome,
                                                     "offline eligibility regression", checked_at=stamp))
                    market = next(r for r in query("05_walk_chain.cypher") if r["eventId"] == "seoul-159960")
                    self.assertEqual(market["walkMin"], minutes)
                self.assertEqual(query("05_walk_chain.cypher", eventId="seoul-157652"), [])
                # Course extensions apply the same policy, even when the excluded event is not the concert.
                extended = query("02_extend_course.cypher")
                event_id = extended[0]["eventId"]
                write_verification(c, make_record({**EVENT, "id": event_id}, Fetched("https://example.org", 503),
                                                 "unreachable", "offline course regression",
                                                 checked_at="2026-12-11T22:00:00+09:00"))
                self.assertNotIn(event_id, [r["eventId"] for r in query("02_extend_course.cypher")])
                self.assertEqual(fact_fingerprint(c), before)
            finally:
                c.close()

    def test_committed_receipts_never_changed_a_fact(self):
        """The facts in the working store equal the facts in the last built store: receipts only added nodes."""
        from golmok.recheck import facts_check
        try:
            res = facts_check(FACTS_BASELINE_REV)
        except subprocess.CalledProcessError:
            self.skipTest("baseline revision not in this clone (shallow clone?)")
        self.assertTrue(res["factsUnchanged"], res)
        self.assertGreaterEqual(res["verifications"]["added"], 0)


if __name__ == "__main__":
    unittest.main()
