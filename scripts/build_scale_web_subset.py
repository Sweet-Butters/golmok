"""Build the "All of Seoul" web subset from the local Seoul-wide store (data/scale/golmok_seoul.rl).

The full store (100 MB, not in git) is too big for the browser. Tonight (queries/01_tonight.cypher) only reads
events, their venues and kinds, NEAR edges within a 10-minute walk, restaurants licensed 30+ years before the
query date, and SOURCED_FROM receipts. This script keeps exactly that:

- all Events with their Venues, Kinds, Districts, Sources and SIMILAR_TO links (embeddings and indexes kept)
- only Restaurants licensed on or before CUTOFF (30+ years on the fixed judging date HORIZON) that have a NEAR
  edge with walkMin <= 10 from some event, plus only those NEAR edges
- the Areas those restaurants are in (all Districts are kept)

It copies the full store to a temporary file, deletes everything else there, checks that Tonight returns the same
rows on the subset as on the full store for several dates, then writes a Relate-native JSON clone
(`relate clone --to-snapshot-format json`) to web/public/data/seoul/, with a lock file, the CLI query export used
by the page's Verify button, and subset.manifest.json (counts and sha256). The full store is only read.

Usage: .venv/Scripts/python scripts/build_scale_web_subset.py --source <path-to-golmok_seoul.rl>
"""
from __future__ import annotations

import gzip
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "scale" / "golmok_seoul.rl"
SUBSET_RL = ROOT / "data" / "scale" / "golmok_seoul_web.rl"  # not in git (data/scale is local)
DEST = ROOT / "web" / "public" / "data" / "seoul"
TONIGHT = (ROOT / "queries" / "01_tonight.cypher").read_text(encoding="utf-8")
WALK_LIMIT = 10          # minutes, as in queries/01_tonight.cypher
HORIZON = "2026-12-11"   # Fixed judging date; later dates can admit restaurants omitted from this subset.
CUTOFF = "1996-12-11"    # HORIZON minus 30 years.
PARITY_DATES = ["2026-12-01", "2026-12-04", "2026-12-10", HORIZON]
MAX_BYTES = 15 * 1024 * 1024
# Hongdae station exit 9, the same point scripts/build_scale_store.py uses for "Tonight around an area".
HONGDAE = {"lat": 37.5572, "lon": 126.9245, "radius": 2000}
TONIGHT_NEAR = """// Tonight around Hongdae: the rules of queries/01_tonight.cypher, for events within $radius m of a point.
// Point: Hongdae station ($lat, $lon). Nearest qualifying restaurant per event, with both receipts.
WITH date($date) AS day, point({latitude: $lat, longitude: $lon}) AS here
MATCH (k:Kind)<-[:OF_KIND]-(e:Event)-[:HELD_AT]->(v:Venue)
WHERE e.free AND e.startDate <= day AND day <= e.endDate AND point.distance(e.location, here) <= $radius
WITH day, here, k, e, v, split(e.latestTimeByDay, ',')[day.dayOfWeek - 1] AS lastTime
WHERE lastTime <> '-' AND (lastTime = '?' OR lastTime > '18:00')
MATCH (e)-[n:NEAR]->(p:Restaurant)-[psf:SOURCED_FROM]->(ps:Source)
WHERE n.walkMin <= 10 AND duration.between(p.licensedSince, day).years >= 30 AND psf.fields CONTAINS 'license_date'
WITH day, here, k, e, v, lastTime, p, n, ps, psf ORDER BY n.meters
WITH day, here, k, e, v, lastTime, collect({p: p, n: n, ps: ps, psf: psf})[0] AS best
MATCH (e)-[esf:SOURCED_FROM]->(es:Source)
RETURN e.id AS eventId, e.nameKo AS event, k.name AS kind, e.schedule AS schedule, lastTime AS runsUntil,
       v.nameKo AS venue, toInteger(point.distance(e.location, here)) AS metersFromHongdae,
       best.p.nameKo AS restaurantKo, best.p.name AS restaurant, toString(best.p.licensedSince) AS licensedSince,
       duration.between(best.p.licensedSince, day).years AS years, best.n.meters AS meters, best.n.walkMin AS walkMin,
       es.url AS eventSource, toString(esf.retrievedOn) AS eventRetrievedOn,
       best.ps.url AS placeSource, toString(best.psf.retrievedOn) AS placeRetrievedOn
ORDER BY metersFromHongdae, eventId
LIMIT 5;"""
# The page's Verify button re-runs these in the browser and compares every row with this CLI export.
EXPORTS = [
    {"file": "01_tonight.cypher", "title": "Tonight (queries/01), all of Seoul", "cypher": TONIGHT,
     "params": {"date": "2026-12-11"}},
    {"file": "tonight_near_hongdae", "title": "Tonight around Hongdae", "cypher": TONIGHT_NEAR,
     "params": {"date": "2026-12-11", **HONGDAE}},
]

