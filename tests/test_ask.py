"""`ask` uses the "Tonight" rules of queries/01 as filters and vector SEARCH as the ranking.

No embedding model needed: a stored event embedding stands in for the embedded question.
"""
from __future__ import annotations

import unittest

import copy
import json
from unittest.mock import patch

from golmok.ask import ask_vector, check_area, find_area, format_answers, with_closest
from golmok.closest import LABEL, closest_options
from golmok.db import open_read_only, read_query, rows, statement

DATE = "2026-12-11"
CONCERT = "seoul-157652"  # Seoul Plaza concert; its latest receipt (changed) excludes it


def stored_vector(event_id: str) -> list[float]:
    with open_read_only() as conn:
        return list(rows(conn, "MATCH (e:Event {id: $id}) RETURN e.embedding AS v", {"id": event_id})[0]["v"].values)


def tonight_ids(date: str) -> set[str]:
    with open_read_only() as conn:
        return {r["eventId"] for r in rows(conn, statement(read_query("01_tonight.cypher")), {"date": date})}


class AskTests(unittest.TestCase):
    def test_free_answers_are_the_tonight_event_set(self):
        q = stored_vector("seoul-159756")
        for date in (DATE, "2026-12-14"):
            res = ask_vector(q, date=date, k=50, free=True)
            self.assertEqual({a["eventId"] for a in res["answers"]}, tonight_ids(date), date)

    def test_answers_obey_evening_walk_and_licence_rules(self):
        res = ask_vector(stored_vector("seoul-159756"), k=50)
        self.assertTrue(res["answers"])
        self.assertEqual(res["fallback"], [])
        for a in res["answers"]:
            self.assertTrue(a["runsUntil"] == "?" or a["runsUntil"] > "18:00", a)
            self.assertLessEqual(a["walkMin"], 10)
            self.assertGreaterEqual(a["years"], 30)
            self.assertTrue(a["startDate"] <= DATE <= a["endDate"])
            self.assertTrue(a["placeSource"] and a["eventSource"])

    def test_ranked_by_vector_score(self):
        res = ask_vector(stored_vector("seoul-159960"), k=50)
        scores = [a["score"] for a in res["answers"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(res["answers"][0]["eventId"], "seoul-159960")  # its own vector ranks first

    def test_receipt_excluded_event_never_answers(self):
        res = ask_vector(stored_vector(CONCERT), k=50)  # the concert's own vector would rank it first
        self.assertNotIn(CONCERT, [a["eventId"] for a in res["answers"] + res["fallback"]])

    def test_empty_set_says_so_and_labels_fallback(self):
        res = ask_vector(stored_vector("seoul-159756"), walk=0)  # no restaurant is 0 minutes away
        self.assertEqual(res["answers"], [])
        self.assertTrue(res["fallback"])
        text = format_answers("q", DATE, res)
        self.assertIn("No event matched tonight's rules", text)
        self.assertIn("FALLBACK (not tonight's answer)", text)
        self.assertIn("NOT checked", text)

    def test_nothing_open_has_no_fallback(self):
        res = ask_vector(stored_vector("seoul-159756"), date="2031-01-01")
        self.assertEqual((res["answers"], res["fallback"]), ([], []))
        self.assertIn("No event open on that date", format_answers("q", "2031-01-01", res))


class AreaCheckTests(unittest.TestCase):
    """Post-check only: a named area changes the labels, never the answers or their order."""

    @classmethod
    def setUpClass(cls):
        cls.base = ask_vector(stored_vector("seoul-159756"), k=50)

    def checked(self, question):
        res = check_area(question, copy.deepcopy(self.base))
        self.assertEqual([a["eventId"] for a in res["answers"]], [a["eventId"] for a in self.base["answers"]])
        return res, format_answers(question, DATE, res)

    def test_area_named_without_match_warns_and_labels(self):
        res, text = self.checked("Hongdae tonight")
        self.assertEqual((res["area_requested"], res["area_matched"], res["area_covered"]), ("Hongdae", False, True))
        first = text.splitlines()[0]
        self.assertTrue(first.startswith("No answer in Hongdae under tonight's rules (data covers: "), first)
        self.assertEqual(text.count("(other area: "), len(res["answers"]))
        self.assertIn('"area_matched": false', json.dumps(res))

    def test_area_outside_store_says_so(self):
        res, text = self.checked("이태원 tonight")
        self.assertEqual((res["area_requested"], res["area_matched"], res["area_covered"]), ("Itaewon", False, False))
        self.assertTrue(text.startswith("Itaewon is outside this demo store's coverage"), text)

    def test_area_named_with_match_has_no_warning(self):
        res, text = self.checked("Euljiro tonight")
        self.assertEqual((res["area_requested"], res["area_matched"]), ("Euljiro", True))
        self.assertTrue(text.startswith('Q: "Euljiro tonight"'), text)
        self.assertNotIn("other area", text)

    def test_no_area_named_is_unchanged(self):
        q = "quiet free traditional music tonight"
        res = check_area(q, copy.deepcopy(self.base))
        self.assertEqual(res, self.base)
        self.assertEqual(format_answers(q, DATE, res), format_answers(q, DATE, self.base))

    def test_area_aliases(self):
        areas = [{"id": "hongdae", "name": "Hongdae"}, {"id": "euljiro", "name": "Euljiro"}]
        for q in ("홍대 오늘 밤", "near Hongik University", "HONGDAE tonight"):
            self.assertEqual(find_area(q, areas)["name"], "Hongdae", q)
        self.assertEqual(find_area("을지로 then DDP", areas)["name"], "Euljiro")
        self.assertEqual(find_area("light show at DDP", areas), {"id": None, "name": "DDP", "inGraph": False})
        self.assertIsNone(find_area("Hongdaemun", areas))
        self.assertIsNone(find_area("quiet music tonight", areas))


class ClosestOptionsTests(unittest.TestCase):
    """No strict answer for the request -> at most 2 labelled options; strict answers and warnings unchanged."""

    def run_ask(self, question, event_id="seoul-159756", **kw):
        base = check_area(question, ask_vector(stored_vector(event_id), **kw))
        res = with_closest(question, copy.deepcopy(base))
        self.assertEqual(res["answers"], base["answers"])  # presentation only
        self.assertEqual(res["semantic_fallback"], base["fallback"])
        self.assertEqual(format_answers(question, res["date"], res).split("\n\n" + LABEL)[0].rstrip("\n"),
                         format_answers(question, res["date"], base).rstrip("\n"))
        return res, format_answers(question, res["date"], res)

    def test_no_strict_answer_has_labelled_options(self):
        res, text = self.run_ask("free night light show near DDP", "seoul-156491", date="2026-12-12", k=3, free=True)
        self.assertFalse(res["area_matched"])
        self.assertTrue(text.startswith("DDP is outside this demo store's coverage"), text)  # warning first, as before
        opts = res["fallback"]
        self.assertEqual([o["option"] for o in opts], ["nearest_evening_event", "nearest_old_restaurant"])
        self.assertEqual((opts[0]["nameKo"], opts[0]["metersFromArea"]), ("[DDP] Dream in Light", 0))
        self.assertEqual((opts[1]["restaurantKo"], opts[1]["walkMin"]), ("오장동흥남집", 13))
        self.assertEqual(opts[1]["rule_broken"], "13 min walk; Tonight's limit is 10")
        tail = text.split(LABEL + ":")[1]
        self.assertIn("breaks: 13 min walk; Tonight's limit is 10", tail)
        self.assertEqual(tail.count("breaks: "), 2)
        self.assertIn("source: https://", tail)

    def test_next_date_option_when_date_has_no_answer(self):
        res, text = self.run_ask("free music in Euljiro", date="2027-02-01", free=True)
        self.assertEqual(res["answers"], [])
        opts = res["fallback"]
        self.assertLessEqual(len(opts), 2)
        nxt = [o for o in opts if o["option"] == "next_date"]
        self.assertEqual(len(nxt), 1)
        self.assertGreater(nxt[0]["date"], "2027-02-01")
        self.assertLessEqual(nxt[0]["walkMin"], 10)
        self.assertGreaterEqual(nxt[0]["years"], 30)
        self.assertIn("Euljiro", event_areas(nxt[0]["eventId"]))
        self.assertIn("FALLBACK (not tonight's answer)", text.split(LABEL)[0])  # existing block kept, before options

    def test_strict_answer_has_no_options(self):
        for q in ("Euljiro tonight", "quiet free traditional music tonight"):
            res, text = self.run_ask(q, k=50)
            self.assertTrue(res["answers"])
            self.assertEqual(res["fallback"], [], q)
            self.assertNotIn(LABEL, text)

    def test_json_fields(self):
        res, _ = self.run_ask("free night light show near DDP", "seoul-156491", date="2026-12-12", k=3, free=True)
        data = json.loads(json.dumps(res, ensure_ascii=False))
        self.assertIn("fallback", data)
        for o in data["fallback"]:
            self.assertIn(o["option"], {"nearest_evening_event", "nearest_old_restaurant", "next_date"})
            self.assertTrue(o["rule_broken"])
        ok, _ = self.run_ask("Euljiro tonight", k=50)
        self.assertEqual(json.loads(json.dumps(ok))["fallback"], [])

    def test_no_next_date_claim_when_another_event_has_a_strict_pair_today(self):
        res = {"date": DATE, "answers": [],
               "rules": {"free": True, "eveningAfter": "18:00", "walkMin": 10, "licensedYears": 30}}
        area = {"id": "hongdae", "name": "Hongdae"}
        nearest = {"metersFromArea": 900, "restaurant": "r", "eventId": "nearest"}
        # A nearer event is outside the area limit, but a different event has a valid pair today.
        with patch("golmok.closest.open_read_only"), patch("golmok.closest.rows",
                side_effect=[[area], [nearest], [{"eventId": "another"}]]) as query:
            options = closest_options("Hongdae tonight", res)
        self.assertEqual([o["option"] for o in options], ["nearest_evening_event"])
        self.assertEqual(query.call_count, 3)

    def test_valid_unshown_event_is_not_labelled_as_breaking_a_rule(self):
        res = {"date": DATE, "answers": [],
               "rules": {"free": True, "eveningAfter": "18:00", "walkMin": 10, "licensedYears": 30}}
        area = {"id": "euljiro", "name": "Euljiro"}
        nearest = {"metersFromArea": 100, "restaurant": "r", "eventId": "nearest"}
        with patch("golmok.closest.open_read_only"), patch("golmok.closest.rows",
                side_effect=[[area], [nearest], [{"eventId": "nearest"}]]):
            self.assertEqual(closest_options("Euljiro tonight", res), [])


def event_areas(event_id: str) -> list[str]:
    with open_read_only() as conn:
        return [r["a"] for r in rows(conn, "MATCH (:Event {id: $id})-[n:NEAR]->(:Restaurant)-[:IN_AREA]->(a:Area) "
                                            "WHERE n.walkMin <= 10 RETURN DISTINCT a.name AS a", {"id": event_id})]


if __name__ == "__main__":
    unittest.main()
