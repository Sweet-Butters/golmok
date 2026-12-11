"""Run every query file through Relate's MCP server in --safe mode, the way an agent would.

    python scripts/check_mcp.py        # needs the relate CLI on PATH

Starts `relate serve --mcp stdio` with the args from .mcp.json (read-only, --safe), calls read_cypher for each
queries/*.cypher with its default parameters (queries/params.json), and prints row counts or the error.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from golmok.db import default_params, statement  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["golmok"]
    relate = shutil.which("relate")
    if not relate:
        raise SystemExit("relate CLI not on PATH")
    p = subprocess.Popen([relate] + cfg["args"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    bad = 0

    def call(i, method, params=None):
        msg = {"jsonrpc": "2.0", "id": i, "method": method, **({"params": params} if params is not None else {})}
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    try:
        call(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "golmok-check", "version": "1"}})
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        for i, q in enumerate(sorted((ROOT / "queries").glob("*.cypher")), 2):
            r = call(i, "tools/call", {"name": "read_cypher", "arguments": {
                "statement": statement(q.read_text(encoding="utf-8")), "parameters": default_params(q.name)}})
            text = r["result"]["content"][0]["text"]
            if r["result"].get("isError") or text.startswith("Error"):
                bad += 1
                print(f"FAIL {q.name}: {text[:300]}")
            else:
                data = json.loads(text)
                n = len(data.get("rows", data) if isinstance(data, dict) else data)
                print(f"ok   {q.name}: {n} rows")
    finally:
        p.kill()
        p.wait()
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
