"""PreToolUse hook for the verifier agent: let write_cypher only CREATE re-check receipts.

Wired in scripts/verifier_settings.json (passed to `claude -p --settings`). Claude Code sends the tool call as JSON on
stdin; exit 2 blocks the call and the reason on stderr goes back to the agent. Standard library only.

Allowed: only the parameterized receipt statement documented in VERIFIER_NOTES.md. All values travel in
parameters. General Cypher is deliberately refused: a keyword blacklist is not a write authorization boundary.

This is the agent-side guard. Relate's --safe does not refuse SET or DELETE (measured on relate 1.6.0), so the
store-side proof is `python -m golmok facts-check --against HEAD`: the fact fingerprint must not change.
"""
from __future__ import annotations

import json
import re
import sys
import datetime as dt
from urllib.parse import urlsplit

RECEIPT_STATEMENT = """
MATCH (f:Event {id: $factId})
MATCH (s:Source {id: $sourceId})
CREATE (v:Verification {id: $id, checkedAt: datetime($checkedAt), checkedOn: date(datetime($checkedAt)),
                        method: $method, httpStatus: $httpStatus, outcome: $outcome, checker: $checker,
                        note: $note, url: $url, fieldsChecked: $fieldsChecked})
CREATE (v)-[:VERIFIES]->(f), (v)-[:USED_SOURCE {url: $url}]->(s)
"""


def _canonical(stmt: str) -> str:
    # This template has no literals or quoted identifiers. Reject them before stripping comments, so a URL
    # containing // cannot conceal a subsequent SET/DELETE. All values belong in parameters.
    if any(c in stmt for c in "'\"`"):
        return ""
    s = re.sub(r"//[^\n]*|/\*.*?\*/", " ", stmt, flags=re.S)
    return re.sub(r"\s+", "", s.strip().removesuffix(";"))


def check(stmt: str) -> str | None:
    """None only for the fixed receipt template; never authorize general model-written Cypher."""
    if not isinstance(stmt, str) or _canonical(stmt) != _canonical(RECEIPT_STATEMENT):
        return "use exactly the parameterized receipt statement in VERIFIER_NOTES.md; other writes are not allowed"
    return None


def check_parameters(params) -> str | None:
    required = {"factId", "sourceId", "id", "checkedAt", "method", "httpStatus", "outcome", "checker", "note", "url", "fieldsChecked"}
    if not isinstance(params, dict) or set(params) != required:
        return "supply exactly the documented bound parameters"
    for key in required - {"httpStatus"}:
        if not isinstance(params[key], str) or not params[key].strip() or len(params[key]) > 4000:
            return f"invalid receipt field: {key}"
    if params["outcome"] not in {"confirmed", "changed", "unreachable"}:
        return "outcome must be confirmed, changed or unreachable"
    if params["fieldsChecked"] != "nameKo, startDate, endDate":
        return "this verifier checks title and dates only"
    status = params["httpStatus"]
    if status is not None and (type(status) is not int or not 100 <= status <= 599):
        return "httpStatus must be an HTTP integer or null"
    if params["outcome"] == "confirmed" and (status is None or not 200 <= status < 300):
        return "confirmed requires a successful HTTP response"
    try:
        stamp = dt.datetime.fromisoformat(params["checkedAt"])
        if stamp.utcoffset() is None:
            return "checkedAt requires a timezone"
        url = urlsplit(params["url"])
        if url.scheme != "https" or not url.netloc or url.username or url.password:
            return "url must be a public HTTPS source URL without credentials"
    except ValueError:
        return "invalid checkedAt or url"
    return None


def main() -> int:
    try:
        call = json.load(sys.stdin)
    except Exception:
        print("verifier_guard: could not read the tool call", file=sys.stderr)
        return 2
    tool_input = call.get("tool_input") if isinstance(call, dict) else None
    if not isinstance(tool_input, dict):
        print("verifier_guard: missing tool_input object", file=sys.stderr)
        return 2
    reason = check(tool_input.get("statement")) or check_parameters(tool_input.get("parameters"))
    if reason:
        print(f"verifier_guard refused this write: {reason}. See VERIFIER_NOTES.md.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
