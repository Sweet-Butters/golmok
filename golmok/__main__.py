"""Golmok command line.

    python -m golmok stats                      # counts, opens data/golmok.rl read-only
    python -m golmok query queries/01_tonight.cypher                 # default params from queries/params.json
    python -m golmok query queries/01_tonight.cypher --param date=2026-12-12
    python -m golmok ask "quiet free traditional music tonight" --date 2026-12-11   # needs requirements-embed.txt
    python -m golmok build                      # rebuild data/golmok.rl from data/source (needs requirements-embed.txt)
    python -m golmok export                     # write web/public/data/{graph,questions,meta}.json
    python -m golmok recheck --limit 3          # re-check stale facts, write Verification receipts (single writer)
    python -m golmok probe <url> --expect TEXT  # fetch one official page politely, no store access
    python -m golmok facts-check --against HEAD # facts in data/golmok.rl == facts in the committed store?
    python -m golmok audit                      # queries/03_trust_audit.cypher as a compact table (read-only)
    python -m golmok receipts                   # queries/07_receipts.cypher as a compact list (read-only)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .common import AS_OF


def _print_table(res: list[dict]) -> None:
    if not res:
        print("(no rows)")
        return
    for i, r in enumerate(res, 1):
        print(f"--- row {i}")
        for k, v in r.items():
            print(f"  {k}: {v}")


def _main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="python -m golmok", description="Golmok: Seoul local context graph on Relate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="rebuild data/golmok.rl from data/source")
    b.add_argument("--no-embed", action="store_true", help="skip embeddings, vector indexes and SIMILAR_TO")
    sub.add_parser("stats", help="node and relationship counts")
    ca = sub.add_parser("candidates", help="show event re-check selection and retry policy without fetching")
    ca.add_argument("--date", default=AS_OF)
    ca.add_argument("--ids", nargs="+")
    ca.add_argument("--limit", type=int, default=3)
    q = sub.add_parser("query", help="run a .cypher file read-only")
    q.add_argument("file")
    q.add_argument("--param", action="append", default=[], metavar="NAME=VALUE",
                   help="Cypher parameter (repeatable); numbers are parsed, anything else is a string")
    a = sub.add_parser("ask", help="natural-language question -> vector SEARCH ranked inside the Tonight (01) rules")
    a.add_argument("question")
    a.add_argument("--date", default=AS_OF)
    a.add_argument("-k", type=int, default=5)
    a.add_argument("--free", action="store_true", default=None, help="only free events (also implied by 'free'/'무료')")
    a.add_argument("--json", action="store_true")
    e = sub.add_parser("export", help="write web/public/data JSON for the web UI")
    e.add_argument("--out", default=None)
    rc = sub.add_parser("recheck", help="re-check stale facts against their official page; adds Verification receipts")
    rc.add_argument("--limit", type=int, default=3)
    rc.add_argument("--date", default=AS_OF, help="which facts are stale is judged on this date")
    rc.add_argument("--ids", nargs="*", default=None, help="re-check these event ids instead of the stalest")
    rc.add_argument("--hold-lock", action="store_true", help="keep the writer open for the whole run (lock demo)")
    rc.add_argument("--wait", type=float, default=10.0, help="seconds to wait for the store lock (then exit 5)")
    rc.add_argument("--interval", type=float, default=None, help="seconds between requests to one host (default 2)")
    rc.add_argument("--dry-run", action="store_true", help="fetch and classify, write nothing")
    rc.add_argument("--db", default=None, help="store path (default data/golmok.rl)")
    pr = sub.add_parser("probe", help="fetch one URL politely (robots.txt, timeout, rate) and report what is on it")
    pr.add_argument("url")
    pr.add_argument("--expect", action="append", default=[], help="text that should be on the page (repeatable)")
    fc = sub.add_parser("facts-check", help="compare the fact fingerprint of the store with a git revision")
    fc.add_argument("--against", default="HEAD", help="git revision of data/golmok.rl (default HEAD)")
    for name, desc in (("audit", "trust audit (queries/03) as a compact table, read-only"),
                       ("receipts", "re-check receipts (queries/07) as a compact list, read-only")):
        x = sub.add_parser(name, help=desc)
        x.add_argument("--date", default=AS_OF)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        from .build import build
        build(embed=not args.no_embed)
    elif args.cmd == "candidates":
        from .db import open_read_only, read_query, rows, statement
        from .recheck import STALE_EVENTS
        with open_read_only() as conn:
            selected = rows(conn, STALE_EVENTS, {"date": args.date, "ids": args.ids, "limit": args.limit})
            audit = rows(conn, statement(read_query("03_trust_audit.cypher")), {"date": args.date})
        events = [r for r in audit if "Event" in r["kinds"]]
        print(json.dumps({"scope": "event title and dates only", "date": args.date,
                          "due": sum(r["staleFacts"] for r in events),
                          "retryDeferred": sum(r["retryDeferredFacts"] for r in events),
                          "retryPolicy": "changed/unreachable: next calendar day; explicit --ids bypasses delay",
                          "selected": selected}, ensure_ascii=False, indent=1))
    elif args.cmd == "stats":
        from .build import graph_counts
        from .db import open_read_only
        with open_read_only() as conn:
            print(json.dumps(graph_counts(conn), indent=1, ensure_ascii=False))
    elif args.cmd == "query":
        from .db import default_params, open_read_only, rows, statement
        text = Path(args.file).read_text(encoding="utf-8")
        params = default_params(args.file)
        for kv in args.param:
            k, _, v = kv.partition("=")
            params[k] = int(v) if v.lstrip("-").isdigit() else v
        with open_read_only() as conn:
            _print_table(rows(conn, statement(text), params))
    elif args.cmd == "ask":
        from .ask import ask, format_answers
        res = ask(args.question, date=args.date, k=args.k, free=args.free)
        print(json.dumps(res, ensure_ascii=False, indent=1) if args.json else format_answers(args.question, args.date, res))
    elif args.cmd == "export":
        from .export import export
        kw = {"out_dir": Path(args.out)} if args.out else {}
        print(json.dumps(export(**kw), indent=1))
    elif args.cmd == "recheck":
        from .common import DB_PATH
        from .recheck import EXIT_LOCKED, Fetcher, StoreLocked, recheck
        fetcher = Fetcher() if args.interval is None else Fetcher(min_interval=args.interval)
        try:
            res = recheck(args.limit, date=args.date, ids=args.ids, db_path=Path(args.db) if args.db else DB_PATH,
                          fetcher=fetcher, hold_lock=args.hold_lock, wait_s=args.wait, dry_run=args.dry_run)
        except StoreLocked as e:
            print(f"recheck: {e} (another process holds the store; Relate allows one writer or many readers)",
                  file=sys.stderr)
            return EXIT_LOCKED
        print(json.dumps({"checked": res["checked"], "outcomes": res["outcomes"]}, ensure_ascii=False))
    elif args.cmd == "probe":
        from .recheck import probe
        print(json.dumps(probe(args.url, args.expect), ensure_ascii=False, indent=1))
    elif args.cmd == "facts-check":
        from .recheck import facts_check
        res = facts_check(args.against)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res["factsUnchanged"] else 1
    elif args.cmd in ("audit", "receipts"):
        from .db import open_read_only, read_query, rows, statement
        fname = "03_trust_audit.cypher" if args.cmd == "audit" else "07_receipts.cypher"
        with open_read_only() as conn:
            res = rows(conn, statement(read_query(fname)), {"date": args.date})
        print(f"queries/{fname}  date={args.date}  (opened read-only)")
        if args.cmd == "audit":
            print(f"{'source kind':<18}{'facts':>6}{'stale':>7}{'checked':>9}{'confirmed':>11}{'changed':>9}"
                  f"{'unreach.':>10}  last check")
            for r in res:
                print(f"{r['sourceKind']:<18}{r['facts']:>6}{r['staleFacts']:>7}{r['checkedFacts']:>9}"
                      f"{r['confirmedFacts']:>11}{r['changedFacts']:>9}{r['unreachableFacts']:>10}  "
                      f"{r['lastCheckedAt'] or '-'}")
        else:
            if not res:
                print("(no receipts yet)")
            for r in res:
                print(f"{r['checkedAt']}  {r['checker']:<6} {r['outcome'].upper():<11} {r['factLabel']} {r['factId']}"
                      f"  {r['factNameKo'] or r['factName']}")
                print(f"    stored {r['storedDates']}  (source {r['source']}, retrieved {r['retrievedOn']})")
                print(f"    {r['note']}")
                print(f"    HTTP {r['httpStatus']}  {r['checkedUrl']}")
    return 0


def main(argv=None) -> int:
    from .db import StoreLocked
    try:
        return _main(argv)
    except StoreLocked as e:
        print(f"golmok: {e}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
