// Opens the committed Relate-native clone read-only in OPFS, off the page thread.
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { loadGraph, addSearchIndexes, loadVectors, type VectorFile } from "./relate-load";
import { seedOpfsStore, OpfsUnavailable } from "./opfs-seed";

export interface StoreLock {
  relate_version: string; rl_sha256: string; checkpoint_lsn: number; nodes: number; relationships: number;
  files: { path: string; bytes: number; sha256: string }[];
  query_export: { path: string; sha256: string };
}
export type StoreMode = { dataset: "demo" | "seoul"; rl_sha256: string; checkpoint_lsn: number; opened: "opfs" | "fallback"; reason?: string };

export type WorkerIn = {
  type: "run"; id: number; storeUrl: string;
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
      store: StoreMode;
    }
  | { type: "error"; id: number; message: string };

interface Ready {
  db: RelateDb; initMs: number; loadMs: number; counts: { nodes: number; relationships: number };
  gidOf: Map<number, string>; vectors: { loaded: number; indexes: string[] } | null;
  store: StoreMode;
}
const stores = new Map<string, Promise<Ready>>();
let engineReady: Promise<unknown> | null = null;
const post = (m: WorkerOut) => (self as unknown as Worker).postMessage(m);

async function json(url: string) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Store request failed: ${res.status} ${url}`);
  return res.json();
}
async function storeFiles(storeUrl: string, lock: StoreLock) {
  return Promise.all(lock.files.map(async f => {
    if (!/^(manifest\.json|graph\.json|wal\/[\w.-]+\.log)$/.test(f.path)) throw new Error("Unexpected native store path");
    const res = await fetch(new URL(f.path, storeUrl));
    if (!res.ok) throw new Error(`Native store file unavailable: ${f.path}`);
    const buffer = await res.arrayBuffer(), bytes = new Uint8Array(buffer);
    const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", buffer))].map(x => x.toString(16).padStart(2, "0")).join("");
    if (hash !== f.sha256 || bytes.length !== f.bytes) throw new Error(`Native store checksum mismatch: ${f.path}`);
    return { path: f.path, bytes };
  }));
}
function execute(db: RelateDb, query: string) {
  const env = JSON.parse(db.execute(query, null, { readOnly: true }));
  if (env.error) throw new Error(env.error);
  return env;
}
function boot(id: number, storeUrl: string) {
  const cached = stores.get(storeUrl);
  if (cached) return cached;
  const ready = (async () => {
    post({ type: "progress", id, text: "Loading the Relate WASM engine…" });
    let t = performance.now();
    engineReady ??= init({ module_or_path: wasmUrl });
    await engineReady;
    const initMs = performance.now() - t;
    t = performance.now();
    const lock: StoreLock = await json(new URL("store.lock.json", storeUrl).href);
    if (lock.relate_version !== "1.6.0") throw new Error("Native OPFS store requires Relate 1.6.0");
    let db: RelateDb;
    let vectors: Ready["vectors"] = null;
    const dataset = new URL(storeUrl).pathname.endsWith("/data/seoul/") ? "seoul" : "demo";
    const store: StoreMode = { dataset, rl_sha256: lock.rl_sha256, checkpoint_lsn: lock.checkpoint_lsn, opened: "opfs" };
    try {
      post({ type: "progress", id, text: "Seeding the checksum-verified Relate clone into OPFS…" });
      const files = await storeFiles(storeUrl, lock);
      for (let attempt = 0; ; attempt++) {
        const name = `golmok-${lock.rl_sha256.slice(0, 8)}-${crypto.randomUUID().slice(0, 8)}`;
        await seedOpfsStore(name, files);
        try { db = await RelateDb.open(`opfs://${name}`, true); break; }
        catch (e) { if (attempt === 0 && /storage locked/i.test(String(e))) continue; throw e; }
      }
    } catch (e) {
      if (!(e instanceof OpfsUnavailable)) throw e;
      if (dataset === "seoul") throw new Error("All of Seoul requires browser storage (OPFS). Enable storage or use Demo (with receipts).");
      store.opened = "fallback";
      store.reason = e.message;
      post({ type: "progress", id, text: "fallback: rebuilt from export (OPFS unavailable)…" });
      db = new RelateDb();
      const g = await json(new URL("../../data/graph.json", storeUrl).href);
      loadGraph(db, { nodes: [...g.nodes, ...(g.verifications?.nodes ?? [])], edges: [...g.edges, ...(g.verifications?.edges ?? [])] });
      addSearchIndexes(db);
      // Fallback only: the native clone already contains its embeddings and indexes.
      vectors = loadVectors(db, await json(new URL("../../data/vectors.json", storeUrl).href) as VectorFile);
    }
    const counts = { nodes: execute(db, "MATCH (n) RETURN count(n) AS c").rows[0].c,
      relationships: execute(db, "MATCH ()-[r]->() RETURN count(r) AS c").rows[0].c };
    if (counts.nodes !== lock.nodes || counts.relationships !== lock.relationships) throw new Error("Opened store counts differ from the locked clone");
    const loadMs = performance.now() - t;
    const env = execute(db, "MATCH (n) RETURN id(n) AS i, labels(n)[0] + ':' + n.id AS g");
    const gidOf = new Map<number, string>((env.rows ?? []).map((r: { i: number; g: string }) => [r.i, r.g]));
    return { db, initMs, loadMs, counts, gidOf, vectors, store };
  })();
  stores.set(storeUrl, ready);
  ready.catch(() => stores.delete(storeUrl));
  return ready;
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
      const gid = gidOf.get(o.id) ?? `?:${o.id}`;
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
    const R = await boot(m.id, m.storeUrl);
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
      initMs: R.initMs, loadMs: R.loadMs, counts: R.counts, vectors: R.vectors, store: R.store,
    });
  } catch (e) {
    post({ type: "error", id: m.id, message: (e as Error).message ?? String(e) });
  }
};
