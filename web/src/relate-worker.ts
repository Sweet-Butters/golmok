// Dedicated worker: runs Relate (WASM, in-memory) off the page thread.
// Loads the exported graph.json once, then re-runs the exported Cypher on request.
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { loadGraph } from "./relate-load";

export type WorkerIn = { type: "run"; id: number; graphUrl: string; query: string; params: Record<string, unknown> };
export type WorkerOut =
  | { type: "progress"; id: number; text: string }
  | {
      type: "result"; id: number;
      columns: string[]; rows: Record<string, unknown>[]; error: string | null;
      engineMs: number | null; wallMs: number; initMs: number; loadMs: number; counts: { nodes: number; relationships: number };
    }
  | { type: "error"; id: number; message: string };

let ready: Promise<{ db: RelateDb; initMs: number; loadMs: number; counts: { nodes: number; relationships: number } }> | null = null;
const post = (m: WorkerOut) => (self as unknown as Worker).postMessage(m);

function boot(id: number, graphUrl: string) {
  ready ??= (async () => {
    post({ type: "progress", id, text: "Loading Relate WASM engine…" });
    let t = performance.now();
    await init(wasmUrl);
    const db = new RelateDb(); // ":memory:" store
    const initMs = performance.now() - t;
    post({ type: "progress", id, text: "Loading graph.json into an in-memory Relate store…" });
    const g = await (await fetch(graphUrl)).json();
    t = performance.now();
    const counts = loadGraph(db, g);
    return { db, initMs, loadMs: performance.now() - t, counts };
  })();
  ready.catch(() => (ready = null));
  return ready;
}

self.onmessage = async (ev: MessageEvent<WorkerIn>) => {
  const m = ev.data;
  if (m.type !== "run") return;
  try {
    const { db, initMs, loadMs, counts } = await boot(m.id, m.graphUrl);
    post({ type: "progress", id: m.id, text: "Running the Cypher…" });
    const t = performance.now();
    const env = JSON.parse(db.execute(m.query, JSON.stringify(m.params ?? {}), { readOnly: true }));
    const wallMs = performance.now() - t;
    post({
      type: "result", id: m.id, columns: env.columns ?? [], rows: env.rows ?? [], error: env.error ?? null,
      engineMs: typeof env.elapsed_ms === "number" ? env.elapsed_ms : null, wallMs, initMs, loadMs, counts,
    });
  } catch (e) {
    post({ type: "error", id: m.id, message: (e as Error).message ?? String(e) });
  }
};
