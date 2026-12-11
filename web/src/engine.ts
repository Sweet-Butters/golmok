// One Relate WASM worker for the page: "Run live" and "Try your own Cypher" share it,
// so the engine and graph load once (on the first click, never on page load).
import type { WorkerIn, WorkerOut } from "./relate-worker";

export type RunResult = Extract<WorkerOut, { type: "result" }>;
export type RunError = Extract<WorkerOut, { type: "error" }>;
type Req = Omit<WorkerIn, "type" | "id" | "graphUrl" | "vectorsUrl">;

let worker: Worker | null = null;
let seq = 0;
let withVectors = false;
const pending = new Map<number, { progress: (t: string) => void; done: (m: RunResult | RunError) => void }>();

/** Call once at start-up: whether web/public/data/vectors.json exists. */
export function setVectors(on: boolean) { withVectors = on; }

export function runRelate(req: Req, progress: (t: string) => void = () => {}): Promise<RunResult | RunError> {
  if (!worker) {
    worker = new Worker(new URL("./relate-worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (ev: MessageEvent<WorkerOut>) => {
      const m = ev.data;
      const p = pending.get(m.id);
      if (!p) return;
      if (m.type === "progress") return p.progress(m.text);
      pending.delete(m.id);
      p.done(m);
    };
    worker.onerror = (e) => {
      for (const [id, p] of pending) p.done({ type: "error", id, message: e.message || "worker error" });
      pending.clear();
      worker?.terminate();
      worker = null;
    };
  }
  const id = ++seq;
  const base = location.href.replace(/#.*$/, "");
  return new Promise((done) => {
    pending.set(id, { progress, done });
    worker!.postMessage({
      type: "run", id, ...req,
      graphUrl: new URL("./data/graph.json", base).href,
      vectorsUrl: withVectors ? new URL("./data/vectors.json", base).href : null,
    } satisfies WorkerIn);
  });
}
