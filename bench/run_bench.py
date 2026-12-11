"""Run the 10 bench questions through Claude Code: without Golmok, with the Golmok MCP server, and "flat".

    python bench/run_bench.py [--only b01,b02] [--arms without,with,flat] [--workers 4]
    python bench/run_bench.py --set multihop --arms with,flat --runs 1 --model claude-opus-5-5

Needs the `claude` CLI (signed in) and the `relate` CLI on PATH. Writes bench/runs/<id>_<arm>.json
(answer text, MCP tool calls, timing). No web search, no file or shell tools in either arm:
- without: run in an empty folder, no MCP servers at all (--strict-mcp-config, no config);
- with:    run in the repo root with .mcp.json (golmok, read-only, --safe); CLAUDE.md -> AGENT_NOTES.md loads.
- flat:    the same records as plain files (data/source JSON plus one-line-per-record CSV, no precomputed
           distances, no graph) in a temp folder, with Read/Grep/Glob allowed and bench/flat_notes.md as CLAUDE.md.
           This tests whether the graph's joins matter when the agent has the same data.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "bench" / "runs"
DENY = ["Bash", "Read", "Glob", "Grep", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Agent", "Task"]
FLAT_TOOLS = ["Read", "Grep", "Glob"]


def make_flat_dir(d: Path) -> None:
    """The graph's input records as flat files: JSON as committed, plus CSV with one record per line."""
    import sys
    sys.path.insert(0, str(ROOT))
    from golmok.common import OUT_OF_COVERAGE_AREAS
    src = ROOT / "data" / "source"
    events = json.loads((src / "events.json").read_text(encoding="utf-8"))
    places = [p for p in json.loads((src / "places.json").read_text(encoding="utf-8"))
              if p["area"] not in OUT_OF_COVERAGE_AREAS]
    (d / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "places.json").write_text(json.dumps(places, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "courses.json").write_text((src / "courses.json").read_text(encoding="utf-8"), encoding="utf-8")
    flat = lambda srcs: " | ".join(f"{s['url']} (retrieved {s['retrievedOn']}; {', '.join(s['fields'])})"  # noqa: E731
                                   for s in srcs)
    with open(d / "events.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        cols = ["id", "nameKo", "kind", "startDate", "endDate", "schedule", "venueKo", "districtKo", "free", "lat",
                "lon", "officialUrl"]
        w.writerow(cols + ["sources"])
        for e in events:
            w.writerow([e[c] for c in cols] + [flat(e["sources"])])
    with open(d / "places.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        cols = ["id", "type", "area", "nameKo", "nameEn", "category", "addressKo", "lat", "lon", "licensedSince",
                "yearsInBusiness", "heritage"]
        w.writerow(cols + ["sources"])
        for p in places:
            w.writerow([", ".join(p[c]) if isinstance(p[c], list) else p[c] for c in cols] + [flat(p["sources"])])
    (d / "CLAUDE.md").write_text((ROOT / "bench" / "flat_notes.md").read_text(encoding="utf-8"), encoding="utf-8")


def prompt_for(q: dict, spec: dict) -> str:
    return f"Today is {spec['date']} (Friday). {q['questionEn']}\n\n{spec['answerFormat']}"


def run_one(q: dict, arm: str, spec: dict, empty_dir: str, flat_dir: str, out_file: Path | None = None,
            model_arg: str | None = None) -> dict:
    claude = shutil.which("claude")
    deny = [t for t in DENY if arm != "flat" or t not in FLAT_TOOLS]
    cmd = [claude, "-p", prompt_for(q, spec), "--output-format", "stream-json", "--verbose",
           "--strict-mcp-config", "--disallowedTools", *deny]
    if model_arg:
        cmd += ["--model", model_arg]
    if arm == "flat":
        cmd += ["--allowedTools", *FLAT_TOOLS]
        cwd = flat_dir
    elif arm == "with":
        cmd += ["--mcp-config", str(ROOT / ".mcp.json"),
                "--allowedTools", "mcp__golmok__get_schema", "mcp__golmok__read_cypher"]
        cwd = ROOT
    else:
        cwd = empty_dir
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=900)
    answer, calls, model, cost, turns = "", [], None, None, None
    for line in p.stdout.splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("type") == "assistant":
            model = rec["message"].get("model", model)
            for c in rec["message"].get("content", []):
                if c.get("type") == "tool_use" and c["name"].startswith("mcp__"):
                    inp = dict(c.get("input") or {})
                    calls.append({"tool": c["name"].split("__")[-1], "query": inp.get("statement") or inp.get("query")})
                elif c.get("type") == "tool_use" and c["name"] in FLAT_TOOLS:
                    inp = dict(c.get("input") or {})
                    arg = inp.get("pattern") or inp.get("file_path") or ""
                    arg = str(arg).replace(str(flat_dir), ".")
                    if str(Path.home()) in arg:  # e.g. Claude Code's own tool-results file; keep no local paths
                        arg = "<claude tool-results file: " + Path(arg).name + ">"
                    calls.append({"tool": c["name"], "query": arg})
        elif rec.get("type") == "result":
            answer = rec.get("result") or ""
            cost, turns = rec.get("total_cost_usd"), rec.get("num_turns")
    out = {"id": q["id"], "arm": arm, "question": q["questionEn"], "prompt": prompt_for(q, spec),
           "answerText": answer, "toolCalls": calls, "model": model, "numTurns": turns, "costUsd": cost,
           "seconds": round(time.time() - t0, 1), "exitCode": p.returncode,
           "ranAt": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    out_file = out_file or RUNS / f"{q['id']}_{arm}.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{q['id']} {arm}: exit {p.returncode}, {out['seconds']} s, {len(calls)} tool calls, ${cost}", flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--arms", default="without,with")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--set", default="main", choices=["main", "multihop"],
                    help="main: bench/questions.json -> bench/runs/<id>_<arm>.json; multihop: "
                         "bench/questions_multihop.json -> bench/runs/multihop/<id>_<arm>_r<k>.json")
    ap.add_argument("--runs", type=int, default=1, help="runs per question per arm (multihop set)")
    ap.add_argument("--first-run", type=int, default=1, help="number of the first run (multihop set)")
    ap.add_argument("--model", default=None, help="pass --model to claude (default: the CLI's default model)")
    a = ap.parse_args()
    qfile = "questions_multihop.json" if a.set == "multihop" else "questions.json"
    spec = json.loads((ROOT / "bench" / qfile).read_text(encoding="utf-8"))
    qs = [q for q in spec["questions"] if not a.only or q["id"] in a.only.split(",")]
    RUNS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="golmok-bench-empty-") as empty, \
            tempfile.TemporaryDirectory(prefix="golmok-bench-flat-") as flat:
        make_flat_dir(Path(flat))
        if a.set == "multihop":
            # interleave arms so both run at the same time under the same load
            jobs = [(q, arm, RUNS / "multihop" / f"{q['id']}_{arm}_r{k}.json")
                    for k in range(a.first_run, a.first_run + a.runs) for q in qs for arm in a.arms.split(",")]
        else:
            jobs = [(q, arm, None) for q in qs for arm in a.arms.split(",")]
        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(lambda j: run_one(j[0], j[1], spec, empty, flat, j[2], a.model), jobs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
