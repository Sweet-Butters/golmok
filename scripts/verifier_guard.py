"""PreToolUse hook for the verifier agent: let write_cypher only CREATE re-check receipts.

Wired in scripts/verifier_settings.json (passed to `claude -p --settings`). Claude Code sends the tool call as JSON on
stdin; exit 2 blocks the call and the reason on stderr goes back to the agent. Standard library only.

Allowed: MATCH the fact and its Source, then CREATE (:Verification {...}) with (v)-[:VERIFIES]->(fact) and
(v)-[:USED_SOURCE {url}]->(source). Refused: SET, DELETE, DETACH, REMOVE, MERGE, DROP, FOREACH, CALL, LOAD CSV,
CREATE of any other label or relationship type, CREATE INDEX/CONSTRAINT, and new nodes without a label.

This is the agent-side guard. Relate's --safe does not refuse SET or DELETE (measured on relate 1.6.0), so the
store-side proof is `python -m golmok facts-check --against HEAD`: the fact fingerprint must not change.
"""
from __future__ import annotations

import json
import re
import sys

ALLOWED_LABELS = {"Verification"}
ALLOWED_TYPES = {"VERIFIES", "USED_SOURCE"}
FORBIDDEN = re.compile(r"\b(SET|DELETE|DETACH|REMOVE|MERGE|DROP|FOREACH|CALL|LOAD\s+CSV|ALTER|RENAME|GRANT|DENY)\b",
                       re.I)
CLAUSE = re.compile(r"\b(OPTIONAL\s+MATCH|MATCH|WITH|RETURN|UNWIND|CREATE|WHERE|ORDER\s+BY|LIMIT)\b", re.I)


def _strip(stmt: str) -> str:
    s = re.sub(r"//[^\n]*|/\*.*?\*/", " ", stmt, flags=re.S)
    return re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "''", s)


def check(stmt: str) -> str | None:
    """None when the statement only creates receipts, else the reason it is refused."""
    code = _strip(stmt)
    m = FORBIDDEN.search(code)
    if m:
        return f"{m.group(1).upper()} is not allowed: the verifier may only CREATE Verification receipts"
    if re.search(r"\bCREATE\s+(OR\s+REPLACE\s+)?(INDEX|CONSTRAINT|VECTOR|FULLTEXT|DATABASE|ALIAS)\b", code, re.I):
        return "schema statements are not allowed"
    if not re.search(r"\bCREATE\b", code, re.I):
        return "write_cypher here is only for CREATE of Verification receipts; use read_cypher to read"
    parts = CLAUSE.split(code)
    for i in range(1, len(parts) - 1, 2):
        if parts[i].upper() != "CREATE":
            continue
        seg = parts[i + 1]
        bad = {x for grp in re.findall(r"\(\s*\w*\s*((?::\s*`?\w+`?\s*)+)", seg)
               for x in re.findall(r"`?(\w+)`?", grp)} - ALLOWED_LABELS
        if bad:
            return f"CREATE of label(s) {sorted(bad)} is not allowed; only :Verification"
        bad_t = {t for t in re.findall(r"\[\s*\w*\s*:\s*`?(\w+)`?", seg)} - ALLOWED_TYPES
        if bad_t:
            return f"CREATE of relationship type(s) {sorted(bad_t)} is not allowed; only VERIFIES, USED_SOURCE"
        if re.search(r"\(\s*\w*\s*\{", seg):
            return "a new node in CREATE must carry the :Verification label"
    return None


def main() -> int:
    try:
        call = json.load(sys.stdin)
    except Exception:
        print("verifier_guard: could not read the tool call", file=sys.stderr)
        return 2
    stmt = (call.get("tool_input") or {}).get("statement") or ""
    reason = check(stmt)
    if reason:
        print(f"verifier_guard refused this write: {reason}. See VERIFIER_NOTES.md.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
