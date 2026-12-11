"""Run the 10 bench questions through Claude Code twice: without Golmok and with the Golmok MCP server.

    python bench/run_bench.py [--only b01,b02] [--arms without,with] [--workers 4]

Needs the `claude` CLI (signed in) and the `relate` CLI on PATH. Writes bench/runs/<id>_<arm>.json
(answer text, MCP tool calls, timing). No web search, no file or shell tools in either arm:
- without: run in an empty folder, no MCP servers at all (--strict-mcp-config, no config);
- with:    run in the repo root with .mcp.json (golmok, read-only, --safe); CLAUDE.md -> AGENT_NOTES.md loads.
"""
from __future__ import annotations

import argparse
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


def prompt_for(q: dict, spec: dict) -> str:
    return f"Today is {spec['date']} (Friday). {q['questionEn']}\n\n{spec['answerFormat']}"


def run_one(q: dict, arm: str, spec: dict, empty_dir: str) -> dict:
    claude = shutil.which("claude")
    cmd = [claude, "-p", prompt_for(q, spec), "--output-format", "stream-json", "--verbose",
           "--strict-mcp-config", "--disallowedTools", *DENY]
    if arm == "with":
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
        elif rec.get("type") == "result":
            answer = rec.get("result") or ""
            cost, turns = rec.get("total_cost_usd"), rec.get("num_turns")
    out = {"id": q["id"], "arm": arm, "question": q["questionEn"], "prompt": prompt_for(q, spec),
           "answerText": answer, "toolCalls": calls, "model": model, "numTurns": turns, "costUsd": cost,
           "seconds": round(time.time() - t0, 1), "exitCode": p.returncode,
           "ranAt": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (RUNS / f"{q['id']}_{arm}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{q['id']} {arm}: exit {p.returncode}, {out['seconds']} s, {len(calls)} MCP calls", flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--arms", default="without,with")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    spec = json.loads((ROOT / "bench" / "questions.json").read_text(encoding="utf-8"))
    qs = [q for q in spec["questions"] if not a.only or q["id"] in a.only.split(",")]
    RUNS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="golmok-bench-empty-") as empty:
        jobs = [(q, arm) for q in qs for arm in a.arms.split(",")]
        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(lambda j: run_one(j[0], j[1], spec, empty), jobs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
