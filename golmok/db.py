"""Read-only access to the committed store (writes happen only in build and recheck)."""
from __future__ import annotations

import time
import sys
from contextlib import contextmanager
from pathlib import Path

import relate

from .common import DB_PATH, QUERY_DIR, ROOT


class StoreLocked(Exception):
    """A bounded lock wait expired; the caller can report a useful handoff message."""


def connect_with_retry(path: Path, *, read_only: bool, wait_s: float = 10.0):
    deadline = time.monotonic() + max(0, wait_s)
    delay = 0.05
    announced = False
    while True:
        try:
            return relate.connect(str(path), read_only=read_only)
        except Exception as e:
            if "storage locked" not in str(e).lower():
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise StoreLocked(
                    f"storage locked after waiting {wait_s:g}s. Relate allows one writer OR many readers. "
                    "Stop the persistent reader MCP before re-checking; close the verifier before restarting readers."
                ) from None
            if not announced:
                print(f"golmok: storage locked; retrying with backoff for up to {wait_s:g}s...", file=sys.stderr)
                announced = True
            time.sleep(min(delay, remaining))
            delay = min(delay * 2, 0.5)


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


@contextmanager
def open_read_only(path: Path = DB_PATH, wait_s: float = 10.0):
    p = resolve(path)
    if not p.exists():
        raise SystemExit(f"{path} not found. Run: python -m golmok build")
    conn = connect_with_retry(p, read_only=True, wait_s=wait_s)
    try:
        yield conn
    finally:
        conn.close()


def rows(conn, cypher: str, params: dict | None = None) -> list[dict]:
    return [dict(r) for r in conn.execute(cypher, params or {})]


def read_query(name: str) -> str:
    return (resolve(QUERY_DIR) / name).read_text(encoding="utf-8")


def default_params(name: str) -> dict:
    """Default Cypher parameters for a query file (queries/params.json), e.g. {"date": "2026-12-11"}."""
    import json
    table = json.loads((resolve(QUERY_DIR) / "params.json").read_text(encoding="utf-8"))
    return dict(table.get(Path(name).name, {}))


def statement(text: str) -> str:
    """The query file without its trailing semicolon (one statement per file)."""
    return text.strip().rstrip(";").strip()


def timed(conn, cypher: str, params: dict | None = None) -> tuple[list[dict], float]:
    t0 = time.perf_counter()
    out = rows(conn, statement(cypher), params)
    return out, round((time.perf_counter() - t0) * 1000, 2)
