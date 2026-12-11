"""Read-only access to the committed store (writes happen only in build and recheck)."""
from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path

import relate

from .common import DB_PATH, QUERY_DIR, ROOT


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


@contextmanager
def open_read_only(path: Path = DB_PATH, wait_s: float = 10.0):
    p = resolve(path)
    if not p.exists():
        raise SystemExit(f"{path} not found. Run: python -m golmok build")
    # Relate's single-file store is one writer OR many readers. While `recheck` commits a receipt (a few ms) the
    # store is locked; wait a little instead of failing.
    deadline = time.monotonic() + wait_s
    while True:
        try:
            conn = relate.connect(str(p), read_only=True)
            break
        except Exception as e:
            if "storage locked" not in str(e).lower() or time.monotonic() >= deadline:
                raise
            time.sleep(0.2)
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
