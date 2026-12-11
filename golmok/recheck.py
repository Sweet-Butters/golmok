"""Re-check with receipts: fetch the official page behind stale facts and record what was found.

    python -m golmok recheck --limit 3                  # the 3 stalest event facts on the demo date
    python -m golmok recheck --ids seoul-159756         # specific events
    python -m golmok recheck --limit 3 --hold-lock      # keep the writer open for the whole run (lock demo)
    python -m golmok probe <url> --expect "<text>" ...  # fetch only, no store (what the verifier agent calls)

What a re-check writes, and the only thing it writes:

    (:Verification {id, checkedAt, checkedOn, method, httpStatus, outcome, checker, note, url, fieldsChecked})
      -[:VERIFIES]->(fact)            the Event (or Place/Source) that was checked
      -[:USED_SOURCE {url}]->(Source) the source whose record the check followed; url = the page fetched

outcome is 'confirmed' (page found, the stored values are on it), 'changed' (page gone, or it shows other values;
the note says what) or 'unreachable' (network error, 5xx, timeout, or robots.txt disallows the URL).

Fact values are never changed: the store is opened as the single writer only to CREATE one Verification and its two
relationships, one transaction per fact. A fingerprint of every non-Verification node and relationship is taken
before and after the run and must match.

The fetch runs with the store closed. By default the writer opens the store only for each fact's commit (a few
milliseconds), so read-only openers (CLI, MCP --read-only) keep working between commits. Relate's single-file store
is one writer OR many readers: while the writer is open, every other open, read-only too, gets "storage locked"
(the relate CLI exits 5). --hold-lock keeps the writer open for the whole run to show that.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .common import AS_OF, DB_PATH, short_hash
from .db import StoreLocked, connect_with_retry

USER_AGENT = "golmok-recheck/0.1 (+https://github.com/Sweet-Butters/golmok; polite re-check of public listings)"
TIMEOUT_S = 15
MIN_INTERVAL_S = 2.0          # at most one request every 2 s per host
MAX_BYTES = 2_000_000
KST = dt.timezone(dt.timedelta(hours=9))
EXIT_LOCKED = 5               # same code the relate CLI uses for "storage locked"
VERIFICATION_LABEL = "Verification"
VERIFICATION_TYPES = ("VERIFIES", "USED_SOURCE")


# --- robots.txt (RFC 9309: the most specific group, then the longest matching rule; Allow wins a tie) ---------

def parse_robots(text: str, agent: str) -> list[tuple[str, bool]]:
    groups: list[tuple[list[str], list[tuple[str, bool]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, bool]] = []
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent and (agents or rules):
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(val.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            last_was_agent = False
            if val or key == "allow":
                rules.append((val, key == "allow"))
    if agents or rules:
        groups.append((agents, rules))
    token = agent.split("/", 1)[0].lower()
    mine = [r for a, r in groups if any(x != "*" and x in token for x in a)]
    if mine:
        return [x for r in mine for x in r]
    return [x for a, r in groups if "*" in a for x in r]


def _rule_matches(pattern: str, path: str) -> bool:
    rx = "".join(".*" if c == "*" else ("$" if c == "$" and i == len(pattern) - 1 else re.escape(c))
                 for i, c in enumerate(pattern))
    return re.match(rx, path) is not None


def robots_allows(rules: list[tuple[str, bool]], url: str) -> bool:
    u = urllib.parse.urlsplit(url)
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    best: tuple[int, bool] | None = None
    for pattern, allow in rules:
        if _rule_matches(pattern, path):
            key = (len(pattern), allow)
            if best is None or key > best:
                best = key
    return True if best is None else best[1]


# --- polite fetch -----------------------------------------------------------------------------------------------

@dataclass
class Fetched:
    url: str
    status: int | None            # HTTP status, None when no response
    text: str = ""
    error: str | None = None
    robots_allowed: bool = True
    seconds: float = 0.0
    sha256: str | None = None


@dataclass
class Fetcher:
    """urllib GET with robots.txt, a per-host minimum interval, a timeout and a size cap. No API keys."""
    user_agent: str = USER_AGENT
    timeout: float = TIMEOUT_S
    min_interval: float = MIN_INTERVAL_S
    _robots: dict = field(default_factory=dict)
    _last: dict = field(default_factory=dict)

    def _wait(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            gap = self.min_interval - (time.monotonic() - last)
            if gap > 0:
                time.sleep(gap)
        self._last[host] = time.monotonic()

    def _get(self, url: str) -> tuple[int | None, bytes, str | None]:
        host = urllib.parse.urlsplit(url).netloc
        self._wait(host)
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": "text/html,*/*"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, r.read(MAX_BYTES), None
        except urllib.error.HTTPError as e:
            return e.code, e.read(MAX_BYTES) if e.fp else b"", None
        except Exception as e:  # timeout, DNS, TLS, reset
            return None, b"", f"{type(e).__name__}: {e}"[:200]

    def robots_rules(self, url: str) -> list[tuple[str, bool]]:
        u = urllib.parse.urlsplit(url)
        base = f"{u.scheme}://{u.netloc}"
        if base not in self._robots:
            status, body, _ = self._get(base + "/robots.txt")
            # RFC 9309: 4xx = no restrictions; unreachable/5xx = assume complete disallow
            if status is not None and 200 <= status < 300:
                self._robots[base] = parse_robots(body.decode("utf-8", "replace"), self.user_agent)
            elif status is not None and 400 <= status < 500:
                self._robots[base] = []
            else:
                self._robots[base] = [("/", False)]
        return self._robots[base]

    def fetch(self, url: str) -> Fetched:
        t0 = time.perf_counter()
        if not robots_allows(self.robots_rules(url), url):
            return Fetched(url, None, error="robots.txt disallows this URL for our user agent", robots_allowed=False)
        status, body, err = self._get(url)
        text = body.decode("utf-8", "replace")
        return Fetched(url, status, text, err, True, round(time.perf_counter() - t0, 2),
                       hashlib.sha256(body).hexdigest() if body else None)


# --- compare a page with the stored fact -------------------------------------------------------------------------

_DATE_RANGE = re.compile(r"(\d{4})[-.](\d{2})[-.](\d{2})\s*~\s*(\d{4})[-.](\d{2})[-.](\d{2})")


def page_text(raw_html: str) -> str:
    s = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw_html)
    s = re.sub(r"(?s)<!--.*?-->", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


def date_ranges(text: str) -> list[str]:
    out = []
    for m in _DATE_RANGE.finditer(text):
        r = f"{m[1]}-{m[2]}-{m[3]}~{m[4]}-{m[5]}-{m[6]}"
        if r not in out:
            out.append(r)
    return out


def classify_event(fetched: Fetched, fact: dict) -> tuple[str, str]:
    """(outcome, note) for an Event fact {nameKo, startDate, endDate} against its official page."""
    if not fetched.robots_allowed:
        return "unreachable", fetched.error or "robots.txt disallows"
    if fetched.status is None:
        return "unreachable", fetched.error or "no response"
    if fetched.status >= 500:
        return "unreachable", f"HTTP {fetched.status} from the official page"
    if fetched.status in (404, 410):
        return "changed", f"the official event page no longer exists (HTTP {fetched.status})"
    if fetched.status >= 400:
        return "unreachable", f"HTTP {fetched.status} from the official page"
    text = page_text(fetched.text)
    title = _norm(fact.get("nameKo") or "")
    want = f"{fact['startDate']}~{fact['endDate']}"
    found = date_ranges(text)
    title_ok = bool(title) and title in text
    if title_ok and want in found:
        return "confirmed", f"title and dates {want} are on the official page"
    if title_ok and found:
        return "changed", f"title found, but the page lists {', '.join(found[:2])}; the graph has {want}"
    if title_ok:
        return "changed", f"title found, but no date range on the page; the graph has {want}"
    return "changed", f"the stored title is not on the official page (page shows {', '.join(found[:1]) or 'no dates'})"


# --- the store ---------------------------------------------------------------------------------------------------

STALE_EVENTS = """
WITH date($date) AS day
MATCH (e:Event)-[r:SOURCED_FROM]->(s:Source)
WHERE e.officialUrl IS NOT NULL AND ($ids IS NULL OR e.id IN $ids)
WITH e, r, s, day,
     COLLECT { MATCH (v:Verification)-[:VERIFIES]->(e) WHERE v.checkedOn <= day
               RETURN v ORDER BY v.checkedAt DESC, v.id DESC LIMIT 1 } AS checks,
     COLLECT { MATCH (v:Verification)-[:VERIFIES]->(e) WHERE v.checkedOn <= day AND v.outcome = 'confirmed'
               RETURN toString(v.checkedOn) ORDER BY v.checkedAt DESC, v.id DESC LIMIT 1 } AS confirmed