KEEP = {"walk": WALK_LIMIT, "cutoff": CUTOFF}
DELETE_STEPS = [
    ("restaurants outside the subset", """
        MATCH (p:Restaurant)
        WHERE p.licensedSince > date($cutoff)
           OR NOT EXISTS { MATCH (:Event)-[n:NEAR]->(p) WHERE n.walkMin <= $walk }
        WITH p LIMIT 20000 DETACH DELETE p RETURN count(*) AS n"""),
    ("NEAR edges over the walk limit", """
        MATCH (:Event)-[n:NEAR]->(:Restaurant) WHERE n.walkMin > $walk
        WITH n LIMIT 50000 DELETE n RETURN count(*) AS n"""),
    ("places that are not restaurants", """
        MATCH (p:Place) WHERE NOT p:Restaurant WITH p LIMIT 20000 DETACH DELETE p RETURN count(*) AS n"""),
    ("areas without a kept restaurant", """
        MATCH (a:Area) WHERE NOT EXISTS { MATCH (:Place)-[:IN_AREA]->(a) }
        WITH a LIMIT 20000 DETACH DELETE a RETURN count(*) AS n"""),
]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def relate_cli() -> str:
    installed = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "relate" / "relate.exe"
    return os.environ.get("RELATE_CLI") or (str(installed) if installed.exists() else "relate")


