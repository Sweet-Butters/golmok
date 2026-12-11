"""`ask` uses the "Tonight" rules of queries/01 as filters and vector SEARCH as the ranking.

No embedding model needed: a stored event embedding stands in for the embedded question.
"""
from __future__ import annotations

import unittest

import copy
import json

from golmok.ask import ask_vector, check_area, find_area, format_answers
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


if __name__ == "__main__":
    unittest.main()