WITH e, r, s, day, confirmed, checks[0] AS last
WITH e, r, s, day, confirmed, last,
     CASE WHEN last.outcome = 'confirmed' AND last.checkedOn > r.retrievedOn
          THEN last.checkedOn ELSE r.retrievedOn END AS seen
WITH e, r, s, day, confirmed, last, seen, duration.inDays(seen, day).days AS ageDays,
     (e.startDate <= day AND day <= e.endDate) AS current,
     split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime,
     COUNT { (e)-[n:NEAR]->(p:Restaurant) WHERE n.walkMin <= 10
               AND duration.between(p.licensedSince, day).years >= 30 } AS nearRestaurants
WITH *, (ageDays > s.recheckDays OR coalesce(last.outcome IN ['changed', 'unreachable'], false)) AS isDue,
     (last IS NULL OR last.outcome = 'confirmed' OR day > last.checkedOn) AS retryReady
WHERE $ids IS NOT NULL OR (isDue AND retryReady)
RETURN e.id AS id, e.name AS name, e.nameKo AS nameKo, toString(e.startDate) AS startDate,
       toString(e.endDate) AS endDate, e.officialUrl AS url, s.id AS sourceId, s.kind AS sourceKind,
       s.recheckDays AS recheckDays, r.fields AS fields, toString(r.retrievedOn) AS retrievedOn, ageDays, current,
       toString(seen) AS freshnessOn, toString(last.checkedOn) AS lastAttempt, confirmed[0] AS lastConfirmed,
       last.outcome AS latestOutcome, isDue, retryReady,
       CASE WHEN last.outcome IN ['changed', 'unreachable'] THEN toString(last.checkedOn + duration('P1D')) END AS nextRetry,
       (current AND lastTime <> '-' AND (lastTime = '?' OR lastTime > '18:00')) AS evening, nearRestaurants