def cli(*args: str, stdin: str | None = None) -> str:
    return subprocess.run([relate_cli(), *args], cwd=ROOT, input=stdin, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def rows(conn, q: str, params: dict | None = None) -> list[dict]:
    return [dict(r) for r in conn.execute(q, params or {})]


def counts(conn) -> dict:
    by_label = {r["l"]: r["n"] for r in rows(conn, "MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n")}
    by_type = {r["t"]: r["n"] for r in rows(conn, "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n")}
    return {"nodes": rows(conn, "MATCH (n) RETURN count(n) AS n")[0]["n"],
            "relationships": rows(conn, "MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"],
            "byLabel": dict(sorted(by_label.items())), "byType": dict(sorted(by_type.items()))}


def tonight(conn, d: str) -> list:
    return json.loads(json.dumps(rows(conn, TONIGHT, {"date": d}), default=str, sort_keys=True))


def main() -> int:
    global SRC
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SRC, help="Read-only Seoul-wide .rl source")
    SRC = parser.parse_args().source.resolve()
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    import relate
    if not SRC.exists():
        raise SystemExit(f"{SRC} not found. Run: python scripts/build_scale_store.py build")
    version = cli("--version")
    if "1.6.0" not in version:
        raise SystemExit(f"Expected Relate 1.6.0, got {version.strip()}")
    t0 = time.time()
    src_sha = sha(SRC)
    tmp_dir = Path(tempfile.mkdtemp(prefix="golmok-seoul-web-"))
    try:
        work = tmp_dir / "subset.rl"
        shutil.copyfile(SRC, work)
        conn = relate.connect(str(work))
        try:
            for what, q in DELETE_STEPS:
                total = 0
                while True:
                    n = rows(conn, q, KEEP)[0]["n"]
                    conn.commit() if hasattr(conn, "commit") else None
                    total += n
                    if n == 0:
                        break
                print(f"deleted {total:,} {what}", flush=True)
            sub_counts = counts(conn)
        finally:
            conn.close()
        print(json.dumps(sub_counts, indent=1), flush=True)

        # Parity: Tonight must return the same rows on the subset and the full store.
        full, sub = relate.connect(str(SRC), read_only=True), relate.connect(str(work), read_only=True)
        parity = []
        try:
            for d in PARITY_DATES:
                a, b = tonight(full, d), tonight(sub, d)
                parity.append({"date": d, "rows": len(b), "identical": a == b})
                print(f"tonight {d}: full {len(a)} rows, subset {len(b)} rows, identical={a == b}", flush=True)
                if a != b:
                    raise SystemExit(f"Tonight differs on {d}; the subset is not faithful")
            restaurants_30y = rows(sub, """MATCH (p:Restaurant) WHERE duration.between(p.licensedSince,
                date('2026-12-11')).years >= 30 RETURN count(p) AS n""")[0]["n"]
        finally:
            full.close()
            sub.close()

        info = json.loads(cli("info", "--database", str(work), "--json"))
        clone = tmp_dir / "clone"
        cli("clone", "--to-snapshot-format", "json", str(work), str(clone))
        manifest = json.loads((clone / "manifest.json").read_text(encoding="utf-8"))
        if manifest["checkpoint_lsn"] != info["checkpoint_lsn"]:
            raise SystemExit("Clone checkpoint LSN differs from the subset store")
        staging = tmp_dir / "published"
        staging.mkdir()
        paths = ["manifest.json", "graph.json"] + sorted(
            f"wal/{p.name}" for p in (clone / "wal").iterdir() if p.name.endswith(".log"))
        files = []
        for p in paths:
            target = staging / p
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(clone / p, target)
            files.append({"path": p, "bytes": target.stat().st_size, "sha256": sha(target)})
        queries = []
        for x in EXPORTS:
            args = ["query", "--database", str(work), "--read-only", "--mode", "envelope", "--no-agent-mode"]
            for k, v in x["params"].items():
                args += ["--param", f"{k}={json.dumps(v)}"]
            env = json.loads(cli(*args, stdin=x["cypher"]).strip().split("\n")[-1])
            if env.get("error"):
                raise SystemExit(f"{x['file']}: {env['error']}")
            queries.append({**x, "columns": env["columns"], "rows": env["rows"]})
            print(f"export {x['file']}: {len(env['rows'])} rows", flush=True)
        (staging / "queries.json").write_text(json.dumps({"queries": queries}, ensure_ascii=False, indent=1) + "\n",
                                              encoding="utf-8", newline="\n")
        SUBSET_RL.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work, SUBSET_RL)
        sub_sha = sha(SUBSET_RL)
        lock = {"relate_version": "1.6.0",
                "command": "relate clone --to-snapshot-format json data/scale/golmok_seoul_web.rl <tmp>",
                "rl_path": "data/scale/golmok_seoul_web.rl", "rl_sha256": sub_sha, "rl_bytes": SUBSET_RL.stat().st_size,
                "checkpoint_lsn": info["checkpoint_lsn"], "nodes": info["node_count"],
                "relationships": info["rel_count"], "files": files,
                "query_export": {"path": "queries.json", "sha256": sha(staging / "queries.json")}}
        (staging / "store.lock.json").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8", newline="\n")
        (staging / ".gitignore").write_text(
            "# The empty native WAL is required even though global Git rules ignore logs.\n!wal/\n!wal/*.log\n",
            encoding="utf-8", newline="\n")
        served = [staging / f["path"] for f in files] + [staging / "queries.json", staging / "store.lock.json"]
        raw = sum(p.stat().st_size for p in served)
        gz = sum(len(gzip.compress(p.read_bytes(), 9)) for p in served)
        if raw > MAX_BYTES:
            raise SystemExit(f"Subset is {raw:,} bytes uncompressed, over the {MAX_BYTES:,} byte budget")
        sub_manifest = {
            "what": "All of Seoul web subset of data/scale/golmok_seoul.rl for the page's opt-in dataset switch",
            "builtBy": "scripts/build_scale_web_subset.py", "builtAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "source": {"path": "data/scale/golmok_seoul.rl", "sha256": src_sha, "bytes": SRC.stat().st_size},
            "subset": {"path": lock["rl_path"], "sha256": sub_sha, "bytes": lock["rl_bytes"]},
            "rules": {"events": "all", "walkMinMax": WALK_LIMIT, "licensedOnOrBefore": CUTOFF,
                      "exactForDatesUpTo": HORIZON,
                      "restaurants": "licensed on or before licensedOnOrBefore and NEAR (walkMin <= walkMinMax) "
                                     "to at least one event; only those NEAR edges are kept"},
            "counts": {**sub_counts, "restaurants30yOn2026-12-11": restaurants_30y},
            "tonightParity": parity,
            "servedBytes": raw, "servedBytesGzip9": gz,
            "files": files + [{"path": p.name, "bytes": p.stat().st_size, "sha256": sha(p)}
                              for p in (staging / "queries.json", staging / "store.lock.json")],
            "seconds": round(time.time() - t0, 1),
        }
        (staging / "subset.manifest.json").write_text(json.dumps(sub_manifest, ensure_ascii=False, indent=1) + "\n",
                                                      encoding="utf-8", newline="\n")
        if raw + (staging / "subset.manifest.json").stat().st_size > MAX_BYTES:
            raise SystemExit("Subset including its manifest exceeds the 15 MB budget")
        if sha(SRC) != src_sha:
            raise SystemExit("The full store changed during the build; retry")
        # Fixed destination inside this repository.
        shutil.rmtree(DEST, ignore_errors=True)
        shutil.copytree(staging, DEST)
        print(f"wrote {DEST.relative_to(ROOT)}: {raw:,} bytes ({gz:,} gzip -9), {lock['nodes']:,} nodes, "
              f"{lock['relationships']:,} relationships, {time.time() - t0:.1f} s")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
