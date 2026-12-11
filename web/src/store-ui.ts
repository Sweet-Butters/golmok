import { type Data, esc } from "./data";
import { runRelate, STORE_DIR, type Dataset, type RunResult } from "./engine";
import type { StoreLock, StoreMode } from "./relate-worker";

export const storeWording = "The browser opens a Relate-native clone of data/golmok.rl (made by relate clone, same checkpoint LSN, sha256-locked to the committed file) from OPFS with RelateDb.open.";
export const modeText = (s: StoreMode) => s.opened === "opfs"
  ? `Relate store cloned from data/golmok.rl · OPFS · LSN ${s.checkpoint_lsn} · sha256 ${s.rl_sha256.slice(0, 12)}`
  : `fallback: rebuilt from export · ${s.reason ?? "OPFS unavailable"}`;
export const canonical = (v: unknown): string => JSON.stringify(v, (_k, x) => x && typeof x === "object" && !Array.isArray(x)
  ? Object.fromEntries(Object.entries(x).sort(([a], [b]) => a.localeCompare(b))) : x);
export interface QueryExport { file: string; cypher: string; params: Record<string, unknown>; columns: string[]; rows: Record<string, unknown>[] }
export async function queryExports(dataset: Dataset = "demo"): Promise<QueryExport[]> {
  const dir = STORE_DIR[dataset];
  const lockRes = await fetch(`./${dir}/store.lock.json`);
  if (!lockRes.ok) throw new Error("Store lock unavailable");
  const lock: StoreLock = await lockRes.json();
  if (lock.query_export.path !== "queries.json") throw new Error("Unexpected query export path");
  const res = await fetch(`./${dir}/${lock.query_export.path}`);
  if (!res.ok) throw new Error("Query export unavailable");
  const buffer = await res.arrayBuffer();
  const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", buffer))].map(x => x.toString(16).padStart(2, "0")).join("");
  if (hash !== lock.query_export.sha256) throw new Error("Query export checksum mismatch");
  return JSON.parse(new TextDecoder().decode(buffer)).queries;
}
export async function mountStoreUi(root: HTMLElement, D: Data) {
  root.innerHTML = `<button class="btn verify-store">Verify query parity</button><details class="store-info"><summary>Browser store details</summary><span class="badge store-badge">store: loading lock…</span></details><div class="store-verdict" role="status" aria-live="polite"></div>`;
  const badge = root.querySelector<HTMLElement>(".store-badge")!;
  try {
    const response = await fetch("./store/golmok/store.lock.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const lock: StoreLock = await response.json();
    badge.textContent = `store: relate clone of data/golmok.rl · LSN ${lock.checkpoint_lsn} · sha256 ${lock.rl_sha256.slice(0, 12)} · not opened yet`;
  } catch (e) { badge.textContent = `store lock unavailable: ${String(e)}`; }
  window.addEventListener("relate-store", ((e: CustomEvent<RunResult>) => {
    badge.textContent = `store: ${modeText(e.detail.store)}`;
    badge.dataset.mode = e.detail.store.opened;
  }) as EventListener);
  const button = root.querySelector<HTMLButtonElement>(".verify-store")!;
  const verdict = root.querySelector<HTMLElement>(".store-verdict")!;
  button.onclick = async () => {
    button.disabled = true;
    verdict.textContent = "Comparing all four displayed questions with the CLI export…";
    verdict.dataset.state = "running";
    const results: string[] = [];
    try {
      const exported = await queryExports();
      for (const q of D.questions.questions) {
        const expected = exported.find(x => q.cypher.includes(x.file));
        if (!expected || canonical(q.params) !== canonical(expected.params)) throw new Error(`Missing matching query export: ${q.id}`);
        const m = await runRelate({ query: q.cypher, params: q.params ?? {} });
        if (m.type === "error" || m.error) throw new Error(m.type === "error" ? m.message : m.error!);
        const same = canonical(m.columns) === canonical(expected.columns) && canonical(m.rows) === canonical(expected.rows) && m.totalRows === q.answers.length;
        results.push(`${q.title}: ${m.totalRows} browser / ${q.answers.length} export · ${same ? "identical rows" : "MISMATCH"}`);
        if (!same) throw new Error(`Rows differ: ${q.title}`);
      }
      verdict.dataset.state = "passed";
      verdict.innerHTML = `<b>✓ Verified: all ${results.length} displayed questions match the export, including every row and its order.</b><br>Query parity only; this does not verify current event availability.<br>${results.map(esc).join("<br>")}`;
    } catch (e) {
      verdict.dataset.state = "failed";
      verdict.innerHTML = `<b>Verification failed: ${esc(String(e))}</b><br>${results.map(esc).join("<br>")}`;
    } finally { button.disabled = false; }
  };
}
