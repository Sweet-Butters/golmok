"""Model-free MCP reader -> verifier -> reader handoff, on a disposable store copy only."""
from __future__ import annotations

import json
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from golmok.recheck import Fetched, StoreLocked, fact_fingerprint, make_record, open_writer, write_verification


@contextmanager
def reader_mcp(path):
    cli = shutil.which("relate")
    if not cli:
        raise SystemExit("relate CLI not on PATH")
    p = subprocess.Popen([cli, "serve", "--mcp", "stdio", "--database", str(path), "--read-only", "--safe"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, encoding="utf-8")
    replies = queue.Queue()
    def receive():
        for line in p.stdout:
            replies.put(line)
    thread = threading.Thread(target=receive, daemon=True)
    thread.start()
    serial = 0
    def call(method, params):
        nonlocal serial
        serial += 1
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": serial, "method": method, "params": params}) + "\n")
        p.stdin.flush()
        response = json.loads(replies.get(timeout=15))
        if "error" in response:
            raise RuntimeError(response["error"])
        return response["result"]
    try:
        call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                            "clientInfo": {"name": "golmok-handoff", "version": "1"}})
        p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        p.stdin.flush()
        yield call
    finally:
        p.terminate()
        p.wait(timeout=10)
        thread.join(timeout=2)
        p.stdin.close()
        p.stdout.close()


def receipt_count(call):
    result = call("tools/call", {"name": "read_cypher", "arguments": {
        "statement": "MATCH (v:Verification) RETURN count(v) AS n LIMIT 1"}})
    assert not result.get("isError"), result
    data = json.loads(result["content"][0]["text"])
    return (data["rows"] if isinstance(data, dict) else data)[0]["n"]


def main():
    with tempfile.TemporaryDirectory(prefix="golmok-handoff-") as folder:
        path = Path(folder) / "copy.rl"
        shutil.copyfile(ROOT / "data/golmok.rl", path)
        with reader_mcp(path) as call:
            before_count = receipt_count(call)
            assert "write_cypher" not in [t["name"] for t in call("tools/list", {})["tools"]]
            try:
                writer = open_writer(path, wait_s=0.1)
            except StoreLocked:
                pass
            else:
                writer.close()
                raise AssertionError("Persistent reader should block writer")
        writer = open_writer(path, wait_s=2)
        try:
            before = fact_fingerprint(writer)
            fact = {"id": "seoul-159756", "sourceId": "s_5b784e0d"}
            # Synthetic receipt in the disposable copy: no network or claims of a new official check.
            write_verification(writer, make_record(fact, Fetched("https://example.org/offline-handoff", 200),
                                                  "confirmed", "synthetic handoff check", checker="test"))
            assert fact_fingerprint(writer) == before
        finally:
            writer.close()
        with reader_mcp(path) as call:
            after_count = receipt_count(call)
            assert after_count == before_count + 1
        print(json.dumps({"persistentReaderBlocksWriter": True, "readerRestartSeesReceipt": True,
                          "factsUnchanged": True, "receiptDelta": after_count - before_count,
                          "scope": "disposable copy; synthetic receipt; no LLM or network"}))


if __name__ == "__main__":
    main()
