"""Replay 100 AI-run composite scenarios; no paid model calls or store writes.

generate: deterministic illustrative traits and agent-written English questions.
run: fresh `python -m golmok ask ... --json` process per persona, then read-only
Tonight-by-area on the separate scale store. Raw evidence stays outside Git.
See docs/personas_100.md for definitions and limitations.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SEED = 20261212014
LABEL = "AI-RUN SIMULATION; anonymized composite; not a real user or measured visitor data"
CSV = ROOT / "docs/personas_100.csv"
COUNT = 100

# Agent-authored intent clauses, fixed before observing answers. Region, stay,
# language, date, budget and walking tolerance are independently shuffled below.
# A/B/C refer to the source-grounded motifs documented in personas_100.md.
CASES = [
    ("Euljiro", "exhibition", "A", "see an exhibition after the gallery meetup"),
    ("Hongdae", "music", "B", "hear some live music near where I am staying"),
    ("DDP", "festival", "B", "see a light festival after looking around the night market"),
    ("Myeongdong", "food", "C", "find an evening event followed by a long-running local restaurant"),
    ("Sinchon", "traditional", "A", "hear traditional Korean music after a local walk"),
    ("Namdaemun", "family", "A", "find a family-friendly evening event and dinner afterwards"),
    ("Gangnam", "exhibition", "C", "visit an exhibition without having to navigate a Korean booking page"),
    ("Seongsu", "festival", "B", "join a festival rather than spend another evening in my hotel"),
    ("Itaewon", "music", "C", "listen to a concert and then eat at an old local place"),
    ("Jamsil", "family", "B", "take my family to an evening event before dinner"),
    ("Euljiro", "festival", "B", "see a festival and follow it with a local meal"),
    ("Myeongdong", "exhibition", "A", "visit an evening exhibition like the gallery outing I enjoyed"),
    ("Hongdae", "food", "C", "combine an evening event with dinner at a long-running restaurant"),
    ("DDP", "food", "C", "see the lights and find an old restaurant close to the event"),
    ("Namdaemun", "traditional", "A", "try a traditional Korean performance after a neighbourhood walk"),
    ("Sinchon", "family", "A", "find an evening activity suitable for my family"),
    ("Seongsu", "music", "B", "hear an evening concert before trying a local restaurant"),
    ("Gangnam", "festival", "B", "go to a festival that I can understand with English guidance"),
    ("Jamsil", "exhibition", "A", "see an exhibition and then eat somewhere with a long history"),
    ("Itaewon", "food", "C", "get an evening-event suggestion with a nearby old restaurant"),
    ("Euljiro", "music", "A", "listen to live music after spending the afternoon walking"),
    ("Myeongdong", "family", "C", "plan a family-friendly evening without guessing from Korean listings"),
    ("Namdaemun", "food", "C", "find a night event and an established local place for dinner"),
    ("Hongdae", "exhibition", "A", "see a small exhibition after meeting other travellers"),
    ("Sinchon", "festival", "B", "find a festival to visit with people from the meetup"),
    ("DDP", "traditional", "A", "see a traditional performance before dinner"),
    ("Gangnam", "food", "C", "pair an evening event with an old restaurant instead of a chain"),
    ("Seongsu", "family", "B", "find something family-friendly to do in the evening"),
    ("Itaewon", "exhibition", "A", "continue my gallery day with an evening exhibition"),
    ("Jamsil", "music", "C", "find a concert whose listing I can check from official sources"),
    ("Euljiro", "traditional", "A", "hear traditional Korean music and have dinner nearby"),
    ("Myeongdong", "festival", "B", "visit a festival after shopping and eat locally afterwards"),
    ("Namdaemun", "exhibition", "A", "see an exhibition after an afternoon exploring on foot"),
    ("Sinchon", "food", "C", "find an evening event with an old local restaurant close by"),
    ("Hongdae", "family", "B", "choose an evening event that is suitable for my family"),
    ("DDP", "music", "B", "hear live music after visiting the market"),
    ("Gangnam", "traditional", "A", "try a traditional Korean performance with source links I can inspect"),
    ("Seongsu", "exhibition", "A", "see an evening exhibition after our art meetup"),
    ("Itaewon", "festival", "B", "find a festival and a long-running place to eat afterwards"),
    ("Jamsil", "food", "C", "find a sourced evening event and an old local dinner spot"),
    ("Euljiro", "family", "C", "find a family-friendly event without relying on Korean-only descriptions"),
    ("Myeongdong", "music", "B", "listen to music before a meal at a long-running restaurant"),
    ("Namdaemun", "festival", "B", "see a festival with the travellers I met on a local walk"),
    ("Sinchon", "exhibition", "A", "visit an evening exhibition and compare its official listing"),
    ("Hongdae", "traditional", "A", "hear traditional Korean music rather than choose from unfamiliar listings"),
    ("DDP", "family", "B", "find a family-friendly evening around the light displays"),
    ("Gangnam", "music", "C", "hear a concert and check its details without guessing the Korean"),
    ("Seongsu", "food", "C", "combine an evening event with a meal at an established local restaurant"),
    ("Itaewon", "traditional", "A", "experience traditional music after joining a cultural walk"),
    ("Jamsil", "festival", "B", "go to a festival and then eat near the event"),
    ("Euljiro", "food", "C", "find a sourced night event and somewhere established to eat afterwards"),
    ("Hongdae", "festival", "B", "visit a festival after chatting with other visitors at a street booth"),
    ("DDP", "exhibition", "A", "add an evening exhibition to my day of exploring galleries"),
    ("Myeongdong", "traditional", "A", "hear traditional music before trying a local dinner spot"),
    ("Sinchon", "music", "B", "find live music for an evening out with meetup friends"),
    ("Namdaemun", "festival", "B", "take a break from sightseeing at a festival before dinner"),
    ("Gangnam", "family", "C", "find a family-friendly night activity with a listing I can understand"),
    ("Seongsu", "traditional", "A", "follow a cultural walk with traditional Korean music"),
    ("Itaewon", "food", "C", "choose a night event and a nearby restaurant with a long licence history"),
    ("Jamsil", "exhibition", "A", "visit an exhibition in the evening and eat nearby afterwards"),
    ("Euljiro", "exhibition", "A", "continue an art outing with an exhibition that runs in the evening"),
    ("Myeongdong", "food", "C", "find a free evening activity before dinner at an old local restaurant"),
    ("Hongdae", "traditional", "A", "experience traditional music after my neighbourhood walk"),
    ("DDP", "festival", "B", "go to a light festival with travellers I met at an event"),
    ("Namdaemun", "music", "B", "listen to an evening concert then walk to a local restaurant"),
    ("Sinchon", "exhibition", "A", "find an exhibition for an evening after meeting other art visitors"),
    ("Seongsu", "food", "C", "plan a free evening event with dinner close by"),
    ("Gangnam", "music", "C", "choose a concert from source links rather than guess at Korean listings"),
    ("Jamsil", "family", "B", "plan a family evening at an event before eating together"),
    ("Itaewon", "festival", "B", "visit a festival instead of relying on familiar tourist stops"),
    ("Euljiro", "family", "C", "find an evening outing suitable for my family with official details"),
    ("Myeongdong", "exhibition", "A", "see an exhibition after finishing a cultural walk"),
    ("Namdaemun", "food", "C", "pair a sourced night activity with a meal at a long-running place"),
    ("Hongdae", "music", "B", "hear live music in the neighbourhood where I am spending the evening"),
    ("Sinchon", "traditional", "A", "try a traditional music event after an afternoon walking tour"),
    ("DDP", "family", "B", "take my family to an evening event near the light displays"),
    ("Gangnam", "festival", "B", "find a festival worth visiting with my meetup friends"),
    ("Seongsu", "exhibition", "A", "carry on my gallery day at an exhibition open in the evening"),
    ("Itaewon", "traditional", "A", "learn about traditional Korean music through an evening performance"),
    ("Jamsil", "food", "C", "find a night event with a local dinner option whose source I can check"),
    ("Euljiro", "festival", "B", "see a festival before sharing dinner with other travellers"),
    ("Myeongdong", "music", "C", "find a concert without having to interpret a booking page myself"),
    ("Namdaemun", "exhibition", "A", "visit an exhibition after spending the afternoon sightseeing"),
    ("Sinchon", "family", "C", "choose a family-friendly night event from traceable official listings"),
    ("Hongdae", "food", "C", "find an event and an old restaurant for an evening with community friends"),
    ("DDP", "traditional", "A", "enjoy traditional Korean music and then have dinner close by"),
    ("Gangnam", "exhibition", "A", "follow the museum meetup with another exhibition in the evening"),
    ("Seongsu", "music", "B", "hear a concert and walk to an established restaurant afterwards"),
    ("Itaewon", "family", "B", "find an evening cultural event that would suit my family"),
    ("Jamsil", "festival", "B", "join a festival with visitors from the travel community"),
    ("Euljiro", "traditional", "A", "hear traditional music after exploring the neighbourhood on foot"),
    ("Myeongdong", "family", "C", "find an evening event and dinner plan suitable for my family"),
    ("Namdaemun", "traditional", "A", "finish my cultural sightseeing with a traditional performance"),
    ("Sinchon", "food", "C", "find a sourced event for tonight and an established restaurant nearby"),
    ("Hongdae", "exhibition", "A", "see an exhibition with the art visitors I met earlier"),
    ("DDP", "music", "B", "listen to an evening concert before eating in a nearby alley"),
    ("Gangnam", "food", "C", "find a free night event followed by dinner at an older local restaurant"),
    ("Seongsu", "family", "B", "find a cultural evening activity to share with my family"),
    ("Itaewon", "exhibition", "A", "see an exhibition with clear sources after a museum outing"),
    ("Jamsil", "traditional", "A", "try a traditional music performance and a local meal afterwards"),
]
POINTS = {  # WGS84 station reference points, event radius 2 km, as in docs/scale.md.
    "Hongdae": (37.5572, 126.9245), "Itaewon": (37.5345, 126.9946),
    "Seongsu": (37.5446, 127.0557), "Jamsil": (37.5133, 127.1001),
    "Gangnam": (37.4979, 127.0276), "Euljiro": (37.5660, 126.9910),
    "Myeongdong": (37.5609, 126.9863), "Namdaemun": (37.5592, 126.9772),
    "Sinchon": (37.5551, 126.9368), "DDP": (37.5665, 127.0092),
}
KINDS = {"exhibition": {"exhibition"}, "festival": {"festival"},
         "music": {"concert", "classical concert", "Korean traditional music", "musical / opera"},
         "traditional": {"Korean traditional music"}}


def generate():
    rng = random.Random(SEED)
    def balanced(values):
        result = (values * (COUNT // len(values) + 1))[:COUNT]
        rng.shuffle(result)
        return result
    regions = balanced(["Europe", "North America", "Asia-Pacific", "Latin America"])
    stays = balanced(["short stay: 4 days", "short stay: 1 week", "extended visit: 3 weeks", "resident: 6 months", "resident: 2 years"])
    korean = balanced(["none", "beginner", "intermediate"])
    budgets = balanced([15000, 25000, 40000])
    walks = balanced([5, 10, 15])
    dates = balanced(["2026-12-11", "2026-12-12", "2026-12-13", "2026-12-16", "2026-12-18", "2026-12-19", "2026-12-24", "2026-12-26", "2027-01-02", "2027-01-08"])
    result = []
    for i, (area, interest, motif, intent) in enumerate(CASES):
        day = dt.date.fromisoformat(dates[i])
        # Budget is a planning preference, not a claim about restaurant prices.
        q = (f"On {dates[i]}, can I {intent} near {area}, with a free event after 6 pm "
             f"and a restaurant licensed at least 30 years ago within {walks[i]} minutes on foot, "
             "with official source links?")
        result.append(dict(persona_id=f"P{i+1:03d}", evidence_label=LABEL, seed=SEED,
                           grounding_motif=motif, origin_region_illustrative=regions[i],
                           stay_illustrative=stays[i], korean_comfort_illustrative=korean[i],
                           english_comfort_illustrative="comfortable reading an English answer",
                           meal_budget_krw_illustrative=budgets[i], interest=interest, area=area,
                           demo_restaurant_area_covered="yes" if area in {"Euljiro", "Myeongdong", "Namdaemun", "Sinchon", "Hongdae"} else "no",
                           date=dates[i], weekday=day.strftime("%A"), walk_tolerance_min=walks[i], question=q))
    return result


def write_csv(records):
    fields = list(dict.fromkeys(key for r in records for key in r))
    with CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(records)


def kind_fits(persona, answer):
    # Family suitability has no public-source field. Food means event+dinner,
    # not a requirement for a particular cuisine, menu or price.
    if persona["interest"] == "family":
        return False
    return persona["interest"] == "food" or answer["kind"] in KINDS.get(persona["interest"], set())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(args):
    from golmok.db import open_read_only, rows
    # The exact scale query used by docs/scale.md. It returns at most 5 nearby
    # events, each with its nearest qualifying restaurant; no semantic ranking.
    from scripts.build_scale_store import TONIGHT_NEAR
    main = Path(args.main).resolve()
    scale = Path(args.scale).resolve()
    evidence = Path(args.evidence).resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    python = main / ".venv/Scripts/python.exe" if os.name == "nt" else main / ".venv/bin/python"
    demo = main / "data/golmok.rl"
    # -P selects this worktree's pinned module with PYTHONPATH; a local hardlink
    # makes the unmodified CLI open the main tree's actual database bytes.
    work_db = ROOT / "data/golmok.rl"
    if work_db.resolve() != demo.resolve() and not os.path.samefile(work_db, demo):
        if sha(work_db) != sha(demo):
            raise RuntimeError("Main and worktree demo stores differ; inspect before selecting one")
        work_db.unlink()
        os.link(demo, work_db)
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONSAFEPATH": "1",
           "GOLMOK_MODEL_CACHE": str(main / ".cache/fastembed"),
           "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    meta = dict(label=LABEL, seed=SEED, code_commit=commit, python=str(python),
                started_at=dt.datetime.now(dt.timezone.utc).isoformat(),
                harness_sha256=sha(Path(__file__)), workers=args.workers,
                demo_sha256=sha(demo), scale_sha256=sha(scale), scale_query="scripts/build_scale_store.py:TONIGHT_NEAR",
                scale_query_sha256=hashlib.sha256(TONIGHT_NEAR.encode()).hexdigest(), radius_m=2000)
    records = generate()
    assert len(records) == COUNT and len({p["question"] for p in records}) == COUNT
    with (ROOT / "docs/personas_100_sources.csv").open(encoding="utf-8", newline="") as f:
        source_audit = {a["url"]: a for a in csv.DictReader(f)}

    def ask_one(p):
        argv = [str(python), "-m", "golmok", "ask", p["question"], "--date", p["date"], "--json"]
        t0 = time.perf_counter()
        proc = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        seconds = round(time.perf_counter() - t0, 3)
        if proc.returncode:
            raise RuntimeError(f"{p['persona_id']}: CLI failed ({proc.returncode}): {proc.stderr[-1200:]}")
        res = json.loads(proc.stdout)
        if "semantic_fallback" not in res:
            raise RuntimeError("Expected c12 JSON contract (fallback options and semantic_fallback) is missing")
        raw = dict(persona=p, argv=argv, result=res, seconds=seconds, stderr=proc.stderr)
        (evidence / f"{p['persona_id']}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        return raw

    batch_start = time.perf_counter()
    cli_results = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(ask_one, p): p["persona_id"] for p in records}
        for future in as_completed(pending):
            pid = pending[future]
            cli_results[pid] = future.result()
            print(f"CLI {len(cli_results)}/{COUNT}: {pid} {cli_results[pid]['seconds']}s", flush=True)
    meta["parallel_cli_wall_seconds"] = round(time.perf_counter() - batch_start, 3)
    # Scale queries stay in the coordinator process and reuse exactly one reader.
    with open_read_only(path=scale) as conn:
        for p in records:
            raw = cli_results[p["persona_id"]]
            res, seconds = raw["result"], raw["seconds"]
            # Area support reported by check_area is event-level; do not mistake
            # it for proof that the selected restaurant itself is in that area.
            area_answers = [a for a in res["answers"] if p["area"] in a.get("areas", [])]
            core = [a for a in area_answers if a["walkMin"] <= p["walk_tolerance_min"]]
            strict = [a for a in core if kind_fits(p, a)]
            options = res["fallback"]
            assert all(o.get("rule_broken") and o.get("option") for o in options)
            if strict:
                reason = "none"
            elif not area_answers:
                reason = "no displayed Tonight pair in requested demo area"
            elif not core:
                reason = "displayed pair exceeds persona walking tolerance"
            elif p["interest"] == "family":
                reason = "family suitability unknown in public-source fields"
            else:
                reason = "displayed event kind does not match requested interest"
            lat, lon = POINTS[p["area"]]
            t0 = time.perf_counter()
            scale_rows = rows(conn, TONIGHT_NEAR, {"date": p["date"], "lat": lat, "lon": lon, "radius": 2000})
            scale_ms = round((time.perf_counter() - t0) * 1000, 3)
            scale_fit = [a for a in scale_rows if a["walkMin"] <= p["walk_tolerance_min"] and kind_fits(p, a)]
            shown = res["answers"] + res["semantic_fallback"] + options
            sources = sorted({a[k] for a in shown for k in ("eventSource", "placeSource") if a.get(k)})
            # Accessibility audit is separately dated; an HTTP error gives no
            # evidence of the source document's language.
            ko_sources = sum(source_audit.get(u, {}).get("language") == "ko" for u in sources)
            unknown_sources = len(sources) - ko_sources
            p.update(demo_cli_answers=len(res["answers"]), demo_area_core_answer="yes" if core else "no",
                     demo_strict_answer="yes" if strict else "no", labelled_option="yes" if options else "no",
                     demo_strict_or_labelled="yes" if strict or options else "no",
                     area_warning="yes" if res.get("area_requested") and not res.get("area_matched") else "no",
                     area_requested=res.get("area_requested", ""), seconds=seconds,
                     strict_event_ids=" | ".join(a["eventId"] for a in strict),
                     option_types=" | ".join(o["option"] for o in options),
                     option_rule_breaks=" | ".join(o["rule_broken"] for o in options),
                     failure_reason=reason, sources_cited=" | ".join(sources), source_count=len(sources),
                     korean_only_source_count=ko_sources, unknown_language_source_count=unknown_sources,
                     source_language_status=f"{ko_sources} Korean-only; {unknown_sources} inaccessible or unclassified",
                     source_access_note=" | ".join(f"{source_audit.get(u, {}).get('http_status', 'not checked')}: {u}" for u in sources),
                     meal_price_known="no", restaurant_hours_known="no", booking_requirements_known="no",
                     seoul_tonight_answer="yes" if scale_rows else "no", seoul_tonight_rows=len(scale_rows),
                     seoul_interest_walk_match="yes" if scale_fit else "no", seoul_query_ms=scale_ms,
                     seoul_event_ids=" | ".join(a["eventId"] for a in scale_rows),
                     seoul_sources_cited=" | ".join(sorted({a[k] for a in scale_rows for k in ("eventSource", "placeSource")})),
                     run_code_commit=commit)
            raw.update(persona=p, scale_rows=scale_rows)
            (evidence / f"{p['persona_id']}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            write_csv(records[:int(p["persona_id"][1:])])
            print(f"{p['persona_id']}: strict={p['demo_strict_answer']} options={p['labelled_option']} scale={p['seoul_tonight_answer']} {seconds}s", flush=True)
    meta.update(finished_at=dt.datetime.now(dt.timezone.utc).isoformat(),
                demo_unchanged=meta["demo_sha256"] == sha(demo), scale_unchanged=meta["scale_sha256"] == sha(scale))
    assert meta["demo_unchanged"] and meta["scale_unchanged"], "A store changed during evaluation"
    (evidence / "manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["generate", "run"])
    ap.add_argument("--main")
    ap.add_argument("--scale")
    ap.add_argument("--evidence")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    if args.action == "generate":
        write_csv(generate())
        print(f"Generated {COUNT} labelled composite personas; seed {SEED}")
    else:
        if not all([args.main, args.scale, args.evidence]):
            ap.error("run requires --main, --scale and --evidence (outside Git)")
        if not 1 <= args.workers <= 12:
            ap.error("--workers must be between 1 and 12")
        run(args)
