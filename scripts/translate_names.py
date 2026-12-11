"""Machine-translate Korean names to English with `claude -p` (one-off; the result is committed).

    python scripts/translate_names.py            # writes data/source/names_en.json
    python scripts/translate_names.py venuesKo venues places   # redo only these parts

Covers what has no official English name in the exported public data:
event titles, venue (building) names, and places without a public-sourced English name.
Places that have an English name from TourAPI / Visit Seoul keep it and are not sent.
Every name written here is marked "machine-translated" in the graph (`nameEnSource`).
Venue groups: rooms that share one coordinate in the event listing are one building;
the model is asked for the building name, using only the room strings it is given.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from golmok.common import OUT_OF_COVERAGE_AREAS, venue_key  # noqa: E402

OUT = ROOT / "data" / "source" / "names_en.json"
MODEL = os.environ.get("GOLMOK_TRANSLATE_MODEL", "haiku")

RULES = """You translate Korean place and event names for foreign visitors to Seoul.
Rules:
- Use the official English name only when you are sure of it (e.g. 서울시립미술관 -> Seoul Museum of Art,
  세종문화회관 -> Sejong Center for the Performing Arts, 예술의전당 -> Seoul Arts Center).
- Otherwise translate the meaning of common nouns and romanize proper nouns (Revised Romanization, natural
  spacing, e.g. 청송옥 -> Cheongsongok, 오장동흥남집 -> Ojangdong Heungnamjip).
- If a Korean word is a transliteration of an English or other foreign word, write that word
  (커피 브라운 -> Coffee Brown, 그랜드 키친 -> Grand Kitchen, 미네르바 -> Minerva, 우동 -> Udon).
- Drop corporate prefixes such as 주식회사 / (주). Keep it short. Do not add facts that are not in the Korean.
- Answer with one JSON object only, mapping each id to its English string. No prose, no code fence."""


def ask(task: str, items: dict) -> dict:
    prompt = f"{RULES}\n\n{task}\n\nInput (id -> Korean):\n{json.dumps(items, ensure_ascii=False, indent=0)}"
    p = subprocess.run([shutil.which("claude"), "-p", "--model", MODEL, "--output-format", "json",
                        "--strict-mcp-config", "--disallowedTools", "Bash", "Read", "Write", "Edit", "WebFetch",
                        "WebSearch", "Glob", "Grep", "Agent", "Task"],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=900)
    res = json.loads(p.stdout)
    text = res["result"].strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    out = json.loads(text[text.index("{"): text.rindex("}") + 1])
    print(f"{task[:40]}: {len(out)}/{len(items)} names, ${res.get('total_cost_usd', 0):.3f}", flush=True)
    return out


def chunks(d: dict, n: int):
    keys = list(d)
    for i in range(0, len(keys), n):
        yield {k: d[k] for k in keys[i:i + n]}


def main() -> int:
    events = json.loads((ROOT / "data/source/events.json").read_text(encoding="utf-8"))
    places = json.loads((ROOT / "data/source/places.json").read_text(encoding="utf-8"))
    rooms: dict[str, set] = {}
    for e in events:
        rooms.setdefault(venue_key(e), set()).add(e["venueKo"])
    venue_in = {k: " | ".join(sorted(v)) for k, v in rooms.items()}
    event_in = {e["id"]: e["nameKo"] for e in events}
    place_in = {p["id"]: p["nameKo"] for p in places
                if not p["nameEn"] and p["nameKo"] and p["area"] not in OUT_OF_COVERAGE_AREAS}
    out = {"model": f"claude -p --model {MODEL}", "note": "machine-translated; see scripts/translate_names.py",
           "venues": {}, "venuesKo": {}, "events": {}, "places": {}}
    only = set(sys.argv[1:])
    if only and OUT.exists():
        prev = json.loads(OUT.read_text(encoding="utf-8"))
        for k in ("venuesKo", "venues", "events", "places"):
            if k not in only:
                out[k] = prev[k]
    for part in chunks(venue_in, 80) if not only or "venuesKo" in only else []:
        out["venuesKo"].update(ask(
            "Each value lists the room or spot strings that the Seoul event listing gives for ONE building "
            "(separated by ' | '). Return the Korean name of the building or site itself, taken from those "
            "strings (drop floors, rooms, halls, addresses), e.g. 'DDP 뮤지엄 전시 1관 | 동대문디자인플라자 디자인랩1층 "
            "DDP쇼룸' -> '동대문디자인플라자(DDP)'. If the strings name no building, return the first string. "
            "IMPORTANT: this step does not translate. Every value you return must be in Korean, as written in "
            "the input.", part))
    for part in chunks(out["venuesKo"], 80) if not only or "venues" in only else []:
        out["venues"].update(ask("Translate each building or site name to English.", part))
    for part in chunks(event_in, 70) if not only or "events" in only else []:
        out["events"].update(ask("Translate each event title to English. Keep bracketed organiser tags "
                                 "translated in brackets, e.g. '[서울시립미술관 서소문본관] 린 허쉬만 리슨: 나의 [나]들' -> "
                                 "'[SeMA Seosomun] Lynn Hershman Leeson: My [I]s'.", part))
    for part in chunks(place_in, 80) if not only or "places" in only else []:
        out["places"].update(ask("Translate each restaurant or attraction name to English. Restaurant names "
                                 "are proper names: romanize them; you may add nothing else.", part))
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    missing = [k for k in venue_in if k not in out["venues"]] + [k for k in event_in if k not in out["events"]] + \
              [k for k in place_in if k not in out["places"]]
    print("missing:", missing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
