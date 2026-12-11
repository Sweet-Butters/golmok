import { type Answer, type Data, type Verification, esc, names } from "./data";

/** All optional receipt representations feed one latest-per-fact view. Fact nodes stay untouched. */
export function latestReceipts(D: Data, answer: Answer, date: string): Verification[] {
  const graph = D.graph.verifications;
  const fromGraph: Verification[] = (graph?.edges ?? []).filter(e => e.type === "VERIFIES").flatMap(e => {
    const n = graph?.nodes.find(n => n.id === e.source), p = n?.props;
    if (!p || !["confirmed", "changed", "unreachable"].includes(String(p.outcome))) return [];
    return [{ id: n!.id, factId: e.target, outcome: p.outcome as Verification["outcome"], checkedAt: String(p.checkedAt),
      checker: String(p.checker), method: String(p.method ?? ""), note: String(p.note ?? ""), url: String(p.url ?? "") }];
  });
  const own = answer.verifications ?? [];
  const facts = new Set([...answer.path.nodeIds, ...own.map(v => v.factId)]);
  const latest = new Map<string, Verification>();
  for (const v of [...fromGraph, ...(D.questions.verifications ?? []), ...own]) {
    if (!facts.has(v.factId) || v.checkedAt.slice(0, 10) > date.slice(0, 10)) continue;
    const prior = latest.get(v.factId);
    if (!prior || v.checkedAt > prior.checkedAt) latest.set(v.factId, v);
    else if (v.checkedAt === prior.checkedAt) latest.set(v.factId, { ...prior, ...v, method: v.method ?? prior.method });
  }
  return [...latest.values()].sort((a, b) => b.checkedAt.localeCompare(a.checkedAt));
}
export function changedWarning(D: Data, answer: Answer, date: string) {
  const changed = latestReceipts(D, answer, date).filter(v => v.outcome === "changed" && D.nodeById.get(v.factId)?.label === "Event");
  return changed.map(v => `<div class="changed-warning" role="alert"><b>Re-check found the official page changed — verify before going</b><div>${esc(v.note)}</div></div>`).join("");
}
export function receiptCards(D: Data, answer: Answer, date: string) {
  const receipts = latestReceipts(D, answer, date);
  if (!receipts.length) return "";
  return `<h4>Latest re-check per fact</h4>${receipts.map(v => {
    const fact = D.nodeById.get(v.factId);
    return `<article class="verification ${esc(v.outcome)}"><div><b>${esc(v.outcome)}</b> · ${esc(fact ? names(fact).en : v.factId)}</div>
      <div class="verification-meta">${esc(v.checkedAt)} · checker: ${esc(v.checker)} · ${esc(v.method ?? "")}</div>
      <p>${esc(v.note)}</p><a href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">Official source ↗</a></article>`;
  }).join("")}`;
}
