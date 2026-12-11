"""Golmok command line.

    python -m golmok stats                      # counts, opens data/golmok.rl read-only
    python -m golmok query queries/01_tonight.cypher                 # default params from queries/params.json
    python -m golmok query queries/01_tonight.cypher --param date=2026-12-12
    python -m golmok ask "quiet free traditional music tonight" --date 2026-12-11   # needs requirements-embed.txt
    python -m golmok build                      # rebuild data/golmok.rl from data/source (needs requirements-embed.txt)
    python -m golmok export                     # write web/public/data/{graph,questions,meta}.json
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


def main(argv=None) -> int:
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
    q = sub.add_parser("query", help="run a .cypher file read-only")
    q.add_argument("file")
    q.add_argument("--param", action="append", default=[], metavar="NAME=VALUE",
                   help="Cypher parameter (repeatable); numbers are parsed, anything else is a string")
    a = sub.add_parser("ask", help="natural-language question -> vector SEARCH + traversal")
    a.add_argument("question")
    a.add_argument("--date", default=AS_OF)
    a.add_argument("-k", type=int, default=5)
    a.add_argument("--free", action="store_true", default=None, help="only free events (also implied by 'free'/'무료')")
    a.add_argument("--json", action="store_true")
    e = sub.add_parser("export", help="write web/public/data JSON for the web UI")
    e.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        from .build import build
        build(embed=not args.no_embed)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
