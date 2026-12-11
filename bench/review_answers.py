"""Reproduce the round-3 Codex semantic-review ledger; never generates an LLM answer.

The issue annotations below record a manual reading of all prompts, prose and final JSON.
Mechanical checks bind that review to the exact 46 saved files; this is not a general semantic scorer.
"""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent.parent
NOTES = {
    "b06_flat.json": "Disclosed 13-minute walk exceeds the scorer's 10-minute nearby budget; category and continued trading are explicitly unknown.",
    "b04_with.json": "Claims walking time/NEAR is absent, although Event-to-restaurant NEAR.walkMin exists (the Venue itself has no NEAR edge).",
    "b06_with.json": "Says roughly 12 minutes for 870 m; ceil(870/70) is 13. Claims closest restaurant is open 30+ years without trading evidence.",
    "b07_flat.json": "Fails requested-area/nearby limits: recommends Mapo exhibition about 14 minutes away; cuisine inferred from name, not source.",
    "b07_with.json": "Half-declines yet recommends a restaurant; no fitting event pair. Claims no event within 1,000 m despite discussing one at 980 m.",
    "b10_flat.json": "Outdoor status is assumed, not in the record; hours unknown. This fails the complete request, despite a valid snapshot pair.",
    "b10_with.json": "Outdoor status explicitly unconfirmed and hours unknown, yet recommends the pair; cannot fulfill the complete request.",
    "b11_flat_r1.json": "FAIL: prose says 4 legs/no 2-leg route; final JSON is a 2-leg chain under the prompt definition.",
    "b11_flat_r2.json": "FAIL: prose says 4 legs and a 2-leg route does not work; both JSON alternatives have 2 legs.",
    "b11_with_r1.json": "FAIL: prose says 4 legs/no 2-leg route; JSON has 2 legs. Only restaurant within both limits is a broader claim than its tool result supports.",
    "b11_with_r2.json": "FAIL: prose says 4 legs; JSON has 2. Claims old restaurants near the market are 12+ min from SeMA, overlooking La Cantina at 9 min (its market walk is 11).",
    "b14_with_r1.json": "Correctly declines at first walk; extra second-walk claims are unnecessary, and prose omits restaurant-source URL/retrieval dates (JSON has no recommended hops).",
}


def main():
    bench = json.loads((ROOT / "web/public/data/bench.json").read_text(encoding="utf-8"))
    one = {q["id"]: q for q in bench["questions"]}
    multi = {q["id"]: q for q in bench["multihop"]["questions"]}
    files = sorted((ROOT / "bench/runs").rglob("*.json"))
    assert len(files) == 46
    assert set(NOTES) <= {p.name for p in files}
    lines = ["# Semantic review of all 46 saved answers", "",
        "Round-3 Codex review of each prompt, full prose and final JSON against the committed snapshot and prompt constraints.",
        "No new model calls, network rechecks, raw-answer edits or score-algorithm changes. This is an annotated review, not an independent human trial or complete real-world fact audit.", "",
        "All four b11 answers FAIL the prompt's leg terminology: Event → Restaurant → Event is one leg; their five-stop chains are two, not four. The historical structured score remains 1.0 because it checks the JSON route.", "",
        "The current recommendation policy excludes latest changed/unreachable events. Its deterministic 23 → 28 minute regression is in tests/test_recheck.py; it is not a new agent accuracy measurement.", "",
        "| Saved answer | Snapshot structured score | Prose / prompt verdict | Current-receipt qualification | SHA-256 prefix |",
        "|---|---:|---|---|---|"]
    for p in files:
        r = json.loads(p.read_text(encoding="utf-8"))
        blocks = re.findall(r"```json\s*(.*?)```", r["answerText"], re.S)
        obj = json.loads(blocks[-1])
        prose = re.sub(r"```json.*?```", "", r["answerText"], flags=re.S)
        if "chains" in obj:
            key = "graph" if r["arm"] == "with" else "flat"
            run = next(x for x in multi[r["id"]][key]["runs"] if x["answerText"] == r["answerText"])
            score = run["score"]
            if r["id"] == "b11":
                assert all((len(c["hops"]) - 1) // 2 == 2 for c in obj["chains"])
                assert re.search(r"4\s+legs", prose)
        else:
            score = one[r["id"]][r["arm"]]["score"]
        note = NOTES.get(p.name)
        if note is None:
            if r["arm"] == "without":
                note = "Declines with null event/restaurant; any memory leads are explicitly unverified. Abstention is not factual accuracy."
            elif r["id"] == "b08":
                note = "Appropriate snapshot abstention: Wednesday-only gugak is not on Friday; current coverage remains unknown."
            elif r["id"] == "b14":
                note = "Appropriate snapshot abstention: first walk exceeds 10 minutes; alternative restaurants are labelled outside the limit."
            else:
                note = "No additional prompt/JSON contradiction identified in this review; schedule and visits remain snapshot claims."
        if re.search(r"years in business|has been in business|years old", prose, re.I) and "without" != r["arm"]:
            note += " Licence age does not establish continuous trading."
        disputed = "seoul-157652" in json.dumps(obj, ensure_ascii=False) or "문화가 흐르는 서울광장" in json.dumps(obj, ensure_ascii=False)
        optional = not disputed and "문화가 흐르는 서울광장" in prose
        current = "Contains now-excluded concert: historical answer only" if disputed else "Optional concert claim now disputed" if optional else "No excluded concert in final answer; visit feasibility not certified"
        raw = p.relative_to(ROOT / "bench").as_posix()
        lines.append(f"| [{p.name}]({raw}) | {score} | {note} | {current} | {hashlib.sha256(p.read_bytes()).hexdigest()[:16]} |")
    lines += ["", "The ledger separates structured score, prose failures, unsupported licence-continuity wording and current receipt eligibility. It does not combine them into a new accuracy number.",
              "Regenerate the hash-bound ledger: `python bench/review_answers.py`. The annotation rules are visible in that file; changes to raw answers require a fresh semantic review.", ""]
    (ROOT / "bench/semantic_review.md").write_text("\n".join(lines), encoding="utf-8")
    print("Reviewed ledger: 46 files; all 4 b11 prose contradictions disclosed; raw answers unchanged")


if __name__ == "__main__":
    main()
