// One Relate WASM worker for the page: "Run live" and "Try your own Cypher" share it,
// so the engine and native store open once (on the first click, never on page load).
// Two stores can be open in the worker: the demo clone (default) and the opt-in "All of Seoul" subset.
import type { WorkerIn, WorkerOut } from "./relate-worker";

export type RunResult = Extract<WorkerOut, { type: "result" }>;
export type RunError = Extract<WorkerOut, { type: "error" }>;
type Req = Omit<WorkerIn, "type" | "id" | "storeUrl">;

/** Demo retains its receipts; Seoul opens the independently locked web subset. */
export type Dataset = "demo" | "seoul";
export const STORE_DIR: Record<Dataset, string> = { demo: "store/golmok", seoul: "data/seoul" };
let dataset: Dataset = "demo";
export const getDataset = () => dataset;
export function setDataset(d: Dataset) {
  if (d === dataset) return;
  dataset = d;
  window.dispatchEvent(new CustomEvent("golmok-dataset", { detail: d }));
}

let worker: Worker | null = null;
let seq = 0;
const pending = new Map<number, { progress: (t: string) => void; done: (m: RunResult | RunError) => void }>();

export function runRelate(req: Req, progress: (t: string) => void = () => {}, on: Dataset = "demo"): Promise<RunResult | RunError> {
  if (!worker) {
    worker = new Worker(new URL("./relate-worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (ev: MessageEvent<WorkerOut>) => {
      const m = ev.data;
      const p = pending.get(m.id);
      if (!p) return;
      if (m.type === "progress") return p.progress(m.text);
      pending.delete(m.id);
      if (m.type === "result" && m.store.dataset === "demo") window.dispatchEvent(new CustomEvent("relate-store", { detail: m }));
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
      storeUrl: new URL(`./${STORE_DIR[on]}/`, base).href,
    } satisfies WorkerIn);
  });
}