ORDER BY current DESC, evening DESC, nearRestaurants DESC, ageDays DESC, id
LIMIT $limit
"""

CREATE_VERIFICATION = """
MATCH (f:Event {id: $factId})
MATCH (s:Source {id: $sourceId})
CREATE (v:Verification {id: $id, checkedAt: datetime($checkedAt), checkedOn: date(datetime($checkedAt)),
                        method: $method, httpStatus: $httpStatus, outcome: $outcome, checker: $checker,
                        note: $note, url: $url, fieldsChecked: $fieldsChecked})
CREATE (v)-[:VERIFIES]->(f), (v)-[:USED_SOURCE {url: $url}]->(s)
"""


def _scalar(v):
    if hasattr(v, "values") and not isinstance(v, dict):      # relate Vector
        return [float(x) for x in v.values]
    if hasattr(v, "x") and hasattr(v, "y"):                   # relate Point
        return [v.x, v.y]
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def fact_fingerprint(conn) -> dict:
    """sha256 over every node and relationship that is not a re-check receipt: labels/type, endpoints, properties."""
    h = hashlib.sha256()
    nodes = rels = 0
    for r in conn.execute("MATCH (n) WHERE NOT n:Verification RETURN labels(n) AS l, properties(n) AS p "
                          "ORDER BY n.id"):
        r = dict(r)
        p = {k: _scalar(v) for k, v in sorted(dict(r["p"]).items())}
        h.update(json.dumps([sorted(r["l"]), p], sort_keys=True, ensure_ascii=False, default=str).encode())
        nodes += 1
    for r in conn.execute("MATCH (a)-[x]->(b) WHERE NOT type(x) IN $skip "
                          "RETURN a.id AS a, type(x) AS t, b.id AS b, properties(x) AS p ORDER BY t, a, b",
                          {"skip": list(VERIFICATION_TYPES)}):
        r = dict(r)
        p = {k: _scalar(v) for k, v in sorted(dict(r["p"]).items())}
        h.update(json.dumps([r["a"], r["t"], r["b"], p], sort_keys=True, ensure_ascii=False, default=str).encode())
        rels += 1
    return {"sha256": h.hexdigest(), "factNodes": nodes, "factRelationships": rels}


def _is_locked(e: Exception) -> bool:
    return "storage locked" in str(e).lower()


def open_writer(path: Path, wait_s: float = 10.0):
    """Open the store as the single writer, retrying while another opener holds it; StoreLocked after wait_s."""
    conn = connect_with_retry(path, read_only=False, wait_s=wait_s)
    conn.autocommit = False
    return conn


def open_reader(path: Path, wait_s: float = 10.0):
    return connect_with_retry(path, read_only=True, wait_s=wait_s)


def write_verification(conn, rec: dict) -> str | None:
    """One transaction: CREATE the Verification and its two relationships, then commit. Rolls back on any error."""
    try:
        conn.execute(CREATE_VERIFICATION, rec)
        return conn.commit()
    except Exception:
        conn.rollback()
        raise


def now_iso() -> str:
    return dt.datetime.now(KST).replace(microsecond=0).isoformat()


def make_record(fact: dict, fetched: Fetched, outcome: str, note: str, checker: str = "script",
                checked_at: str | None = None) -> dict:
    checked_at = checked_at or now_iso()
    return {
        "id": "ver_" + short_hash(f"{fact['id']}|{checked_at}|{checker}", 12),
        "factId": fact["id"], "sourceId": fact["sourceId"], "checkedAt": checked_at,
        "method": "http-get official page (robots.txt honoured)" if fetched.robots_allowed else "robots.txt check",
        "httpStatus": fetched.status, "outcome": outcome, "checker": checker, "note": note, "url": fetched.url,
        "fieldsChecked": "nameKo, startDate, endDate",
    }


def recheck(limit: int = 3, *, date: str = AS_OF, ids: list[str] | None = None, db_path: Path = DB_PATH,
            fetcher: Fetcher | None = None, hold_lock: bool = False, wait_s: float = 10.0, dry_run: bool = False,
            log=print, checked_at=None) -> dict:
    """Re-check up to `limit` stale event facts. Returns a summary; raises StoreLocked when the store stays locked."""
    from .db import resolve
    path = resolve(db_path)
    fetcher = fetcher or Fetcher()
    params = {"date": date, "limit": limit, "ids": ids}

    writer = open_writer(path, wait_s) if hold_lock else None
    try:
        if writer is not None:
            facts = [dict(r) for r in writer.execute(STALE_EVENTS, params)]
            before = fact_fingerprint(writer)
            writer.rollback()
        else:
            reader = open_reader(path, wait_s)
            try:
                facts = [dict(r) for r in reader.execute(STALE_EVENTS, params)]
                before = fact_fingerprint(reader)
            finally:
                reader.close()
        log(f"recheck: {len(facts)} selected event fact(s) on {date}; confirmed title/date checks refresh after 14 days. "
            "Changed/unreachable remain due; automatic retry starts the next calendar day. --ids overrides selection.")
        log(f"  store: {Path(db_path).as_posix()}  writer: "
            + ("held for the whole run (--hold-lock)" if hold_lock else "opened only for each commit"))
        results = []
        for i, fact in enumerate(facts, 1):
            log(f"[{i}/{len(facts)}] Event {fact['id']}  {fact['nameKo']}")
            log(f"      freshness {fact['freshnessOn']}; last attempt {fact['lastAttempt']}; "
                f"last confirmed {fact['lastConfirmed']}; next retry {fact['nextRetry']}; due={fact['isDue']}")
            log(f"      stored: {fact['startDate']}~{fact['endDate']}  (retrieved {fact['retrievedOn']}, "
                f"{fact['ageDays']} days ago; re-check every {fact['recheckDays']})")
            fetched = fetcher.fetch(fact["url"])
            outcome, note = classify_event(fetched, fact)
            status = fetched.status if fetched.status is not None else "no response"
            log(f"      GET {fact['url']}")
            log(f"      -> HTTP {status} in {fetched.seconds:.1f} s; robots.txt "
                f"{'allows' if fetched.robots_allowed else 'DISALLOWS'}")
            log(f"      outcome: {outcome.upper()}  {note}")
            rec = make_record(fact, fetched, outcome, note, checked_at=checked_at() if checked_at else None)
            if dry_run:
                results.append({**rec, "committed": False})
                continue
            t0 = time.perf_counter()
            conn = writer or open_writer(path, wait_s)
            try:
                bookmark = write_verification(conn, rec)
            finally:
                if writer is None:
                    conn.close()
            held_ms = (time.perf_counter() - t0) * 1000
            log(f"      committed {rec['id']} in 1 transaction (bookmark {bookmark}; "
                f"{'writer held' if hold_lock else f'store locked for {held_ms:.0f} ms'})")
            results.append({**rec, "committed": True, "bookmark": bookmark})
        if writer is not None:
            after = fact_fingerprint(writer)
            writer.rollback()
        else:
            reader = open_reader(path, wait_s)
            try:
                after = fact_fingerprint(reader)
            finally:
                reader.close()
    finally:
        if writer is not None:
            writer.close()
    same = before["sha256"] == after["sha256"]
    log(f"facts unchanged: {'yes' if same else 'NO'} (fingerprint {after['sha256'][:16]}..., "
        f"{after['factNodes']} fact nodes, {after['factRelationships']} fact relationships)")
    if not same:
        raise RuntimeError("fact fingerprint changed during recheck")
    counts = {}
    for r in results:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    return {"checked": len(results), "outcomes": counts, "fingerprint": after, "results": results}


def probe(url: str, expect: list[str], fetcher: Fetcher | None = None) -> dict:
    """Fetch one URL politely (no store access) and report what is on it. Used by the verifier agent."""
    f = (fetcher or Fetcher()).fetch(url)
    text = page_text(f.text) if f.text else ""
    return {"url": url, "httpStatus": f.status, "robotsAllowed": f.robots_allowed, "error": f.error,
            "seconds": f.seconds, "checkedAt": now_iso(), "bytes": len(f.text.encode()) if f.text else 0,
            "dateRanges": date_ranges(text)[:5],
            "expect": {s: _on_page(s, text) for s in expect}}


def _on_page(s: str, text: str) -> bool:
    """A date range ("2026-01-09~2026-12-31") matches however the page spaces it; anything else is a substring."""
    if _DATE_RANGE.fullmatch(re.sub(r"\s+", "", s)):
        return date_ranges(re.sub(r"\s+", "", s))[0] in date_ranges(text)
    return _norm(s) in text


def verification_count(conn) -> int:
    return list(conn.execute("MATCH (v:Verification) RETURN count(v) AS n"))[0]["n"]


def facts_check(against: str = "HEAD", db_path: Path = DB_PATH) -> dict:
    """Fingerprint the facts in the working store and in `git show <against>:data/golmok.rl`; they must match.
    Receipts (Verification nodes, VERIFIES / USED_SOURCE) are left out of the fingerprint, so adding receipts passes
    and any SET / DELETE / CREATE on a fact fails."""
    import subprocess
    import tempfile
    from .common import ROOT
    from .db import resolve
    blob = subprocess.run(["git", "show", f"{against}:{Path(db_path).as_posix()}"], cwd=ROOT, capture_output=True,
                          check=True).stdout
    with tempfile.TemporaryDirectory() as d:
        old_path = Path(d) / "old.rl"
        old_path.write_bytes(blob)
        old = open_reader(old_path)
        try:
            fp_old, n_old = fact_fingerprint(old), verification_count(old)
        finally:
            old.close()
    cur = open_reader(resolve(db_path))
    try:
        fp_new, n_new = fact_fingerprint(cur), verification_count(cur)
    finally:
        cur.close()
    return {"against": against, "factsUnchanged": fp_old["sha256"] == fp_new["sha256"],
            "fingerprint": {"then": fp_old, "now": fp_new},
            "verifications": {"then": n_old, "now": n_new, "added": n_new - n_old}}


def copy_receipts(old_path: Path, new_conn) -> dict:
    """Carry Verification receipts from an existing store into a freshly built one (used by `build`), so a rebuild
    from data/source does not drop them. A receipt whose fact or source is gone from the new build is skipped."""
    if not Path(old_path).exists():
        return {"copied": 0, "skipped": 0}
    old = open_reader(Path(old_path), wait_s=0)
    try:
        recs = [dict(r) for r in old.execute(
            "MATCH (v:Verification)-[:VERIFIES]->(f) MATCH (v)-[u:USED_SOURCE]->(s:Source) "
            "RETURN properties(v) AS v, labels(f) AS fl, f.id AS fid, s.id AS sid, u.url AS url ORDER BY v.id")]
    finally:
        old.close()
    copied = skipped = 0
    for r in recs:
        label = next((x for x in ("Event", "Place", "Source", "Venue", "Course") if x in r["fl"]), None)
        if label is None:
            skipped += 1
            continue
        res = list(new_conn.execute(
            f"MATCH (f:{label} {{id: $fid}}) MATCH (s:Source {{id: $sid}}) "
            "CREATE (v:Verification) SET v = $props CREATE (v)-[:VERIFIES]->(f), (v)-[:USED_SOURCE {url: $url}]->(s) "
            "RETURN count(v) AS n", {"fid": r["fid"], "sid": r["sid"], "url": r["url"], "props": dict(r["v"])}))
        if res and res[0]["n"]:
            copied += 1
        else:
            skipped += 1
    return {"copied": copied, "skipped": skipped}
