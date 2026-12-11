// Dedicated worker: runs Relate (WASM, in-memory) off the page thread.
// Loads the exported graph.json once (plus optional vectors.json), then runs Cypher on request:
// the exported fixed queries ("Run live") and the read-only "Try your own Cypher" console.
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { loadGraph, addSearchIndexes, loadVectors, type VectorFile } from "./relate-load";

export type WorkerIn = {
  type: "run"; id: number; graphUrl: string; vectorsUrl?: string | null;
  query: string; params: Record<string, unknown>;
  /** console runs: guard against writes, cap rows, bound time */
  console?: boolean; maxRows?: number;
};
/** A value in a converted row: scalars as is, graph values tagged with their graph.json ids. */
export type RNode = { $n: string; labels: string[]; props: Record<string, unknown> };
export type RRel = { $r: string; type: string; s: string; t: string; props: Record<string, unknown> };
export type WorkerOut =
  | { type: "progress"; id: number; text: string }
  | {
      type: "result"; id: number;
      columns: string[]; rows: Record<string, unknown>[]; error: string | null;
      totalRows: number; engineMs: number | null; wallMs: number; initMs: number; loadMs: number;
      counts: { nodes: number; relationships: number }; vectors: { loaded: number; indexes: string[] } | null;
    }
  | { type: "error"; id: number; message: string };

interface Ready {
  db: RelateDb; initMs: number; loadMs: number; counts: { nodes: number; relationships: number };
  gidOf: Map<number, string>; vectors: { loaded: number; indexes: string[] } | null;
}
let ready: Promise<Ready> | null = null;
const post = (m: WorkerOut) => (self as unknown as Worker).postMessage(m);

function boot(id: number, graphUrl: string) {
  ready ??= (async () => {
    post({ type: "progress", id, text: "Loading the Relate WASM engine…" });
    let t = performance.now();
    await init(wasmUrl);
    const db = new RelateDb(); // ":memory:" store
    const initMs = performance.now() - t;
    post({ type: "progress", id, text: "Loading graph.json into an in-memory Relate store…" });
    const g = await (await fetch(graphUrl)).json();
    t = performance.now();
    const counts = loadGraph(db, g);
    addSearchIndexes(db);
    const loadMs = performance.now() - t;
    const env = JSON.parse(db.execute("MATCH (n) RETURN id(n) AS i, n.gid AS g"));
    const gidOf = new Map<number, string>((env.rows ?? []).map((r: { i: number; g: string }) => [r.i, r.g]));
    return { db, initMs, loadMs, counts, gidOf, vectors: null };
  })();
  ready.catch(() => (ready = null));
  return ready;
}

/** Stored embeddings (vectors.json), fetched once and only for the first query that uses vector SEARCH. */
let vecReady: Promise<Ready["vectors"]> | null = null;
function bootVectors(id: number, R: Ready, vectorsUrl: string) {
  vecReady ??= (async () => {
    post({ type: "progress", id, text: "Loading stored embeddings (vectors.json)…" });
    const res = await fetch(vectorsUrl);
    if (!res.ok) throw new Error(`vectors.json is not available (HTTP ${res.status}), so vector SEARCH cannot run in the browser`);
    const t = performance.now();
    const v = loadVectors(R.db, (await res.json()) as VectorFile);
    R.loadMs += performance.now() - t;
    R.vectors = v;
    return v;
  })();
  vecReady.catch(() => (vecReady = null));
  return vecReady;
}

/** Strip comments and string literals, then look for clauses that write. The engine's read mode is the real guard. */
const WRITE = /\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|FOREACH|LOAD\s+CSV|IN\s+TRANSACTIONS)\b/i;
export function writeClause(q: string): string | null {
  const bare = q.replace(/\/\/[^\n]*|\/\*[\s\S]*?\*\//g, " ").replace(/'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`[^`]*`/g, "''");
  const m = bare.match(WRITE);
  return m ? m[1].toUpperCase().replace(/\s+/g, " ") : null;
}

const HIDDEN_PROPS = new Set(["embedding", "gid", "location"]);
function convert(v: unknown, gidOf: Map<number, string>): unknown {
  if (Array.isArray(v)) return v.map((x) => convert(x, gidOf));
  if (v && typeof v === "object") {
    const o = v as Record<string, unknown>;
    if (o.kind === "node" && typeof o.id === "number") {
      const props: Record<string, unknown> = {};
      for (const [k, x] of Object.entries((o.properties ?? {}) as Record<string, unknown>)) if (!HIDDEN_PROPS.has(k)) props[k] = x;
      const gid = String((o.properties as Record<string, unknown>)?.gid ?? gidOf.get(o.id) ?? `?:${o.id}`);
      return { $n: gid, labels: (o.labels as string[]) ?? [], props } satisfies RNode;
    }
    if (o.kind === "relationship" && typeof o.type === "string") {
      const s = gidOf.get(o.start_node as number) ?? `?:${o.start_node}`;
      const t = gidOf.get(o.end_node as number) ?? `?:${o.end_node}`;
      return { $r: `${o.type}:${s}->${t}`, type: o.type, s, t, props: (o.properties ?? {}) as Record<string, unknown> } satisfies RRel;
    }
    if ("srid" in o && "latitude" in o) return `point(${o.latitude}, ${o.longitude})`;
    const out: Record<string, unknown> = {};
    for (const [k, x] of Object.entries(o)) out[k] = convert(x, gidOf);
    return out;
  }
  return v;
}

self.onmessage = async (ev: MessageEvent<WorkerIn>) => {
  const m = ev.data;
  if (m.type !== "run") return;
  try {
    if (m.console) {
      const w = writeClause(m.query);
      if (w) {
        post({ type: "error", id: m.id, message: `This console is read-only: ${w} is not allowed. Use MATCH … RETURN to read the graph.` });
        return;
      }
    }
    const R = await boot(m.id, m.graphUrl);
    if (m.vectorsUrl) await bootVectors(m.id, R, m.vectorsUrl);
    post({ type: "progress", id: m.id, text: "Running the Cypher…" });
    R.db.setStatementTimeout(m.console ? 10_000 : 0);
    const t = performance.now();
    const env = JSON.parse(R.db.execute(m.query, JSON.stringify(m.params ?? {}), { readOnly: true }));
    const wallMs = performance.now() - t;
    const all: Record<string, unknown>[] = env.rows ?? [];
    const cap = m.maxRows ?? all.length;
    post({
      type: "result", id: m.id, columns: env.columns ?? [],
      rows: all.slice(0, cap).map((r) => convert(r, R.gidOf) as Record<string, unknown>),
      totalRows: all.length, error: env.error ?? null,
      engineMs: typeof env.elapsed_ms === "number" ? env.elapsed_ms : null, wallMs,
      initMs: R.initMs, loadMs: R.loadMs, counts: R.counts, vectors: R.vectors,
    });
  } catch (e) {
    post({ type: "error", id: m.id, message: (e as Error).message ?? String(e) });
  }
};
