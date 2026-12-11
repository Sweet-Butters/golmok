"""Replay saved session evidence without a model, network fetch, or published-store writes."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import relate
from golmok.db import rows
from golmok.recheck import fact_fingerprint


def calls(filename, tool):
    session = json.loads((ROOT / "web/public/data" / filename).read_text(encoding="utf-8"))
    return [s["input"] for s in session["steps"] if s["role"] == "tool_call" and s["tool"] == tool]


def reader():
    call = calls("mcp_session.json", "read_cypher")[-1]
    conn = relate.connect(str(ROOT / "data/golmok.rl"), read_only=True)
    try:
        count = rows(conn, "MATCH (v:Verification) RETURN count(v) AS n")[0]["n"]
        result = rows(conn, call["query"], call["parameters"])
    finally:
        conn.close()
    destinations = sorted({(r["t.id"], r["totalMin"]) for r in result})
    assert count == 8, f"Expected the recorded eight-receipt snapshot, got {count}"
    assert destinations == [("seoul-159958", 12), ("seoul-159960", 28)], destinations
    return {"rows": len(result), "receipts": count, "destinationsAndMinutes": destinations,
            "scope": "Current snapshot only; recorded lookup is unordered, not multi-receipt policy evidence"}


def guard():
    writes = calls("verify_session.json", "write_cypher")
    assert len(writes) == 3
    exits = []
    for call in [*writes, {"query": "MATCH (e:Event) SET e.name = $name", "parameters": {"name": "forbidden"}}]:
        check = subprocess.run([sys.executable, str(ROOT / "scripts/verifier_guard.py")],
                               input=json.dumps({"tool_name": "mcp__golmok_verifier__write_cypher",
                                                 "tool_input": {"statement": call["query"],
                                                                "parameters": call["parameters"]}}),
                               capture_output=True, text=True, timeout=30)
        exits.append(check.returncode)
    assert exits == [0, 0, 0, 2], exits
    with tempfile.TemporaryDirectory(prefix="golmok-session-replay-") as folder:
        path = Path(folder) / "copy.rl"
        shutil.copyfile(ROOT / "data/golmok.rl", path)
        conn = relate.connect(str(path))
        try:
            before = fact_fingerprint(conn)
            count_before = rows(conn, "MATCH (v:Verification) RETURN count(v) AS n")[0]["n"]
            for call in writes:
                conn.execute(call["query"], call["parameters"])
                conn.commit()
            count_after = rows(conn, "MATCH (v:Verification) RETURN count(v) AS n")[0]["n"]
            assert (count_before, count_after) == (8, 11)
            assert fact_fingerprint(conn) == before
            assert rows(conn, "MATCH (:Verification)-[r:VERIFIES|USED_SOURCE]->() RETURN count(r) AS n")[0]["n"] == 22
        finally:
            conn.close()
    return {"guardExitCodes": exits, "receiptsBefore": count_before, "receiptsAfter": count_after,
            "factsUnchanged": True, "scope": "Disposable copy; replay of saved statements, no new official checks"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=["reader", "guard"])
    args = parser.parse_args()
    print(json.dumps(reader() if args.check == "reader" else guard()))
