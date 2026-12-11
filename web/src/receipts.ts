import { type Answer, type Data, type Verification, esc, linkNote, names } from "./data";

/** All optional receipt representations feed one latest-per-fact view. Fact nodes stay untouched. */
export function latestReceipts(D: Data, answer: Answer, date: string): Verification[] {
  const graph = D.graph.verifications;
  const fromGraph: Verification[] = (graph?.edges ?? []).filter(e => e.type === "VERIFIES").flatMap(e => {
    const n = graph?.nodes.find(n => n.id === e.source), p = n?.props;
    if (!p || !["confirmed", "changed", "unreachable"].includes(String(p.outcome))) return [];
    return [{ id: n!.id, factId: e.target, outcome: p.outcome as Verification["outcome"], checkedAt: String(p.checkedAt),
      checker: String(p.checker), method: String(p.method ?? ""), fieldsChecked: String(p.fieldsChecked ?? ""),
      note: String(p.note ?? ""), url: String(p.url ?? "") }];
  });
  const own = answer.verifications ?? [];
  const facts = new Set([...answer.path.nodeIds, ...own.map(v => v.factId)]);
  const latest = new Map<string, Verification>();
  for (const v of [...fromGraph, ...(D.questions.verifications ?? []), ...own]) {
    if (!facts.has(v.factId) || v.checkedAt.slice(0, 10) > date.slice(0, 10)) continue;
    const prior = latest.get(v.factId);
    const id = (x: Verification) => x.id.replace(/^Verification:/, "");
    if (!prior || v.checkedAt > prior.checkedAt || (v.checkedAt === prior.checkedAt && id(v) > id(prior))) latest.set(v.factId, v);
    else if (v.checkedAt === prior.checkedAt && id(v) === id(prior)) latest.set(v.factId, { ...prior, ...v, method: v.method ?? prior.method, fieldsChecked: v.fieldsChecked ?? prior.fieldsChecked });
  }
  return [...latest.values()].sort((a, b) => b.checkedAt.localeCompare(a.checkedAt));
}
export function excludedReceipts(D: Data, date: string): Verification[] {
  const all: Answer = { rank: 0, summaryEn: "", score: 0, sources: [],
    path: { nodeIds: D.graph.nodes.filter(n => n.label === "Event").map(n => n.id), edgeIds: [] } };
  return latestReceipts(D, all, date).filter(v => v.outcome === "changed" || v.outcome === "unreachable");
}
export function exclusionNotice(D: Data, date: string): string {
  const excluded = excludedReceipts(D, date);
  return `<details class="excluded-events"><summary>Excluded after re-check: ${excluded.length} event${excluded.length === 1 ? "" : "s"} · see stored facts</summary>
    <p>Latest changed or unreachable receipts exclude events from Tonight, course extensions and every evening-walk stop, including the start. Listings without a later check can still appear; confirm them at the official source before going.</p>
    ${excluded.map(v => {
      const fact = D.nodeById.get(v.factId);
      return `<article class="verification ${esc(v.outcome)}"><b>${esc(fact ? names(fact).en : v.factId)}</b>
        <div>${esc(v.outcome)} · checked ${esc(v.checkedAt)} · ${esc(v.factId)}</div>
        <p>${esc(v.note)}</p><div>Stored snapshot: ${esc(fact?.props?.startDate)} – ${esc(fact?.props?.endDate)} (preserved)</div>
        <a href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">See official source ↗</a>${linkNote(v.url)}</article>`;
    }).join("")}</details>`;
}
export function changedWarning(D: Data, answer: Answer, date: string) {
  const changed = latestReceipts(D, answer, date).filter(v => v.outcome === "changed" && D.nodeById.get(v.factId)?.label === "Event");
  return changed.map(v => `<div class="changed-warning" role="alert"><b>Re-check found the official page changed — verify before going</b><div>${esc(v.note)}</div></div>`).join("");
}
export function receiptCards(D: Data, answer: Answer, date: string) {
  const receipts = latestReceipts(D, answer, date);
  if (!receipts.length) return "";
  return `<h4>Latest official-page checks</h4>${receipts.map(v => {
    const fact = D.nodeById.get(v.factId);
    return `<article class="verification ${esc(v.outcome)}"><div><b>${esc(v.outcome)}${v.outcome === "confirmed" ? " · title & dates only" : ""}</b> · ${esc(fact ? names(fact).en : v.factId)}</div>
      <div class="verification-meta">${esc(v.checkedAt)} · checker: ${esc(v.checker)} · ${esc(v.method ?? "")}</div>
      <div class="verification-scope">Fields checked: ${esc(v.fieldsChecked || "scope not recorded")}. This check does not cover the schedule, fee, location or opening hours. The original source retrieval date stays unchanged.</div>
      <p>${esc(v.note)}</p><a href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">Official source ↗</a>${linkNote(v.url)}</article>`;
  }).join("")}`;
}
