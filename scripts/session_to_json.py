"""Convert a `claude -p --output-format stream-json --verbose` log into web/public/data/mcp_session.json.

    python scripts/session_to_json.py <raw.jsonl> "<prompt>" [--out web/public/data/mcp_session.json]

Only the user prompt, tool calls, tool results and assistant text are kept (no system/init records,
so no local paths or account data end up in the file).
"""
import argparse
import json
import re
from pathlib import Path


def _input(inp):
    inp = dict(inp or {})
    if "statement" in inp:  # Relate's read_cypher argument; the web UI reads input.query
        inp["query"] = inp.pop("statement")
    return inp


def short(name: str) -> str:
    return name.split("__")[-1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("prompt")
    ap.add_argument("--out", default="web/public/data/mcp_session.json")
    ap.add_argument("--max-result-chars", type=int, default=4000)
    ap.add_argument("--server", default="relate serve --mcp stdio --database data/golmok.rl --read-only --safe")
    ap.add_argument("--keep-bash-prefix", default=None,
                    help="also keep Bash calls whose command starts with this (e.g. 'python -m golmok probe')")
    a = ap.parse_args()
    steps = [{"role": "user", "text": a.prompt}]
    model = None
    result = None
    keep: set[str] = set()  # only MCP tool calls (and allowed Bash calls); drop Claude Code's internal tools
    for line in Path(a.raw).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec.get("type") == "assistant":
            msg = rec["message"]
            model = msg.get("model", model)
            for c in msg.get("content", []):
                if c.get("type") == "text" and c["text"].strip():
                    steps.append({"role": "assistant", "text": c["text"]})
                elif c.get("type") == "tool_use" and c["name"].startswith("mcp__"):
                    keep.add(c["id"])
                    steps.append({"role": "tool_call", "tool": short(c["name"]), "input": _input(c["input"])})
                elif (c.get("type") == "tool_use" and c["name"] == "Bash" and a.keep_bash_prefix
                      and a.keep_bash_prefix in str(c["input"].get("command", ""))):
                    keep.add(c["id"])
                    # drop a leading "cd <local path> &&" so no local path ends up in the file
                    cmd = re.sub(r"^\s*cd\s+(\"[^\"]*\"|\S+)\s*&&\s*", "", c["input"]["command"])
                    steps.append({"role": "tool_call", "tool": "Bash", "input": {"command": cmd}})
        elif rec.get("type") == "user":
            for c in rec["message"].get("content", []):
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("tool_use_id") in keep:
                    content = c.get("content")
                    if isinstance(content, list):
                        content = "\n".join(x.get("text", "") for x in content if isinstance(x, dict))
                    text = str(content)
                    if len(text) > a.max_result_chars:
                        text = text[: a.max_result_chars] + f"... [truncated, {len(text)} chars]"
                    name = next((s["tool"] for s in reversed(steps) if s["role"] == "tool_call"), "")
                    step = {"role": "tool_result", "tool": name, "output": text}
                    if c.get("is_error"):
                        step["isError"] = True
                    steps.append(step)
        elif rec.get("type") == "result":
            result = rec
    out = {"contractVersion": 1, "client": "Claude Code", "model": model, "server": a.server, "steps": steps}
    if result:  # cost and time of the whole session, from Claude Code's own result record
        out["costUsd"] = round(result.get("total_cost_usd") or 0, 4)
        out["durationMs"] = result.get("duration_ms")
        out["numTurns"] = result.get("num_turns")
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(steps)} steps -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
