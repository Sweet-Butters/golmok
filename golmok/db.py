"""Read-only access to the committed store."""
from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path

import relate

from .common import DB_PATH, QUERY_DIR, ROOT


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


@contextmanager
def open_read_only(path: Path = DB_PATH):
    p = resolve(path)
    if not p.exists():
        raise SystemExit(f"{path} not found. Run: python -m golmok build")
    conn = relate.connect(str(p), read_only=True)
    try:
        yield conn
    finally:
        conn.close()


def rows(conn, cypher: str, params: dict | None = None) -> list[dict]:
    return [dict(r) for r in conn.execute(cypher, params or {})]


def read_query(name: str) -> str:
    return (resolve(QUERY_DIR) / name).read_text(encoding="utf-8")


def statement(text: str) -> str:
    """The query file without its trailing semicolon (one statement per file)."""
    return text.strip().rstrip(";").strip()


def timed(conn, cypher: str) -> tuple[list[dict], float]:
    t0 = time.perf_counter()
    out = rows(conn, statement(cypher))
    return out, round((time.perf_counter() - t0) * 1000, 2)
