import "./style.css";
import {
  type Data, type Question, type Answer, type Verification, type SessionStep, type SourceRef, type GNode, type BenchArm, type Bench,
  loadData, walkOf, ageDays, STALE_DAYS, LABEL_ORDER, colorOf, esc, fieldList, prettyField, names, yearsOf, sinceOf, hopText, linkNote,
} from "./data";
import { highlightCypher } from "./cypher";
import { GraphView, type ReplayScene } from "./graph";
import { MapView } from "./map";
import { getDataset, runRelate } from "./engine";
import { mountConsole } from "./console";
import { mountDatasets } from "./seoul";
import { placeBlurb } from "./places";
import { mountStoreUi, modeText, storeWording } from "./store-ui";
import { changedWarning, receiptCards, exclusionNotice, excludedReceipts, latestReceipts } from "./receipts";

const app = document.getElementById("app")!;
const fmt = new Intl.NumberFormat("en-US");

const TAGLINE = "Find an evening in Seoul, in English.";
const REPO = "https://github.com/Sweet-Butters/golmok";

let D: Data;
let graph: GraphView;
let map: MapView;
let curQ: Question;
let curA: Answer | null = null;
let auditAll = false;
let cx: { resize: () => void; load: (id: string) => void } | null = null;

function fmtTime(iso: string) {
  const d = new Date(iso);
  if (isNaN(+d)) return iso;
  return d.toLocaleString("en-GB", { timeZone: "Asia/Seoul", year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" }) + " KST";
}
/** Re-check period in days for a source: sources[].recheckDays, else the Source node's props.recheckDays, else 30. */
let srcNodeByUrl: Map<string, GNode> | null = null;
function sourceNode(url: string): GNode | undefined {
  srcNodeByUrl ??= new Map(D.graph.nodes.filter((n) => n.label === "Source" && typeof n.props?.url === "string").map((n) => [n.props!.url as string, n]));
  return srcNodeByUrl.get(url);
}
const recheckOf = (s: SourceRef) => {
  const r = (s as unknown as Record<string, unknown>).recheckDays ?? sourceNode(s.url)?.props?.recheckDays;
  return typeof r === "number" && r > 0 ? r : STALE_DAYS;
};
const sourceKind = (s: SourceRef) => {
  const k = (s as unknown as Record<string, unknown>).kind ?? sourceNode(s.url)?.props?.kind;
  return typeof k === "string" ? k : null;
};

/** The date the questions are asked for: a query parameter, not "today". */
function demoDate(): string {
  const p = D.questions.questions[0]?.params?.date;
  const md = D.meta.demoDate ?? D.meta.asOfDate;
  return (typeof md === "string" ? md : null) ?? (typeof p === "string" ? p : null) ?? D.meta.builtAt.slice(0, 10);
}
/** When the source records were retrieved, from SOURCED_FROM.retrievedOn (meta.snapshotDate wins for events). */
function snapshotDates(): { events: string | null; places: string | null } {
  const ev: string[] = [], pl: string[] = [];
  for (const e of D.graph.edges) {
    if (e.type !== "SOURCED_FROM" || typeof e.props?.retrievedOn !== "string") continue;
    const L = e.source.slice(0, e.source.indexOf(":"));
    (L === "Event" ? ev : L === "Place" ? pl : []).push(e.props.retrievedOn as string);
  }
  ev.sort(); pl.sort();
  const month = (d: string) => new Date(d + "T00:00:00Z").toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
  const snapMeta = typeof D.meta.snapshotDate === "string" ? D.meta.snapshotDate : null;
  return {
    events: snapMeta ?? ev[ev.length - 1] ?? null,
    places: pl.length ? (month(pl[0]) === month(pl[pl.length - 1]) ? month(pl[0]) : `${month(pl[0])} – ${month(pl[pl.length - 1])}`) : null,
  };
}
function fmtDay(d: string) {
  const t = new Date(d.slice(0, 10) + "T00:00:00Z");
  return isNaN(+t) ? d : t.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}
/** English-first name, an "MT" badge for machine translation, and the Korean original beside it. */
function nameHtml(n: GNode, enFallback?: string, howHint?: unknown): string {
  const nm = names(n);
  const en = !n.props?.nameEn && enFallback ? enFallback : nm.en;
  // an answer may say how its English label was made (answers[].nameEnSource.{event,venue,place})
  const hint = typeof howHint === "string" ? howHint.toLowerCase() : "";
  const how = nm.how ?? (/machine|translat/.test(hint) ? "mt" : /romani[sz]/.test(hint) ? "rom" : null);
  const rom = how === "rom" || (!how && !n.props?.nameEn && n.label === "Event");
  return `<span class="nm${rom ? " rom" : ""}"${rom ? ` title="Romanized from the Korean; no official English name in the source"` : ""}>${esc(en)}</span>` +
    (how === "mt" ? `<abbr class="mt" title="Machine-translated from the Korean name. The Korean original is the name in the public record.">MT</abbr>` : "") +
    (nm.ko ? `<span class="ko" lang="ko">${esc(nm.ko)}</span>` : "");
}
/** Where a Place (its Area) or a Venue / Event (the venue's District) is, as a muted line for visitors; "" if unknown. */
let whereIdx: Map<string, string> | null = null;
function whereName(n: GNode): string | null {
  if (!whereIdx) {
    whereIdx = new Map();
    for (const e of D.graph.edges) if (e.type === "IN_AREA" || e.type === "IN_DISTRICT" || e.type === "HELD_AT") whereIdx.set(`${e.type}:${e.source}`, e.target);
  }
  const via = (id: string, type: string) => whereIdx!.get(`${type}:${id}`);
  const venueId = n.label === "Event" ? via(n.id, "HELD_AT") : n.label === "Venue" ? n.id : undefined;
  const target = n.label === "Place" ? via(n.id, "IN_AREA") : venueId ? via(venueId, "IN_DISTRICT") : undefined;
  const t = target ? D.nodeById.get(target) : undefined;
  return t ? names(t).en : null;
}
function whereHtml(n: GNode | undefined): string {
  const name = n ? whereName(n) : null;
  const blurb = placeBlurb(name);
  return name && blurb ? `<span class="where">${esc(name)} · ${esc(blurb)}</span>` : "";
}
/** "licensed in 1973 (city business licence)" */
function sinceHtml(n: GNode): string {
  const yrs = yearsOf(n), since = sinceOf(n);
  const yr = since ? since.slice(0, 4) : null;
  if (!yr && yrs == null) return "";
  const t = yr ? `licensed in ${yr}${yrs != null ? ` · ${yrs} yrs` : ""}` : `${yrs} yrs since licensing`;
  return ` <span class="since" title="From the business licence date in the city's public licence record (LOCALDATA)${since ? `: ${esc(since)}` : ""}. A licence date does not prove the restaurant has been open ever since.">${esc(t)} <span class="since-src">(city business licence)</span></span>`;
}
/** Plain-English age of a source against its re-check period, with the details in a tooltip. */
function ageHtml(s: SourceRef, ref: string): { due: boolean; html: string } {
  const age = ageDays(s.retrievedOn, ref), lim = recheckOf(s);
  const kind = sourceKind(s) ?? "this source";
  const due = age > lim;
  const tip = `Retrieved ${s.retrievedOn}, ${age} days before the question date. Golmok re-checks ${kind}s every ${lim} days${due ? ", so confirm this one on the linked page before relying on it" : ""}.`;
  return { due, html: `<span class="flag ${due ? "warn" : "ok"}" title="${esc(tip)}">Source snapshot: ${age} days old · ${due ? "re-check other fields" : "within source period"}</span>` };
}

/* ---------- coverage ---------- */
function renderCoverage() {
  const box = app.querySelector(".coverage");
  if (!box) return;
  const by = D.meta.counts.byLabel ?? {};
  const count = (L: string) => by[L] ?? D.graph.nodes.filter((n) => n.label === L).length;
  const districtOf = new Map(D.graph.edges.filter((e) => e.type === "PART_OF").map((e) => [e.source, e.target]));
  const areas = D.graph.nodes.filter((n) => n.label === "Area").map((a) => {
    const d = districtOf.get(a.id) ?? "";
    return { name: names(a).en, seoul: !d || /-gu$/.test(d) };
  });
  const inSeoul = areas.filter((a) => a.seoul).map((a) => a.name);
  const outside = areas.filter((a) => !a.seoul).map((a) => a.name);
  const nearMax = Math.max(0, ...D.graph.edges.filter((e) => e.type === "NEAR" && typeof e.props?.meters === "number").map((e) => e.props!.meters as number));
  const snap = snapshotDates();
  const cov = (D.meta.coverage ?? {}) as Record<string, unknown>;
  const covStr = (k: string) => (typeof cov[k] === "string" && cov[k] ? (cov[k] as string) : null);
  const nearM = typeof cov.nearMaxMeters === "number" ? cov.nearMaxMeters : nearMax;
  box.innerHTML = `
    <h3>What this demo covers</h3>
    <ul class="cov in">
      <li><b>Seoul only.</b> ${fmt.format(count("Event"))} event listings from Seoul Open Data${snap.events ? `, snapshot of ${esc(fmtDay(snap.events))}` : ""}</li>
      <li><b>${fmt.format(count("Place"))}</b> restaurants and sights from public licence and tourism records in ${covStr("restaurantAreas") ? esc(covStr("restaurantAreas")) : `${esc(inSeoul.join(", "))}${outside.length ? ` (plus ${esc(outside.join(", "))}, outside Seoul)` : ""}`}</li>
      <li>Walking distances${nearM ? ` up to ${fmt.format(nearM)} m` : ""}, and the source and retrieval date of every fact</li>
    </ul>
    <h3>What to check before going</h3>
    <ul class="cov out">
      <li>${covStr("notInGraph") ? esc(covStr("notInGraph")!.replace(/^./, (c) => c.toUpperCase())) : "Opening hours, menus, prices or reservations"}: the agent answers “unknown”</li>
      <li>Restaurants and sights outside those neighbourhoods, and anything outside Seoul${covStr("region") && /\(/.test(covStr("region")!) ? ` <span class="muted">(${esc(covStr("region")!.replace(/^[^(]*\(|\)$/g, ""))})</span>` : ""}</li>
      <li>Anything newer than the snapshot: check the listing's link before you go</li>
    </ul>`;
}

/* ---------- hero: what the agent tells a visitor ---------- */
/** The top answer of the first question, in the words a visitor reads. Every fact is a field of that exported row. */
function renderAgentSays() {
  const box = app.querySelector<HTMLElement>(".agent-says");
  if (!box) return;
  const q = D.questions.questions.find((x) => x.id === "tonight") ?? D.questions.questions[0];
  const a = q?.answers.find(a => !latestReceipts(D, a, String(q.params?.date ?? demoDate()))
    .some(v => D.nodeById.get(v.factId)?.label === "Event" && v.outcome !== "confirmed"));
  const ev = a && firstOf(a, "Event"), place = a && firstOf(a, "Place"), venue = a && firstOf(a, "Venue");
  if (!q || !a || !ev || !place) { box.remove(); app.querySelector(".hero")?.classList.add("solo"); return; }
  const A = a as unknown as Record<string, unknown>;
  const L = (A.labelsEn ?? {}) as Record<string, string | undefined>;
  const near = a.path.edgeIds.map((id) => D.edgeById.get(id)).find((e) => e?.type === "NEAR");
  const walkMin = typeof near?.props?.walkMin === "number" ? (near.props.walkMin as number) : null;
  const meters = typeof near?.props?.meters === "number" ? (near.props.meters as number) : null;
  const since = sinceOf(place)?.slice(0, 4) ?? null;
  const kind = L.kind ?? (typeof ev.props?.kind === "string" ? (ev.props.kind as string) : "event");
  const free = ev.props?.free === true;
  const sch = (A.schedule ?? {}) as Record<string, unknown>;
  const until = typeof sch.runsUntil === "string" && sch.runsUntil !== "?" ? sch.runsUntil : null;
  const venueEn = L.venue ?? (venue ? names(venue).en : null);
  const placeEn = L.place ?? names(place).en;
  const evSrc = a.sources.find((s) => (s as unknown as Record<string, unknown>).forNode === ev.id) ?? a.sources[0];
  const plSrc = a.sources.find((s) => (s as unknown as Record<string, unknown>).forNode === place.id);
  const official = typeof ev.props?.officialUrl === "string" ? (ev.props.officialUrl as string) : null;
  const day = typeof q.params?.date === "string" ? fmtDay(q.params.date as string) : "";
  const link = (href: string, text: string, cls = "") => `<a class="${cls}" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${text}</a>`;
  const Kind = kind.charAt(0).toUpperCase() + kind.slice(1);
  box.innerHTML = `
    <div class="as-k">An evening from the public records <span class="muted">· ${esc(day)}</span>${day ? ` <span class="demo-day" title="Answers use a fixed date so you can reproduce them.">fixed demo date, not today</span>` : ""}</div>
    <p class="as-text">For this demo date, the snapshot lists ${free ? `a free ${esc(kind)}` : `${esc(Kind)}`} tonight at <b>${esc(venueEn ?? "the venue")}</b>${until ? `, until ${esc(until)}` : ""}.
      <b>${esc(placeEn)}</b>${since ? `, a restaurant licensed in ${esc(since)},` : ""} is ${walkMin != null ? `an estimated ${walkMin}-minute walk` : "a short walk"} away${meters != null ? ` (${fmt.format(meters)} m)` : ""}.
      Opening hours aren't in the public record, so check before you go.</p>
    ${(() => { const w = whereHtml(venue ?? ev) || whereHtml(place); return w ? `<p class="as-where">${w}</p>` : ""; })()}
    <div class="as-path" role="img" aria-label="${esc(`${free ? "Free " : ""}${kind}, ${walkMin ?? "?"} min walk, ${placeEn} since ${since ?? "?"}, event listed by ${evSrc?.publisher ?? "a public listing"}, licence from ${plSrc?.publisher ?? "the licence record"}`)}">
      ${evSrc ? link(evSrc.url, `<i class="shape pentagon"></i><span>${esc(evSrc.publisher.replace(/ Plaza$/, ""))}<small>event listing ↗</small></span>`, "ap-node src") + `<span class="ap-link src-link"><span class="ap-lab">lists</span></span>` : ""}
      <span class="ap-node ev"><i class="shape diamond"></i><span>${free ? "Free " : ""}${esc(kind)}<small>tonight${until ? ` · until ${esc(until)}` : ""}</small></span></span>
      <span class="ap-link"><span class="ap-walk">${walkMin != null ? `${walkMin} min walk` : "walk"}</span></span>
      <span class="ap-node pl"><i class="shape circle"></i><span>${esc(placeEn)}<small>${since ? `licensed ${esc(since)}` : "old restaurant"}</small></span></span>
      ${plSrc ? `<span class="ap-link src-link"><span class="ap-lab">licence from</span></span>` + link(plSrc.url, `<i class="shape pentagon"></i><span>${esc(plSrc.publisher.replace(/ \(.*\)$/, ""))}<small>licence record ↗</small></span>`, "ap-node src") : ""}
    </div>
    <div class="as-src">Sources:
      ${evSrc ? link(evSrc.url, `${esc(evSrc.publisher)}`) + ` <span class="muted">event listing, retrieved ${esc(fmtDay(evSrc.retrievedOn))}</span>${linkNote(evSrc.url)}` : ""}
      ${official ? ` · ${link(official, "the event's page")} <span class="muted">(Seoul culture portal)</span>${linkNote(official)}` : ""}
      ${plSrc ? ` · ${link(plSrc.url, esc(plSrc.publisher.replace(/ \(.*\)$/, "")))} <span class="muted">licence record file, ${esc(fmtDay(plSrc.retrievedOn))}</span>${linkNote(plSrc.url)}` : ""}
    </div>
    ${receiptCards(D, a, String(q.params?.date ?? demoDate()))}
    ${exclusionNotice(D, String(q.params?.date ?? demoDate()))}
    <div class="as-foot"><a href="#q=${esc(q.id)}" class="as-see">▶ Follow this path in the graph</a>
      <span class="muted">Written from the top row of <span class="mono">${esc(String((q as unknown as Record<string, unknown>).queryFile ?? q.cypher.match(/queries\/[\w.-]+\.cypher/)?.[0] ?? q.id))}</span>; every fact is a field of that row.</span></div>`;
  box.querySelector(".as-see")?.addEventListener("click", (e) => {
    e.preventDefault();
    if (curQ.id !== q.id) selectQuestion(q.id);
    selectAnswer(a);
    document.getElementById("explore")?.scrollIntoView({ behavior: "smooth" });
  });
}

/* ---------- hero: the receipt changed the route ---------- */
/** "After" is the exported walk-chain row (05, receipts applied). "Before" is the same leg rule over the exported NEAR
 *  edges with the receipt-excluded event allowed as the middle stop. Nothing is shown if either cannot be derived. */
function renderReroute() {
  const box = app.querySelector<HTMLElement>(".reroute");
  if (!box) return;
  const q = D.questions.questions.find((x) => x.id === "walk_chain");
  const date = String(q?.params?.date ?? demoDate());
  const after = q?.answers.find((a) => a.path.nodeIds.filter((id) => D.nodeById.get(id)?.label === "Event").length === 3);
  const A = after as unknown as Record<string, unknown> | undefined;
  const afterMin = Array.isArray(A?.legMinutes) ? (A!.legMinutes as number[]).reduce((s, x) => s + x, 0) : null;
  const ex = excludedReceipts(D, date)[0];
  if (!q || !after || afterMin == null || !ex) { box.remove(); return; }
  const ids = after.path.nodeIds, start = ids[0], end = ids[ids.length - 1], via = ids[2];
  const maxWalk = Number(q.params?.maxWalkMin ?? 10), minYears = 30;
  const near = new Map<string, number>();
  for (const e of D.graph.edges) if (e.type === "NEAR" && typeof e.props?.walkMin === "number") near.set(`${e.source}>${e.target}`, e.props.walkMin as number);
  const leg = (a: string, b: string) => {
    let best: number | null = null, via: string | null = null;
    for (const [k, w] of near) {
      const [s, r] = k.split(">");
      if (s !== a || w > maxWalk) continue;
      const w2 = near.get(`${b}>${r}`);
      const yrs = D.nodeById.get(r)?.props?.yearsInBusiness;
      if (w2 == null || w2 > maxWalk || typeof yrs !== "number" || yrs < minYears) continue;
      if (best == null || w + w2 < best) { best = w + w2; via = r; }
    }
    return best == null ? null : { min: best, via: via! };
  };
  const g1 = leg(start, ex.factId), g2 = leg(ex.factId, end);
  const l1 = g1?.min ?? null, l2 = g2?.min ?? null;
  if (g1 == null || g2 == null || l1 == null || l2 == null || l1 + l2 >= afterMin) { box.remove(); return; }
  const nm = (id: string) => { const n = D.nodeById.get(id); return n ? names(n).en : id; };
  const short = (t: string) => t.match(/^\[([^\]]+)\]/)?.[1] ?? t.replace(/^2026 /, "");
  const scene = replayScene(ids, after.path.edgeIds, [start, g1.via, ex.factId, g2.via, end], ex, short, nm);
  box.innerHTML = `<b class="rr-k">An official-page check changed the route</b>
    <span class="rr-line">${esc(short(nm(start)))} → ${esc(short(nm(end)))}:
      <s title="Snapshot route via the event whose official page now disagrees">${l1 + l2} min</s> → <b class="rr-new">${afterMin} min</b>
      via ${esc(short(nm(via)))}</span>
    <span class="rr-why">${esc(short(nm(ex.factId)))} dropped after its official page changed (page dates: ${esc(ex.note.match(/\d{4}-\d{2}-\d{2}\s*~\s*\d{4}-\d{2}-\d{2}/)?.[0] ?? "disagrees")}); estimated walking time. The original listing stays visible.</span>
    <span class="rr-acts">${scene ? `<button type="button" class="btn rr-play">▶ Replay the re-check</button>` : ""}<a href="#q=walk_chain" class="rr-see">Follow the changed route ▸</a></span>`;
  box.querySelector(".rr-see")?.addEventListener("click", (e) => {
    e.preventDefault();
    if (curQ.id !== q.id) selectQuestion(q.id);
    selectAnswer(after);
    document.getElementById("explore")?.scrollIntoView({ behavior: "smooth" });
  });
  if (scene) box.querySelector(".rr-play")?.addEventListener("click", () => {
    if (curQ.id !== q.id) selectQuestion(q.id);
    startReplay(scene, l1 + l2, afterMin, short(nm(start)), short(nm(end)));
  });
}

/** Scene for the replay: the before route uses the same exported NEAR edges as the 23-minute figure above;
 *  the receipt is the exported Verification node and its VERIFIES edge. Returns null if any piece is missing. */
function replayScene(afterIds: string[], afterEdges: string[], beforeIds: string[], ex: Verification, short: (t: string) => string, nm: (id: string) => string): ReplayScene | null {
  const beforeEdges: string[] = [];
  for (let i = 0; i + 1 < beforeIds.length; i++) {
    const [a, b] = [beforeIds[i], beforeIds[i + 1]];
    const id = [`NEAR:${a}->${b}`, `NEAR:${b}->${a}`].find((x) => D.edgeById.has(x));
    if (!id) return null;
    beforeEdges.push(id);
  }
  const vg = D.graph.verifications;
  const vn = vg?.nodes.find((n) => n.id === ex.id || n.id === `Verification:${ex.id}`);
  const ve = vg?.edges.find((e) => e.type === "VERIFIES" && e.source === vn?.id && e.target === ex.factId);
  if (!vn || !ve) return null;
  const labels: Record<string, string> = {};
  for (const id of [...beforeIds, ...afterIds]) labels[id] = short(nm(id));
  return {
    before: { nodeIds: beforeIds, edgeIds: beforeEdges }, after: { nodeIds: afterIds, edgeIds: afterEdges },
    dropped: ex.factId, labels,
    receipt: { id: vn.id, edgeId: ve.id, label: `Verification · ${ex.outcome}`, full: `${vn.id}\n${ex.checkedAt} · ${ex.note}`, edgeLabel: `VERIFIES · ${ex.outcome}` },
  };
}

/* ---------- replay controls: Before → receipt → After on the graph panel ---------- */
let rpTimers: number[] = [];
function stopReplayTimers() { rpTimers.forEach((t) => window.clearTimeout(t)); rpTimers = []; }
function startReplay(sc: ReplayScene, beforeMin: number, afterMin: number, from: string, to: string) {
  const panel = app.querySelector<HTMLElement>(".gpanel")!;
  let bar = panel.querySelector<HTMLElement>(".rp-bar");
  if (!bar) {
    bar = document.createElement("div");
    bar.className = "rp-bar";
    bar.setAttribute("aria-live", "polite");
    panel.insertBefore(bar, panel.querySelector("#cy"));
  }
  bar.innerHTML = `<span class="rp-route">${esc(from)} → ${esc(to)}</span>
    <span class="rp-min"><b>${beforeMin}</b> min</span><span class="rp-stage"></span>
    <span class="rp-acts"><button type="button" class="btn rp-reset">Reset</button><button type="button" class="btn rp-close" aria-label="Close the replay">✕</button></span>`;
  const stage = bar.querySelector<HTMLElement>(".rp-stage")!, num = bar.querySelector<HTMLElement>(".rp-min b")!;
  const toast = (on: boolean) => {
    let t = document.querySelector<HTMLElement>(".rp-toast");
    if (!t) { t = document.createElement("div"); t.className = "rp-toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = `Official-page re-check: listing disagreed → route recomputed, ${beforeMin} → ${afterMin} min. Original record kept.`;
    t.classList.toggle("on", on);
  };
  const set = (k: 0 | 1 | 2) => {
    graph.replayStage(k);
    bar!.dataset.stage = String(k);
    stage.textContent = k === 0 ? "Before: snapshot route" : k === 1 ? "Receipt: official page disagrees" : "After: route with receipts applied";
  };
  const count = () => {
    const t0 = performance.now(), dur = 1100;
    const step = (now: number) => {
      const f = Math.min(1, (now - t0) / dur);
      num.textContent = String(Math.round(beforeMin + (afterMin - beforeMin) * f));
      if (f < 1 && bar!.isConnected && graph.inReplay) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  const run = () => {
    stopReplayTimers(); toast(false);
    num.textContent = String(beforeMin);
    set(0);
    rpTimers.push(window.setTimeout(() => set(1), 2600));
    rpTimers.push(window.setTimeout(() => { set(2); count(); toast(true); }, 5200));
    rpTimers.push(window.setTimeout(() => toast(false), 5200 + 6000));
  };
  const close = () => { stopReplayTimers(); toast(false); bar!.remove(); panel.classList.remove("rp-on"); replayCleanup = null; graph.showQuestion(curQ); graph.highlight(curA); };
  bar.querySelector(".rp-reset")!.addEventListener("click", () => { stopReplayTimers(); toast(false); num.textContent = String(beforeMin); set(0); });
  bar.querySelector(".rp-close")!.addEventListener("click", close);
  replayCleanup = () => { stopReplayTimers(); toast(false); bar!.remove(); panel.classList.remove("rp-on"); };
  panel.classList.add("rp-on");
  graph.showReplay(sc);
  panel.scrollIntoView({ behavior: "smooth", block: "center" });
  run();
}
let replayCleanup: (() => void) | null = null;
/** Switching dataset ends the replay: toast, banner and graph highlight go back to the current answer. */
function resetReplay() {
  if (!replayCleanup) return;
  replayCleanup(); replayCleanup = null;
  graph.showQuestion(curQ); graph.highlight(curA);
}

/* ---------- shell ---------- */
function shell() {
  const m = D.meta;
  const demo = demoDate();
  const snap = snapshotDates();
  app.innerHTML = `
  <nav class="topbar" aria-label="Sections">
    <a class="tb-brand" href="#top"><img class="tb-logo" src="/logo-icon.svg" width="28" height="28" alt="" aria-hidden="true" />Golmok</a>
    <div class="tabs">
      <a href="#explore">Explore</a><a href="#console">Try a query</a>${D.bench ? `<a href="#bench">Agent comparison</a>` : ""}<a href="#sources">Sources</a><a href="#session">AI walkthrough</a>${D.verifySession ? `<a href="#recheck">Official-page checks</a>` : ""}<a href="#relate">How it uses Relate</a>
    </div>
  </nav>
  <div class="dataset-switch" role="group" aria-label="Dataset">
    <span>Explore Seoul</span>
    <button class="btn" data-dataset="demo" aria-pressed="true">Demo · follow a re-check</button>
    <button class="btn" data-dataset="seoul" aria-pressed="false">All of Seoul · find an evening</button>
  </div>
  <section id="seoul-dataset" class="panel" aria-label="All of Seoul" hidden></section>
  <div id="demo-dataset">
  <header class="hero" id="top">
    <div class="hero-main">
      <h1>${esc(TAGLINE)}</h1>
      <p class="hero-sub">Find a free event and a long-running restaurant nearby, with English names and links to the public records. Try an answer below, or choose <b>All of Seoul</b> to explore more neighbourhoods. This demo uses <b>December 11, 2026</b>, not today.</p>
      <div class="reroute" role="note"></div>
      <ul class="hero-why">
        <li><b>Start with an evening.</b> See an event, a nearby restaurant and an estimated walk between them.</li>
        <li><b>Follow the evidence.</b> Open the record behind a listing or restaurant licence. Source pages may be in Korean.</li>
        <li><b>See why an answer changes.</b> In Demo, a later official-page check removes an event from the route while keeping its original record.</li>
      </ul>
      <p class="hint"><b>Tested with people:</b> five travellers from TripPups, our meetup community of foreign travellers in Seoul, tried the live site on December 12, 2026 (KST) and gave <b>4.6 / 5</b> to “Would you use this when travelling in Seoul?”</p>
      <div class="hero-cta">
        <a class="btn primary" href="#explore">▶ Try the demo answer</a>
        <a class="btn" href="#console">Try a live query <span class="muted">· in your browser</span></a>
        <a class="btn" href="${REPO}" target="_blank" rel="noopener noreferrer">GitHub</a>
        <a class="btn" href="https://youtu.be/XvrvBu4WB_M" target="_blank" rel="noopener noreferrer">Watch the 1:52 demo</a>
      </div>
      <div class="badges">
        ${D.isMock ? `<span class="badge mock" title="These files are placeholders until the core exports real data">MOCK DATA</span>` : ""}
        ${snap.events ? `<span class="badge snap" title="${esc(typeof m.dataNote === "string" ? m.dataNote : `When the event listings were downloaded from Seoul Open Data. Restaurant and place records were retrieved ${snap.places ?? "earlier"}.`)}"><b>Data snapshot</b> event listings from ${esc(fmtDay(snap.events))}</span>` : ""}
        <span class="badge snap" title="Answers use this fixed date so you can reproduce them. It is not today's date."><b>Demo date</b> ${esc(fmtDay(demo))} <span class="muted">· a query parameter</span></span>
        <span class="badge"><b>${fmt.format(m.counts.nodes)}</b> fact nodes + <b>${m.verificationCount ?? 0}</b> verification nodes · <b>${fmt.format(m.counts.relationships)}</b> fact relationships</span>
        <span class="badge"><b>Relate</b> ${esc(m.relateVersion)} · ${esc(m.mode)} <span class="mono">${esc(m.storePath)}</span></span>
      </div>
      <div class="store-status"></div>
    </div>
    <aside class="agent-says" aria-label="An evening from the public records"></aside>
  </header>
  ${D.isMock ? `<div class="mockbar">Showing <b>mock</b> placeholder data with fictional names. The real build replaces these files with results exported from <code>${esc(m.storePath)}</code>.</div>` : ""}
  <main>
    <section id="explore">
      <div class="qcards" role="tablist"></div>
      <div class="explore-grid">
        <div class="panel qpanel">
          <div class="qdetail"></div>
          <div class="answers-head"><h3>Choose an answer</h3><span class="hint">choose an answer to see its path, sources and re-checks · ↑ ↓ · keys 1–${D.questions.questions.length} switch question</span><span class="mt-key"><abbr class="mt">MT</abbr> = English machine-translated from the Korean name, shown beside it</span></div>
          <ol class="answers"></ol>
        </div>
        <div class="panel gpanel">
          <div class="phead">
            <h3>Graph <span class="muted gscope">· answer subgraph</span></h3>
            <div class="row-gap">
              <label class="toggle" title="SIMILAR_TO links each event to its most similar events by vector search over stored embeddings. They were computed once, when data/golmok.rl was built, so agents can follow them without an embedding model."><input type="checkbox" class="simtoggle" /> Similar events</label>
              <div class="seg" role="group" aria-label="Graph scope">
                <button data-mode="answers" class="on">Answer paths</button><button data-mode="full">Whole graph</button>
              </div>
            </div>
          </div>
          <div id="cy"></div>
          <div class="legend"></div>
        </div>
        <div class="rcol">
          <div class="panel receipts"></div>
          <div class="panel mpanel">
            <div class="phead"><h3>Map <span class="muted">· walking hops</span></h3><span class="hint">numbers = hop order</span></div>
            <div id="map"></div>
          </div>
        </div>
      </div>
      <div class="panel cypher-panel">
        <div class="phead">
          <h3>Cypher <span class="muted cyfile"></span></h3>
          <div class="cymeta"></div>
          <button class="btn live" title="${esc(storeWording)}">▶ Run live in your browser</button>
          <button class="btn copy">Copy</button>
        </div>
        <pre class="cypher"><code></code></pre>
        <div class="liveout" hidden></div>
      </div>
      <div class="panel scope"><div class="coverage" aria-label="What this demo covers, and what it doesn't"></div></div>
    </section>

    <section id="console" class="panel"></section>

    ${D.bench ? `<section id="bench" class="panel bench"></section>` : ""}

    <section id="sources" class="panel">
      <div class="phead">
        <h2>Where these answers come from</h2>
        <div class="seg" role="group" aria-label="Audit scope">
          <button data-scope="q" class="on">This question</button><button data-scope="all">All questions</button>
        </div>
      </div>
      <p class="lead src-summary"></p>
      <div class="table-wrap"><table class="srctable audit"><thead><tr>
        <th>#</th><th>Answer</th><th>Its sources · facts each one supplied · age</th>
      </tr></thead><tbody></tbody></table></div>
    </section>

    <section id="session" class="panel">
      <div class="phead">
        <h2>Watch an AI use Golmok <span class="muted sess-client"></span></h2>
        <div class="row-gap"><button class="btn replay">▶ Replay</button><button class="btn showall">Show all</button></div>
      </div>
      <p class="lead">A recorded conversation where an AI agent answers a local question by calling the Relate MCP server on the same <code>${esc(m.storePath)}</code> file.</p>
      <p>The recorded reader answered correctly on the current eight-receipt snapshot. Its ad-hoc receipt lookup was unordered, so this recording is not evidence for multi-receipt policy; that policy lives in the <a href="${REPO}/blob/main/queries/01_tonight.cypher" target="_blank" rel="noopener noreferrer">canonical queries</a> and <a href="${REPO}/blob/main/tests/test_recheck.py" target="_blank" rel="noopener noreferrer">deterministic tests</a>.</p>
      <div class="chat"></div>
    </section>

    <section id="recheck" class="panel">
      <h2>How a re-check changes the answer</h2>
      <p class="lead">A later check of the official page is saved as a receipt. If the page has changed or cannot be reached, the event leaves the recommendations. The original listing and the reason remain available.</p>
      <p>One writer OR many readers. Stop the persistent reader MCP → run and close the verifier → restart the reader MCP. Python CLI reads retry brief lock conflicts for up to 10 seconds, then exit 5 with handoff instructions. Stock Relate MCP has no such wrapper. The browser sees new receipts after export and clone refresh.</p>
      <p>This session ran on a disposable store copy with the current verifier guard hook. It created 3 confirmed Verification nodes, each linked by VERIFIES and USED_SOURCE; the copy went from 8 to 11 receipts and <code>facts-check</code> reported unchanged facts. The published store still has 8 receipts. All 3 writes passed the exact-template guard; a separate fact-edit check was refused (exit 2). The agent attempted no forbidden write in this session. Checks cover official event titles and dates, not opening hours or availability.</p>
      <div class="verify-session-meta"></div><div class="verify-chat"></div>
    </section>
    <section id="relate" class="panel">
      <h2>How it uses Relate</h2>
      <div class="relate-grid">
        <div>
          <ol class="flow">
            <li><b>Build one file.</b> The Python core loads Seoul public records (events, venues, licensed restaurants, heritage, walking courses) and writes them as a graph into a single Relate store: <code>${esc(m.storePath)}</code>.</li>
            <li><b>Connect by walking.</b> <code>NEAR</code> relationships carry the straight-line distance in meters (up to 1,000 m) and an estimated walk in minutes (straight-line meters divided by 70 m a minute; no routed pedestrian path). Queries can then filter for a walk limit such as seven minutes.</li>
            <li><b>Keep the source with the fact.</b> <code>SOURCED_FROM</code> relationships say which fields came from which public record and when it was retrieved. No source, no claim.</li>
            <li><b>Ask in Cypher.</b> Each question on this page is a fixed Cypher file run against that store. The exact query text, its parameters, run time and results are exported to JSON.</li>
            <li><b>Run the same query in the browser.</b> This page renders exported answers. ${esc(storeWording)} Run live, Verify and the console execute Cypher on that store. If OPFS is unavailable, the UI labels the graph.json rebuild as a fallback.</li>
            <li><b>Serve agents.</b> The same file is opened by Relate’s MCP server (read-only), so Claude Code or any MCP client gets the same connected, sourced context.</li>
          </ol>
          ${D.isMock ? `<p class="warn-note">Current files are <b>mock</b> placeholders (marked <code>"mock": true</code>). Running <code>python -m golmok export</code> overwrites them with real results.</p>` : ""}
        </div>
        <div class="facts"></div>
      </div>
    </section>
  </main>
  <footer>Golmok · Relate by Neo4j Hackathon entry · <a href="${REPO}" target="_blank" rel="noopener noreferrer">source on GitHub</a> · Event data: Seoul Open Data Plaza (KOGL Type 1) · Map data &copy; OpenStreetMap contributors · Graph file built ${esc(fmtTime(m.builtAt))}</footer></div>`;
}

/* ---------- with vs without (bench.json, core contract shape) ---------- */
const CHECK_LABELS: Record<string, string> = {
  ongoing: "Event is on that day (in the Seoul Open Data listing)",
  oldRestaurant: "Restaurant licence date meets the cut-off (licence records)",
  publicSource: "Cites a public-sector URL",
  verified: "Structured answer passes graph checks",
};
/** Answer text for display: drop the trailing machine-readable ```json block. */
const benchText = (t: string) => t.replace(/```json[\s\S]*?```/g, "").trim();

type ArmKey = "without" | "flat" | "with";
function renderBench() {
  const b = D.bench;
  const box = app.querySelector("#bench");
  if (!b || !box) return;
  // multi-hop questions (bench.json `multihop` section, or ids b11+ / a `multihop` field) are shown on their own,
  // so the 10 one-hop questions keep their own averages
  const isMH = (q: Bench["questions"][number]) => !!q.multihop || (/^b\d+$/.test(q.id) && +q.id.slice(1) >= 11);
  const mhSec = b.multihop && typeof b.multihop === "object" && !Array.isArray(b.multihop) ? (b.multihop as Record<string, unknown>) : null;
  const mhQs = [
    ...((Array.isArray(mhSec?.questions) ? mhSec!.questions : Array.isArray(b.multihop) ? b.multihop : []) as Bench["questions"]),
    ...b.questions.filter(isMH),
  ];
  const qs = b.questions.filter((q) => !isMH(q));
  const hasFlat = qs.some((q) => q.flat && typeof q.flat === "object") || typeof b.summary?.flatAvg === "number";
  // armNames: {"without": "Without Golmok (no tools)", …} → title + sub; arms may also be an object of {label, description}
  const armMeta = (k: string): { label?: string; description?: string } => {
    const nm = (b.armNames as Record<string, unknown> | undefined)?.[k];
    if (typeof nm === "string") { const m = nm.match(/^(.*?)\s*\((.*)\)\s*$/); return m ? { label: m[1], description: m[2] } : { label: nm }; }
    const a = b.arms && !Array.isArray(b.arms) ? (b.arms as Record<string, unknown>)[k] : undefined;
    return (a && typeof a === "object" ? a : {}) as { label?: string; description?: string };
  };
  const arms: { key: ArmKey; title: string; sub: string }[] = [
    { key: "without", title: "Claude alone", sub: armMeta("without").description ?? "no tools: no MCP, no web access" },
    ...(hasFlat ? [{ key: "flat" as const, title: armMeta("flat").label ?? "Flat files", sub: armMeta("flat").description ?? "the same records as plain files, no graph" }] : []),
    { key: "with", title: armMeta("with").label ?? "With Golmok", sub: armMeta("with").description ?? `Relate MCP (read-only) on ${D.meta.storePath}` },
  ];
  const arm = (q: (typeof qs)[number], k: ArmKey) => (k === "flat" ? q.flat : q[k]) as BenchArm | undefined;
  const checks = b.checks?.length ? b.checks : Object.keys(qs[0]?.with.checks ?? {});
  const count = (k: ArmKey, c: string) => {
    let pass = 0, of = 0;
    for (const q of qs) {
      const v = arm(q, k)?.checks?.[c];
      if (v == null) continue;
      of++;
      if (v) pass++;
    }
    return { pass, of };
  };
  // up to 3 decimals, no trailing zeros, so the page shows 0.875 / 0.225 like bench/results.md (not 0.88 / 0.23)
  const fmtScore = (x: number) => String(Number(x.toFixed(3)));
  const usd2 = (x: number) => `$${x.toFixed(2)}`;
  const avg = (k: ArmKey) => {
    const s = b.summary?.[`${k}Avg`];
    if (typeof s === "number") return s;
    const xs = qs.map((q) => arm(q, k)?.score).filter((x): x is number => typeof x === "number");
    return xs.length ? xs.reduce((t, x) => t + x, 0) / xs.length : null;
  };
  const cell = (k: ArmKey, pass: number, of: number) => {
    const pct = of ? (pass / of) * 100 : 0;
    return `<div class="bm-cell ${k}"><span class="bm-track"><i style="width:${pct}%"></i></span><span class="bm-num">${pass}<small>/${of}</small></span></div>`;
  };
  const cols = `style="--arms:${arms.length}"`;
  const rows = checks
    .map((c) => `<div class="bm" ${cols}><div class="bm-label">${esc(CHECK_LABELS[c] ?? c)}</div>${arms.map((a) => { const x = count(a.key, c); return cell(a.key, x.pass, x.of); }).join("")}</div>`)
    .join("");
  const ex = qs.find((q) => q.with.score === 1 && q.without.score === 0 && (!hasFlat || q.flat)) ?? qs.find((q) => q.with.score === 1 && q.without.score === 0) ?? qs[0];

  // honest footnotes: the core's notes (string, list, or the structured object), else computed from feasibleInGraph
  const notes: string[] = [];
  const titleOf = (k: string) => arms.find((x) => x.key === k)?.title ?? k;
  const list = (v: unknown) => (Array.isArray(v) ? (v as unknown[]).map(String) : []);
  const coreNotes = (b.notes ?? b.summary?.notes) as unknown;
  if (typeof coreNotes === "string") notes.push(esc(coreNotes));
  else if (Array.isArray(coreNotes)) notes.push(...coreNotes.map((x) => esc(String(x))));
  else if (coreNotes && typeof coreNotes === "object") {
    const N = coreNotes as Record<string, unknown>;
    const un = list(N.unanswerableInGraph);
    if (un.length) notes.push(`${un.length} of the ${qs.length} questions (${esc(un.join(", "))}) cannot be answered from the data in any arm; there, declining is the right answer and earns the checks.`);
    for (const a of arms) {
      const x = N[a.key] as Record<string, unknown> | undefined;
      if (!x || typeof x !== "object") continue;
      const share = typeof x.abstentionShareOfScore === "number" ? Math.round(x.abstentionShareOfScore * 100) : null;
      const over = list(x.overAnswered), dec = list(x.declined);
      const parts = [
        `declined ${dec.length} question${dec.length === 1 ? "" : "s"}`,
        over.length ? `over-answered ${over.length} unanswerable one${over.length === 1 ? "" : "s"} (${esc(over.join(", "))})` : "never over-answered",
        share != null ? `${share}% of its score is abstention credit` : "",
      ].filter(Boolean);
      notes.push(`<b>${esc(a.title)}</b>: ${parts.join("; ")}.`);
    }
  } else {
    const feas = (q: (typeof qs)[number]) => {
      const f = (q.with as BenchArm).feasibleInGraph ?? q.feasibleInGraph;
      return typeof f === "number" ? f : typeof f === "boolean" ? (f ? 1 : 0) : null;
    };
    const none = qs.filter((q) => feas(q) === 0);
    if (none.length) {
      const woAll = qs.reduce((t, q) => t + q.without.score, 0);
      const woNone = none.reduce((t, q) => t + q.without.score, 0);
      if (woAll > 0)
        notes.push(`${woNone === woAll ? "All" : `${Math.round((woNone / woAll) * 100)}%`} of the <b>${esc(titleOf("without"))}</b> score comes from the ${none.length} questions the graph cannot answer either (${esc(none.map((q) => q.id).join(", "))}), where declining is the right answer: abstention credit, not knowledge of Seoul.`);
      for (const a of arms.slice(1)) {
        const over = none.filter((q) => (arm(q, a.key)?.score ?? 1) < 1).map((q) => q.id);
        if (none.some((q) => arm(q, a.key)))
          notes.push(`On those questions, <b>${esc(a.title)}</b> declined correctly ${none.length - over.length} time${none.length - over.length === 1 ? "" : "s"}${over.length ? ` and over-answered ${over.length} (${esc(over.join(", "))})` : ""}.`);
      }
    }
  }
  // per-arm effort, when the runs recorded it
  const mean = (k: ArmKey, f: string) => {
    const xs = qs.map((q) => (arm(q, k) as Record<string, unknown> | undefined)?.[f]).filter((x): x is number => typeof x === "number");
    return xs.length ? xs.reduce((t, x) => t + x, 0) / xs.length : null;
  };
  // summary.perArm {costUsdPerAnswer, secondsPerAnswer, turnsPerAnswer} wins; else the mean of the per-question fields
  const per = (k: ArmKey, f: string) => {
    const v = ((b.summary?.perArm as Record<string, Record<string, unknown>> | undefined)?.[k] ?? {})[f];
    return typeof v === "number" ? v : null;
  };
  const costOf = (k: ArmKey) => per(k, "costUsdPerAnswer") ?? mean(k, "costUsd");
  const secOf = (k: ArmKey) => per(k, "secondsPerAnswer") ?? mean(k, "seconds");
  const turnsOf = (k: ArmKey) => per(k, "turnsPerAnswer") ?? mean(k, "turns");
  const effort = (k: ArmKey) => {
    const c = costOf(k), sec = secOf(k), calls = mean(k, "mcpCalls") ?? mean(k, "toolCalls"), turns = turnsOf(k);
    const bits = [c != null ? `$${c.toFixed(2)}` : "", sec != null ? `${sec.toFixed(1)} s` : "", turns != null ? `${turns.toFixed(1)} turns` : "", calls != null && k !== "without" ? `${calls.toFixed(1)} tool calls` : ""].filter(Boolean);
    return bits.length ? `<div class="bm-cell ${k} effort">${bits.join(" · ")}</div>` : `<div class="bm-cell ${k} effort muted">—</div>`;
  };
  const hasEffort = arms.some((a) => costOf(a.key) != null || secOf(a.key) != null);
  /* ----- multi-hop set (bench.json `multihop`: arms keyed graph / flat; older shapes keyed with / flat) ----- */
  type MKey = "graph" | "flat";
  const mArm = (q: Bench["questions"][number], k: MKey) => ((q as Record<string, unknown>)[k] ?? (k === "graph" ? q.with : undefined)) as (BenchArm & { nRuns?: number }) | undefined;
  const MS = ((mhSec?.summary ?? b.summary?.multihop ?? {}) as Record<string, unknown>);
  const mPerArm = (k: MKey) => ((MS.perArm as Record<string, Record<string, unknown>> | undefined)?.[k] ?? (MS.perArm as Record<string, Record<string, unknown>> | undefined)?.[k === "graph" ? "with" : k] ?? {}) as Record<string, unknown>;
  const num = (v: unknown) => (typeof v === "number" ? v : null);
  const mAvg = (k: MKey) => {
    const v = num(MS[`${k}Avg`]) ?? num(MS[`${k === "graph" ? "with" : k}Avg`]) ?? num(mPerArm(k).avg);
    if (v != null) return v;
    const xs = mhQs.map((q) => mArm(q, k)?.score).filter((x): x is number => typeof x === "number");
    return xs.length ? xs.reduce((t, x) => t + x, 0) / xs.length : null;
  };
  const mEff = (k: MKey, f: string) => num(mPerArm(k)[f]);
  const mRuns = () => { const r = mhQs.map((q) => num(mArm(q, "graph")?.nRuns)).filter((x): x is number => x != null); return r.length ? Math.max(...r) : 1; };
  const mhLabel = (k: MKey) => (k === "graph" ? "Graph" : "Flat files");
  const mhChecks = (mhSec?.checks as string[] | undefined) ?? [];
  const MH_CHECK: Record<string, string> = { hopsReal: "every stop exists in the records", legsOk: "every walk within the limit", everyHopSourced: "a source for every stop", answerCorrect: "JSON route / set passes" };
  function multihopHtml(): string {
    const ks: MKey[] = (["graph", "flat"] as MKey[]).filter((k) => mhQs.some((q) => mArm(q, k)));
    const bar = (k: MKey, v: number | null | undefined) => v == null ? `<span class="muted">—</span>` :
      `<div class="bm-cell ${k === "graph" ? "with" : "flat"}"><span class="bm-track"><i style="width:${Math.round(v * 100)}%"></i></span><span class="bm-num">${fmtScore(v)}</span></div>`;
    return `<div class="mh">
      <div class="mh-head"><h3>The multi-hop questions, one by one</h3><span class="hint">${mhQs.length} questions · walking chains of event → restaurant → event · ${mRuns()} run${mRuns() === 1 ? "" : "s"} per question per arm${mhChecks.length ? ` · checks: ${esc(mhChecks.map((c) => MH_CHECK[c] ?? c).join(", "))}` : ""}</span></div>
      <div class="mh-grid" style="--arms:${ks.length}">
        <div class="mh-row mh-arms"><div></div>${ks.map((k) => `<div class="side ${k === "graph" ? "with" : "flat"}"><div class="side-title">${mhLabel(k)}</div><div class="side-sub">${k === "graph" ? `Golmok over MCP (read-only)` : "same records, Read/Grep"}</div></div>`).join("")}</div>
        ${mhQs.map((q) => `<div class="mh-row"><div class="bm-label"><span class="mono muted">${esc(q.id)}</span> <span class="mh-q" title="${esc(q.questionEn)}">${esc(q.questionEn)}</span></div>${ks.map((k) => bar(k, mArm(q, k)?.score)).join("")}</div>`).join("")}
      </div>
    </div>`;
  }
  /** The honest table: both sets, graph vs flat, accuracy and effort per answer. */
  function honestTable(): string {
    const fa = avg("flat"), wa = avg("with");
    const usd = (x: number | null) => (x == null ? "—" : `$${x.toFixed(2)}`);
    const sec = (x: number | null) => (x == null ? "—" : `${x.toFixed(0)} s`);
    const tur = (x: number | null) => (x == null ? "—" : x.toFixed(1));
    const sc = (x: number | null) => (x == null ? "—" : fmtScore(x));
    const pair = (g: string, f: string, better: "g" | "f" | null) =>
      `<td class="${better === "g" ? "win" : ""}">${g}</td><td class="${better === "f" ? "win" : ""}">${f}</td>`;
    const lower = (g: number | null, f: number | null) => (g == null || f == null || Math.abs(g - f) < 1e-9 ? null : g < f ? "g" : "f");
    const higher = (g: number | null, f: number | null) => (g == null || f == null || Math.abs(g - f) < 0.005 ? null : g > f ? "g" : "f");
    const row = (name: string, n: number, runs: string, g: number | null, f: number | null, ec: [number | null, number | null], et: [number | null, number | null], eu: [number | null, number | null]) =>
      `<tr><th scope="row">${name} <span class="muted">· ${n} questions · ${runs}</span></th>${pair(sc(g), sc(f), higher(g, f))}${pair(usd(ec[0]), usd(ec[1]), lower(ec[0], ec[1]))}${pair(sec(et[0]), sec(et[1]), lower(et[0], et[1]))}${pair(tur(eu[0]), tur(eu[1]), lower(eu[0], eu[1]))}</tr>`;
    const rows = [
      mhQs.length ? row("Multi-hop walks", mhQs.length, `${mRuns()} runs each`, mAvg("graph"), mAvg("flat"),
        [mEff("graph", "costUsdPerAnswer"), mEff("flat", "costUsdPerAnswer")], [mEff("graph", "secondsPerAnswer"), mEff("flat", "secondsPerAnswer")], [mEff("graph", "turnsPerAnswer"), mEff("flat", "turnsPerAnswer")]) : "",
      row("One-hop questions", qs.length, "1 run each", wa, fa, [costOf("with"), costOf("flat")], [secOf("with"), secOf("flat")], [turnsOf("with"), turnsOf("flat")]),
    ].join("");
    return `<div class="table-wrap honest"><table class="srctable ht">
      <thead><tr><th rowspan="2"></th><th colspan="2">Average score</th><th colspan="2">Cost per answer</th><th colspan="2">Time per answer</th><th colspan="2">Turns per answer</th></tr>
      <tr>${"<th>Graph</th><th>Flat</th>".repeat(4)}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  // the honest headline: what only the graph gives first, then the measured comparison
  let verdict = "";
  if (hasFlat) {
    const fa = avg("flat"), wa = avg("with"), na = avg("without");
    const g = mAvg("graph"), f = mAvg("flat");
    const mc = [mEff("graph", "costUsdPerAnswer"), mEff("flat", "costUsdPerAnswer")], mt = [mEff("graph", "secondsPerAnswer"), mEff("flat", "secondsPerAnswer")], mu = [mEff("graph", "turnsPerAnswer"), mEff("flat", "turnsPerAnswer")];
    const same = (x: number | null, y: number | null) => x != null && y != null && Math.abs(x - y) < 0.005;
    const oneHop = fa == null || wa == null ? "" : same(fa, wa) ? `the same (${fmtScore(wa)} each)` : fa > wa ? `as good or slightly better with flat files (${fmtScore(fa)} vs ${fmtScore(wa)} for the graph)` : `slightly higher with the graph (${fmtScore(wa)} vs ${fmtScore(fa)}), within one run's noise`;
    const mhLine = !mhQs.length || g == null || f == null ? "" :
      `On ${mhQs.length} multi-hop walking questions, structured-answer score was ${same(g, f) ? `equal (${fmtScore(g)} each)` : `${fmtScore(g)} for the graph vs ${fmtScore(f)} for flat files`}${mc[0] != null && mc[1] != null && mt[0] != null && mt[1] != null ? `; the graph agent was ${mc[0] < mc[1] ? "cheaper" : "more expensive"} (${usd2(mc[0])} vs ${usd2(mc[1])} per answer) and ${mt[0] < mt[1] ? "faster" : "slower"} (${mt[0].toFixed(0)} s vs ${mt[1].toFixed(0)} s)${mu[0] != null && mu[1] != null ? `, but ${mu[0] > mu[1] ? "took more" : "took fewer"} turns (${mu[0].toFixed(1)} vs ${mu[1].toFixed(1)})` : ""}` : ""}. `;
    verdict = `<div class="bench-lead">
      <p class="bl-title">What only the graph gives</p>
      <ul class="bl-list">
        <li><b>A receipt on every hop.</b> Each stop on the answer path carries its <code>SOURCED_FROM</code> source and retrieval date, in the same query.</li>
        <li><b>Walk chains in one pattern.</b> Event → restaurant → event chains are one Cypher quantified path (<a href="#q=walk_chain" class="to-walk">Evening walk</a>); with flat files the agent works out every leg by hand.</li>
        <li><b>One graph across runtimes.</b> CLI and MCP open <code>${esc(D.meta.storePath)}</code>; this browser opens its Relate-native clone from OPFS.</li>
        <li><b>Safe, read-only MCP.</b> The agent reads the graph through Relate's MCP server with <code>--read-only --safe</code>: no writes, bounded queries.</li>
      </ul>
    </div>
    <div class="bench-verdict">
      <p><b>What we measured.</b> Historical snapshot score: the scorer ignores receipt eligibility and checks final JSON, not every prose claim. All four b11 answers say “4 legs” for a two-leg chain; the separate 46-answer semantic review flags this as a prose failure, while JSON routes still score 1.0. ${mhLine}On the ${qs.length} one-hop questions, structured-answer score is ${oneHop}${costOf("with") != null && costOf("flat") != null ? `, and there the graph cost ${(costOf("with")! > costOf("flat")!) ? "more" : "less"} (${usd2(costOf("with")!)} vs ${usd2(costOf("flat")!)} per answer)` : ""}. Claude alone (${na != null ? fmtScore(na) : "—"}) scores only by declining. Recorded query-time aggregate only: graph had precomputed distances and weekday fields; flat had raw files and no calculation tools. Preparation cost is excluded; tokens, cache and payload sizes were not recorded. b14 was cheaper with flat in both runs. Four questions × two repeats are not eight independent scenarios. These structured scores show no general graph accuracy or cost advantage.</p>
      ${honestTable()}
    </div>
    ${mhQs.length ? multihopHtml() : `<p class="bl-note">Multi-hop questions have not been benchmarked in this build; the ${qs.length} questions below are all one hop (event → restaurant).</p>`}
    <h3 class="bench-sub">The ${qs.length} one-hop questions, with Claude alone as a baseline</h3>`;
  }
  const avgHtml = (k: ArmKey) => { const v = avg(k); return `<div class="bm-cell ${k} big"><span class="bm-num big">${v == null ? "—" : fmtScore(v)}</span></div>`; };
  box.innerHTML = `
    ${b.mock ? `<div class="ribbon">MOCK NUMBERS · placeholders until the real benchmark runs</div>` : ""}
    <div class="phead"><h2>What changed for the AI agent? <span class="muted">· ${qs.length} one-hop${mhQs.length ? ` + ${mhQs.length} multi-hop` : ""} questions about Seoul tonight</span></h2>
      <span class="hint">${esc(b.client ?? "Claude Code")}${b.model ? ` · ${esc(b.model)}` : ""}${b.ranAt ? ` · ${esc(fmtTime(b.ranAt))}` : ""}</span></div>
    ${verdict}
    <div class="bench-grid">
      <div class="bm bench-head" ${cols}><div class="bm-label"></div>${arms.map((a) => `<div class="side ${a.key}"><div class="side-title">${esc(a.title)}</div><div class="side-sub">${esc(a.sub)}</div></div>`).join("")}</div>
      <div class="bm avg" ${cols}><div class="bm-label"><b>Average score</b> (share of checks passed, 0–1)</div>${arms.map((a) => avgHtml(a.key)).join("")}</div>
      ${rows}
      ${hasEffort ? `<div class="bm effort-row" ${cols}><div class="bm-label">Per question, on average <span class="muted">(cost · time · turns · tool calls)</span></div>${arms.map((a) => effort(a.key)).join("")}</div>` : ""}
    </div>
    ${
      ex
        ? `<div class="ex-q-all">Example · ${esc(ex.id)} · “${esc(ex.questionEn)}”</div>
      <div class="bench-ex" ${cols}>
        ${arms.map((a) => { const x = arm(ex, a.key); return x ? `<div class="ex-ans ${a.key}"><div class="ex-q">${esc(a.title)} · score ${x.score.toFixed(2)}</div><div class="ex-text">${mdLite(benchText(x.answerText ?? ""))}</div></div>` : ""; }).join("")}
      </div>`
        : ""
    }
    <div class="bench-note">
      <p>Checks ask whether each claim can be traced to a public record held in Golmok, so they favour arms that hold that data, by design: they measure checkability, not general knowledge.${hasFlat ? " The flat arm has the same records as files without the graph, so the gap between it and Golmok is what the connections add on these questions." : ""} A baseline with web search was not measured. One run per question per arm; scored by the core's <code>bench/score.py</code>.</p>
      ${notes.map((n) => `<p>${n}</p>`).join("")}
    </div>`;
}

/* ---------- questions & answers ---------- */
function renderCards() {
  const box = app.querySelector(".qcards")!;
  box.innerHTML = D.questions.questions
    .map(
      (q, i) => `
    <button class="qcard${q.id === curQ.id ? " on" : ""}" data-q="${esc(q.id)}" role="tab" aria-selected="${q.id === curQ.id}">
      <div class="qnum">${i + 1}</div>
      <div class="qbody">
        <div class="qtitle">${esc(q.title)}</div>
        <div class="qtext">${esc(q.questionEn)}</div>
        <div class="qfoot"><span>${q.answers.length} answers</span><span>${q.elapsedMs} ms in Relate</span></div>
      </div>
    </button>`,
    )
    .join("");
}

const firstOf = (a: Answer, label: string): GNode | undefined =>
  a.path.nodeIds.map((id) => D.nodeById.get(id)).find((n) => n?.label === label);

/** Structured English-first lines for an answer: kind, event, place (romanized) with Korean originals. */
function answerLines(a: Answer): string {
  const A = a as unknown as Record<string, unknown>;
  const audit = A.audit as Record<string, unknown> | undefined;
  if (audit && typeof audit === "object") {
    const src = a.sources[0];
    const due = audit.needsRecheck === true || (typeof audit.staleFacts === "number" && audit.staleFacts > 0);
    const n = (k: string) => (typeof audit[k] === "number" ? (audit[k] as number) : null);
    return `<div class="al"><span class="kpill" style="--c:${colorOf("Source")}">${esc(String(audit.sourceKind ?? "source"))}</span><span class="nm">${esc(src?.publisher ?? "Source")}</span></div>
      <div class="al sub"><span class="walk ${due ? "due" : "okk"}" title="Golmok re-checks this kind of source every ${n("recheckDays") ?? "?"} days">${due ? "check before relying on it" : "current"}</span>
        <span>${n("facts") ?? "?"} facts · ${n("oldestDays") ?? "?"} days old · re-checked every ${n("recheckDays") ?? "?"} days${n("staleFacts") ? ` · <b class="warn-text">${n("staleFacts")} due for re-check</b>` : ""}</span></div>
      ${n("checkedFacts") != null ? `<div class="al sub">${n("checkedFacts")} checked · ${n("confirmedFacts") ?? 0} confirmed · <b class="warn-text">${n("changedFacts") ?? 0} changed</b> · ${n("unreachableFacts") ?? 0} unreachable</div>` : ""}
      ${audit.lastCheckedAt ? `<div class="al sub">last checked ${esc(audit.lastCheckedAt)}</div>` : ""}`;
  }
  const L = (A.labelsEn ?? {}) as Record<string, string | undefined>;
  const edges = a.path.edgeIds.map((id) => D.edgeById.get(id)).filter(Boolean) as NonNullable<ReturnType<typeof D.edgeById.get>>[];
  const sim = edges.find((e) => e.type === "SIMILAR_TO");
  const held = edges.find((e) => e.type === "HELD_AT");
  // the event the answer recommends: SIMILAR_TO target (course route 2), else the one with HELD_AT, else the first Event
  const ev = D.nodeById.get(sim?.target ?? held?.source ?? "") ?? firstOf(a, "Event");
  const past = sim ? D.nodeById.get(sim.source) : undefined;
  const place = firstOf(a, "Place");
  const course = firstOf(a, "Course");
  const kind = L.kind ?? (ev?.props?.kind as string | undefined) ?? firstOf(a, "Kind")?.name;
  const near = edges.find((e) => e.type === "NEAR");
  const stop = edges.find((e) => e.type === "HAS_STOP");
  const out: string[] = [];
  const NS = (A.nameEnSource ?? {}) as Record<string, unknown>;
  const nameLine = (n: GNode, en?: string, role?: string) => nameHtml(n, en, role ? NS[role] : undefined);
  const placeAge = sinceHtml;
  const eventLine = (n: GNode) => {
    const free = n.props?.free === true ? `<span class="kpill free">free</span>` : "";
    const st = typeof A.status === "string" ? `<span class="kpill status">${esc(A.status)}</span>` : "";
    const sch = (A.schedule ?? {}) as Record<string, unknown>;
    const until = typeof sch.runsUntil === "string" && sch.runsUntil !== "?" ? `<span class="kpill status" title="${esc(sch.text != null ? `Schedule in the listing (in Korean): ${sch.text}` : "From the listing's schedule")}">until ${esc(sch.runsUntil)}</span>` : "";
    return `<div class="al"><span class="kpill" style="--c:${colorOf("Event")}">${esc(kind ?? "event")}</span>${free}${st}${until}${nameLine(n, L.event, "event")}${whereHtml(n)}</div>`;
  };
  if (typeof A.legs === "number") {
    // walk_chain: Event, Place, Event, … with one NEAR walk per relationship (legMinutes in path order)
    const hops = a.path.nodeIds.map((id) => D.nodeById.get(id)).filter((n): n is GNode => !!n && (n.label === "Event" || n.label === "Place"));
    const mins = Array.isArray(A.legMinutes) ? (A.legMinutes as unknown[]).map(Number) : [];
    const total = mins.reduce((t, x) => t + (Number.isFinite(x) ? x : 0), 0);
    const sch = (A.schedule ?? {}) as Record<string, unknown>;
    out.push(`<div class="al"><span class="kpill chain">evening walk</span><b>${A.legs} leg${A.legs === 1 ? "" : "s"}</b><span class="muted">· ${hops.length} stops · ${total} min estimated walk in all</span></div>`);
    hops.forEach((n, i) => {
      const m = i > 0 ? mins[i - 1] : null;
      const walk = i === 0 ? `<span class="walk start">start</span>` : `<span class="walk">${Number.isFinite(m) ? `${m} min walk` : "walk"}</span>`;
      const last = i === hops.length - 1;
      const tag = n.label === "Event"
        ? `<span class="kpill" style="--c:${colorOf("Event")}">${esc(String(n.props?.kind ?? "event"))}</span>${n.props?.free === true ? `<span class="kpill free">free</span>` : ""}${last && typeof sch.text === "string" ? `<span class="kpill status" title="Schedule in the listing (in Korean): ${esc(sch.text)}">${esc(typeof sch.runsUntil === "string" && sch.runsUntil !== "?" ? `until ${sch.runsUntil}` : "schedule")}</span>` : ""}`
        : `<span class="kpill" style="--c:${colorOf("Place")}">${esc(String(n.props?.type ?? "place"))}</span>`;
      out.push(`<div class="al sub chainhop">${walk}${tag}${nameLine(n, n.label === "Event" && last ? L.event : undefined)}${n.label === "Place" ? placeAge(n) : ""}${whereHtml(n)}</div>`);
    });
    return out.join("");
  }
  if (course) {
    out.push(`<div class="al"><span class="kpill course">course</span>${nameLine(course, L.course, "course")}</div>`);
    if (place) {
      const ord = stop?.props?.order;
      out.push(`<div class="al sub"><span class="walk">${typeof ord === "number" ? `stop ${ord}` : "stop"}</span>${nameLine(place, L.place, "place")}${placeAge(place)}${whereHtml(place)}</div>`);
    }
    const route = typeof A.route === "string" ? A.route : null;
    if (sim && past) {
      const sc = typeof sim.props?.score === "number" ? ` ${(sim.props.score as number).toFixed(2)}` : "";
      out.push(`<div class="al via"><span class="via-k">via</span> similar${esc(sc)} to a past event held next to the stop: ${nameHtml(past)}</div>`);
    } else if (route) out.push(`<div class="al via"><span class="via-k">via</span> ${esc(route)}</div>`);
    const w = walkOf(a);
    if (w) out.push(`<div class="al sub"><span class="walk computed" title="Straight-line distance from the stop to the event's venue, computed by the query (not a stored relationship)">${w.walkMin != null ? `${w.walkMin} min walk` : "walk"}</span><span class="muted">${w.meters != null ? `${fmt.format(w.meters)} m from the stop to ` : "to "}</span>${(() => { const v = D.nodeById.get(w.toNodeId); return v ? nameLine(v, L.venue, "venue") : ""; })()}</div>`);
    if (ev) out.push(eventLine(ev));
  } else if (ev) {
    out.push(eventLine(ev));
    if (place) {
      const walk = near ? `<span class="walk">${esc(hopText(near))}</span>` : `<span class="walk">→</span>`;
      out.push(`<div class="al sub">${walk}${nameLine(place, L.place, "place")}${placeAge(place)}${whereHtml(place)}</div>`);
    }
  }
  if (!out.length) return `<div class="asum">${esc(a.summaryEn)}</div>`;
  return out.join("");
}

function pathChips(a: Answer) {
  return a.path.nodeIds
    .map((id) => D.nodeById.get(id))
    .filter(Boolean)
    .map((n) => `<span class="chip" style="--c:${colorOf(n!.label)}">${esc(n!.label)}</span>`)
    .join('<span class="arrow">→</span>');
}

function renderQuestion() {
  const q = curQ;
  const params = q.params && Object.keys(q.params).length ? JSON.stringify(q.params) : "none";
  app.querySelector(".qdetail")!.innerHTML = `
    <div class="qlabel">Question · <span class="mono">${esc(q.id)}</span></div>
    <p class="qbig">${esc(q.questionEn)}</p>
    <details class="question-details"><summary>Question translation & snapshot details</summary>
    ${q.questionKo ? `<p class="qko">${esc(q.questionKo)}</p>` : ""}
    ${typeof (q as unknown as Record<string, unknown>).dataNote === "string" ? `<p class="qnote">${esc((q as unknown as Record<string, unknown>).dataNote)}</p>` : ""}</details>
    ${q.id !== "trust_audit" ? exclusionNotice(D, String(q.params?.date ?? demoDate())) : `<p class="qnote">Confirmed refresh applies to event title and dates only. Other source fields retain their snapshot age. Changed/unreachable remain due; automatic retry starts the next calendar day.</p>`}
    <div class="stats">
      <div class="stat"><div class="v">${q.elapsedMs}<small> ms</small></div><div class="k">query time</div></div>
      <div class="stat"><div class="v">${q.answers.length}</div><div class="k">answers</div></div>
      <div class="stat" title="The question's date is a query parameter, so the answer is the same whenever you look."><div class="v small">${esc(typeof q.params?.date === "string" ? fmtDay(q.params.date as string) : fmtTime(q.ranAt))}</div><div class="k">${typeof q.params?.date === "string" ? "for date ($date)" : "ran at"}</div></div>
    </div>`;
  const ol = app.querySelector<HTMLElement>(".answers")!;
  ol.scrollTop = 0;
  ol.innerHTML = q.answers.length
    ? q.answers
        .map((a) => {
          const stale = a.sources.filter((s) => ageDays(s.retrievedOn, q.ranAt) > recheckOf(s)).length;
          return `<li class="answer" data-rank="${a.rank}" tabindex="0" title="${esc(a.summaryEn)}">
        <div class="rank">${a.rank}</div>
        <div class="abody">
          ${changedWarning(D, a, String(q.params?.date ?? q.ranAt))}
          ${answerLines(a)}
          <div class="ameta">${pathChips(a)}
            <span class="srcn">${a.sources.length} source${a.sources.length === 1 ? "" : "s"}</span>
            ${stale ? `<span class="stale-pill" title="${stale} of this answer's sources are older than their re-check period (event listings: 14 days). The facts are still the public record; confirm them on the linked page before going.">${stale === 1 ? "1 source to re-check" : `${stale} sources to re-check`}</span>` : ""}
          </div>
        </div></li>`;
        })
        .join("")
    : `<li class="empty">No rows returned for this question.</li>`;

  app.querySelector(".cypher code")!.innerHTML = highlightCypher(q.cypher);
  const qf = (q as unknown as Record<string, unknown>).queryFile;
  const fileMatch = typeof qf === "string" ? [qf] : q.cypher.match(/queries\/[\w.-]+\.cypher/);
  app.querySelector(".cyfile")!.textContent = fileMatch ? `· ${fileMatch[0]}` : "";
  app.querySelector(".cymeta")!.innerHTML = `<span><b>params</b> <span class="mono">${esc(params)}</span></span><span><b>elapsed</b> ${q.elapsedMs} ms</span>`;
  const lo = app.querySelector<HTMLElement>(".liveout")!;
  lo.hidden = true;
  lo.innerHTML = "";
}

/* ---------- receipts ---------- */
/** Which path nodes a source backs: via SOURCED_FROM edges on the path into a Source node with that URL. */
function backedBy(a: Answer, s: SourceRef): GNode[] {
  const fn = (s as unknown as Record<string, unknown>).forNode;
  if (typeof fn === "string" && D.nodeById.get(fn)) return [D.nodeById.get(fn)!];
  const srcIds = a.path.nodeIds.filter((id) => {
    const n = D.nodeById.get(id);
    return n?.label === "Source" && n.props?.url === s.url;
  });
  const out: GNode[] = [];
  for (const id of a.path.edgeIds) {
    const e = D.edgeById.get(id);
    if (e?.type === "SOURCED_FROM" && srcIds.includes(e.target)) {
      const n = D.nodeById.get(e.source);
      if (n && !out.includes(n)) out.push(n);
    }
  }
  return out;
}

function renderReceipts() {
  const box = app.querySelector(".receipts")!;
  const a = curA;
  if (!a) {
    box.innerHTML = `<div class="phead"><h3>Sources and re-checks</h3></div><p class="muted">Choose an answer to see its sources and any later checks.</p>`;
    return;
  }
  const facts = a.sources.reduce((k, s) => k + fieldList(s.fields).length, 0);
  const items = a.sources
    .map((s) => {
      const ag = ageHtml(s, curQ.ranAt);
      const due = ag.due;
      const fl = fieldList(s.fields);
      const backs = backedBy(a, s);
      return `<div class="rcpt${due ? " due" : ""}">
        <div class="rcpt-top">
          <span class="rcpt-pub">${esc(s.publisher)}</span>
          ${ag.html}
        </div>
        ${sourceKind(s) ? `<div class="rcpt-backs">${esc(sourceKind(s)!)} · Golmok re-checks it every ${recheckOf(s)} days</div>` : ""}
        ${backs.length ? `<div class="rcpt-backs">for ${backs.map((n) => `<span style="color:${colorOf(n.label)}">${esc(names(n).en)}</span>`).join(", ")}</div>` : ""}
        ${fl.length ? `<div class="rcpt-fields">${fl.map((f) => `<span class="fchip">${esc(prettyField(f))}</span>`).join("")}</div>` : ""}
        <div class="rcpt-meta">retrieved <b>${esc(s.retrievedOn)}</b> · <a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.url.replace(/^https?:\/\//, ""))}</a>${linkNote(s.url)}</div>
      </div>`;
    })
    .join("");
  box.innerHTML = `
    <div class="phead"><h3>Sources and re-checks <span class="muted">· answer ${a.rank}</span></h3>
      <span class="hint">${facts ? `${facts} facts · ` : ""}${a.sources.length} public source${a.sources.length === 1 ? "" : "s"}</span></div>
    <div class="rcpt-list">${receiptCards(D, a, String(curQ.params?.date ?? curQ.ranAt))}${items || `<p class="muted">This answer lists no sources.</p>`}</div>`;
}

function renderLegend() {
  const present = new Set(D.graph.nodes.map((n) => n.label));
  app.querySelector(".legend")!.innerHTML = LABEL_ORDER.filter((l) => present.has(l))
    .map((l) => `<span class="lg"><i style="--c:${colorOf(l)}"></i>${l}</span>`)
    .join("");
}

function selectAnswer(a: Answer | null) {
  curA = a;
  if (replayCleanup) { replayCleanup(); replayCleanup = null; }
  const ol = app.querySelector<HTMLElement>(".answers")!;
  app.querySelectorAll<HTMLElement>(".answer").forEach((li) => {
    const on = !!a && li.dataset.rank === String(a.rank);
    li.classList.toggle("on", on);
    if (on && (li.offsetTop < ol.scrollTop || li.offsetTop + li.offsetHeight > ol.scrollTop + ol.clientHeight))
      ol.scrollTo({ top: li.offsetTop - 8, behavior: "smooth" });
  });
  graph.highlight(a);
  map.highlight(a);
  renderReceipts();
  renderSources();
}

function selectQuestion(id: string) {
  curQ = D.questions.questions.find((q) => q.id === id) ?? D.questions.questions[0];
  renderCards();
  renderQuestion();
  graph.showQuestion(curQ);
  map.showQuestion(curQ);
  selectAnswer(curQ.answers[0] ?? null);
  history.replaceState(null, "", `#q=${curQ.id}`);
}

/* ---------- sources table ---------- */
function renderSources() {
  const qs = auditAll ? D.questions.questions : [curQ];
  const rows: string[] = [];
  let total = 0, stale = 0;
  const urls = new Set<string>();
  // one row per answer; its sources stack inside the row (no repeated fact text)
  for (const q of qs)
    for (const a of q.answers) {
      const on = !auditAll && curA && a.rank === curA.rank;
      let anyStale = false;
      const srcs = a.sources.map((s) => {
        total++;
        urls.add(s.url);
        const age = ageDays(s.retrievedOn, q.ranAt);
        const lim = recheckOf(s);
        const isStale = age > lim;
        if (isStale) { stale++; anyStale = true; }
        const fl = fieldList(s.fields);
        return `<div class="asrc${isStale ? " stale" : ""}">
          <div class="asrc-top"><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.publisher)}</a>
            <span class="muted mono">retrieved ${esc(s.retrievedOn)} · ${age} d</span>
            ${linkNote(s.url)}
            ${isStale ? `<span class="flag warn" title="Older than this source's ${lim}-day re-check period: confirm on the linked page">check: older than ${lim} days</span>` : `<span class="flag ok" title="Within this source's ${lim}-day re-check period">current (within ${lim} days)</span>`}</div>
          ${fl.length ? `<div class="asrc-fields">${fl.map((f) => `<span class="fchip sm">${esc(prettyField(f))}</span>`).join("")}</div>` : ""}
        </div>`;
      });
      rows.push(`<tr class="${anyStale ? "stale" : ""}${on ? " on" : ""}">
          <td class="num">${auditAll ? `${esc(q.title)} · ` : ""}${a.rank}</td>
          <td class="fact">${esc(a.summaryEn)}</td>
          <td class="srcs">${srcs.join("") || `<span class="muted">no sources</span>`}</td>
        </tr>`);
    }
  app.querySelector("#sources .srctable tbody")!.innerHTML = rows.join("") || `<tr><td colspan="3" class="empty">No sources.</td></tr>`;
  app.querySelector("#sources .src-summary")!.innerHTML =
    `<b>${rows.length}</b> answer${rows.length === 1 ? "" : "s"}, <b>${total}</b> fact–source links across <b>${urls.size}</b> distinct public sources. ` +
    (stale
      ? `<span class="warn-text"><b>${stale}</b> rely on a source older than its re-check period</span>; an agent should say so and point to the source page before answering.`
      : `All sources are within their re-check period.`) +
    ` Age runs from <code>retrievedOn</code> to the query's <code>ranAt</code>; the period is the source's <code>recheckDays</code> when exported, else ${STALE_DAYS} days.`;
}

function renderFacts() {
  const m = D.meta;
  const byLabel = Object.entries(m.counts.byLabel ?? {}).sort((a, b) => b[1] - a[1]);
  const byType = Object.entries(m.counts.byType ?? {}).sort((a, b) => b[1] - a[1]);
  const maxL = Math.max(1, ...byLabel.map((x) => x[1]));
  const maxT = Math.max(1, ...byType.map((x) => x[1]));
  const bars = (rows: [string, number][], max: number, colored: boolean) =>
    rows
      .map(
        ([k, v]) => `<div class="bar"><span class="bk">${esc(k)}</span><span class="bt"><i style="width:${(v / max) * 100}%;${colored ? `background:${colorOf(k)}` : ""}"></i></span><span class="bv">${fmt.format(v)}</span></div>`,
      )
      .join("");
  app.querySelector(".facts")!.innerHTML = `
    <dl class="kv">
      <dt>Relate version</dt><dd>${esc(m.relateVersion)}</dd>
      <dt>Mode</dt><dd>${esc(m.mode)}</dd>
      <dt>Store</dt><dd class="mono">${esc(m.storePath)}</dd>
      <dt>Built</dt><dd>${esc(fmtTime(m.builtAt))}</dd>
      <dt>Nodes / rels</dt><dd>${fmt.format(m.counts.nodes)} / ${fmt.format(m.counts.relationships)}</dd>
      ${m.embeddingModel ? `<dt>Embeddings</dt><dd class="mono">${esc(m.embeddingModel)}</dd>` : ""}
      ${(m.indexes ?? []).length ? `<dt>Indexes</dt><dd>${(m.indexes ?? []).map((i) => `<span class="mono">${esc(i.name)}</span> <span class="muted">(${esc(i.kind)}${i.dims ? `, ${i.dims}d` : ""})</span>`).join("<br>")}</dd>` : ""}
      <dt>In-browser</dt><dd>${esc(storeWording)}</dd>
      ${typeof m.verificationCount === "number" ? `<dt>Verification receipts</dt><dd>${m.verificationCount}</dd>` : ""}
      ${m.verifierMcp ? `<dt>Verifier MCP</dt><dd class="mono">${esc(m.verifierMcp)}</dd>` : ""}
    </dl>
    ${byLabel.length ? `<h4>Nodes by label</h4>${bars(byLabel, maxL, true)}` : ""}
    ${byType.length ? `<h4>Relationships by type</h4>${bars(byType, maxT, false)}` : ""}`;
}

/* ---------- live Relate (WASM) ---------- */
async function runLive() {
  const q = curQ;
  const lo = app.querySelector<HTMLElement>(".liveout")!;
  const btn = app.querySelector<HTMLButtonElement>(".btn.live")!;
  lo.hidden = false;
  lo.innerHTML = `<div class="live-status"><span class="spinner"></span><span class="lt">Starting…</span></div>`;
  btn.disabled = true;
  const t0 = performance.now();
  const m = await runRelate({ query: q.cypher, params: (q.params ?? {}) as Record<string, unknown> }, (t) => {
    const lt = lo.querySelector(".lt");
    if (lt) lt.textContent = t;
  });
  btn.disabled = false;
  if (q !== curQ) return;
  if (m.type === "error" || m.error) {
    const msg = m.type === "error" ? m.message : m.error;
    lo.innerHTML = `<div class="live-err"><b>Live run failed.</b> The exported results above are unchanged.<pre class="json">${esc(msg)}</pre></div>`;
    return;
  }
  // show the columns that tell rows apart (skip ids, prefer values that vary), in query order
  const key = (v: unknown) => JSON.stringify(v ?? null);
  const named = m.columns.filter((c) => !/Id$/.test(c));
  const varies = (c: string) => new Set(m.rows.map((r) => key(r[c]))).size > 1;
  const pickSet = new Set([...named.filter(varies), ...named.filter((c) => !varies(c))].slice(0, 7));
  const cols = m.columns.filter((c) => pickSet.has(c));
  const cell = (v: unknown) => {
    const t = v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
    return esc(t.length > 70 ? t.slice(0, 69) + "…" : t);
  };
  const same = m.totalRows === q.answers.length;
  lo.innerHTML = `
    <div class="live-compare">
      <div class="lc exported"><div class="lc-k">Exported from ${esc(D.meta.storePath)}</div><div class="lc-v">${q.answers.length} <small>answers</small> · ${q.elapsedMs} <small>ms</small></div><div class="lc-s">Relate ${esc(D.meta.relateVersion)} (CLI) · ran ${esc(fmtTime(q.ranAt))}</div></div>
      <div class="lc live"><div class="lc-k">Live in your browser</div><div class="lc-v">${m.totalRows} <small>rows</small> · ${(m.engineMs ?? m.wallMs).toFixed(1)} <small>ms</small></div><div class="lc-s">${esc(modeText(m.store))} · ${fmt.format(m.counts.nodes)} nodes / ${fmt.format(m.counts.relationships)} rels opened in ${(m.loadMs / 1000).toFixed(2)} s · total ${((performance.now() - t0) / 1000).toFixed(1)} s</div></div>
      <div class="lc verdict ${same ? "ok" : "warn"}">${same ? "✓ same number of results" : `row count differs from exported answers (${m.totalRows} vs ${q.answers.length})`}</div>
    </div>
    <div class="table-wrap live-table"><table class="srctable"><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}${m.columns.length > cols.length ? `<th>+${m.columns.length - cols.length} cols</th>` : ""}</tr></thead>
    <tbody>${m.rows.slice(0, 10).map((r) => `<tr>${cols.map((c) => `<td>${cell(r[c])}</td>`).join("")}${m.columns.length > cols.length ? "<td></td>" : ""}</tr>`).join("")}</tbody></table></div>
    <p class="hint">Want to change it? Open this query in <a href="#console" class="to-console">Try a query</a>.</p>`;
}

/* ---------- agent session ---------- */
function mdLite(s: string) {
  return esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\n/g, "<br>");
}
function stepHtml(s: SessionStep, i: number, client = D.session?.client ?? "Agent") {
  if (s.role === "user") return `<div class="msg user" data-i="${i}"><div class="who">User</div><div class="bubble">${mdLite(s.text ?? "")}</div></div>`;
  if (s.role === "assistant") return `<div class="msg assistant" data-i="${i}"><div class="who">${esc(client)}</div><div class="bubble">${mdLite(s.text ?? "")}</div></div>`;
  if (s.role === "tool_call") {
    const inp = (s.input ?? {}) as Record<string, unknown>;
    const query = typeof inp.query === "string" ? inp.query : null;
    const rest = { ...inp };
    delete rest.query;
    return `<div class="msg tool" data-i="${i}"><div class="tool-card call">
      <div class="tool-head"><span class="tag">MCP tool call</span><span class="mono tname">${esc(s.tool)}</span><span class="muted">→ Relate · ${esc(D.meta.storePath)}</span></div>
      ${query ? `<pre class="cypher small"><code>${highlightCypher(query)}</code></pre>` : ""}
      ${Object.keys(rest).length ? `<div class="tc-args">${Object.entries(rest).map(([k, x]) => `<span><code>${esc(k)}</code> = <span class="mono">${esc(typeof x === "string" ? x : JSON.stringify(x))}</span></span>`).join("")}</div>` : ""}
    </div></div>`;
  }
  return `<div class="msg tool" data-i="${i}"><div class="tool-card result">
    <div class="tool-head"><span class="tag ok">result</span><span class="mono tname">${esc(s.tool)}</span></div>
    ${toolOutputHtml(s.output)}</div></div>`;
}
/** A tool result as people read it: rows as a table, a schema as a label table; the raw response stays one click away. */
function toolOutputHtml(output: unknown): string {
  let v: unknown = output;
  if (typeof v === "string") { try { v = JSON.parse(v); } catch { /* plain text */ } }
  const raw = typeof output === "string" ? output : JSON.stringify(output);
  let pretty = raw;
  try { pretty = JSON.stringify(JSON.parse(raw), null, 1); } catch { /* keep */ }
  const rawBox = `<details class="rawjson"><summary>raw response</summary><pre class="json">${esc(pretty)}</pre></details>`;
  const short = (x: unknown) => {
    if (x == null) return `<span class="muted">null</span>`;
    const t = typeof x === "object" ? JSON.stringify(x) : String(x);
    if (/^https?:\/\//.test(t)) return `<a href="${esc(t)}" target="_blank" rel="noopener noreferrer">${esc(t.replace(/^https?:\/\//, "").slice(0, 48))}${t.length > 56 ? "…" : ""}</a>`;
    return esc(t.length > 90 ? t.slice(0, 89) + "…" : t);
  };
  if (typeof v !== "object" || v == null) return `<pre class="txt">${esc(String(v ?? ""))}</pre>`;
  const o = v as Record<string, unknown>;
  if (Array.isArray(o.columns) && Array.isArray(o.rows)) {
    const cols = (o.columns as string[]).map(String);
    const rows = o.rows as Record<string, unknown>[];
    const ms = typeof o.elapsed_ms === "number" ? o.elapsed_ms : null;
    const shown = rows.slice(0, 8);
    return `<div class="tr-sum"><b>${rows.length}</b> row${rows.length === 1 ? "" : "s"}${ms != null ? ` · ${ms.toFixed(1)} ms in Relate` : ""}${rows.length > shown.length ? ` · first ${shown.length} shown` : ""}</div>
      <div class="table-wrap tr-table"><table class="srctable"><thead><tr>${cols.map((c) => `<th>${esc(c.replace(/^\w+\./, ""))}</th>`).join("")}</tr></thead>
      <tbody>${shown.map((r) => `<tr>${cols.map((c) => `<td>${short(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>${rawBox}`;
  }
  const entries = Object.entries(o).filter(([, x]) => x && typeof x === "object" && typeof (x as Record<string, unknown>).type === "string");
  if (entries.length && entries.length === Object.keys(o).length) {
    const rels = (x: Record<string, unknown>) => Object.entries((x.relationships ?? {}) as Record<string, Record<string, unknown>>)
      .map(([t, r]) => `${esc(t)}${Array.isArray(r.labels) ? ` → ${esc((r.labels as string[]).join(" | "))}` : ""}`).join("<br>");
    return `<div class="tr-sum">Graph schema · <b>${entries.filter(([, x]) => (x as Record<string, unknown>).type === "node").length}</b> labels</div>
      <div class="table-wrap tr-table"><table class="srctable"><thead><tr><th>label</th><th>count</th><th>properties</th><th>relationships</th></tr></thead>
      <tbody>${entries.map(([k, x]) => { const X = x as Record<string, unknown>; return `<tr><td><b>${esc(k)}</b> <span class="muted">${esc(String(X.type))}</span></td><td class="num">${typeof X.count === "number" ? fmt.format(X.count) : ""}</td><td class="props">${esc(Object.keys((X.properties ?? {}) as object).join(", "))}</td><td class="props">${rels(X)}</td></tr>`; }).join("")}</tbody></table></div>${rawBox}`;
  }
  return `<pre class="txt">${esc(pretty)}</pre>`;
}
function renderSession() {
  const sec = app.querySelector<HTMLElement>("#session")!;
  if (!D.session || !D.session.steps?.length) {
    sec.querySelector(".chat")!.innerHTML = `<p class="muted">No recorded MCP session in this build (mcp_session.json is optional).</p>`;
    sec.querySelectorAll("button").forEach((b) => ((b as HTMLButtonElement).disabled = true));
    return;
  }
  sec.querySelector(".sess-client")!.textContent = `· ${D.session.client ?? "MCP client"} ↔ Relate MCP`;
  sec.querySelector(".chat")!.innerHTML = D.session.steps.map((s, i) => stepHtml(s, i)).join("");
}
function renderVerifySession() {
  const s = D.verifySession;
  const section = app.querySelector("#recheck")!;
  const extras = s as unknown as Record<string, unknown> | null;
  section.querySelector(".verify-session-meta")!.innerHTML = s ? `<p class="hint">${esc(s.client ?? "Verifier agent")}${extras?.costUsd != null ? ` · $${esc(extras.costUsd)} (usage-equivalent, not an API charge)` : ""}${typeof extras?.durationMs === "number" ? ` · ${(extras.durationMs / 1000).toFixed(1)} s` : ""}${extras?.numTurns != null ? ` · ${esc(extras.numTurns)} turns` : ""} · recorded session</p>` : "";
  section.querySelector(".verify-chat")!.innerHTML = s?.steps?.length
    ? s.steps.map((step, i) => stepHtml(step, i, s.client ?? "Verifier agent")).join("")
    : `<p class="muted">No recorded verifier session in this build (verify_session.json is optional).</p>`;
}
let replayTimer = 0;
function replay() {
  const msgs = [...app.querySelectorAll<HTMLElement>("#session .chat .msg")];
  window.clearTimeout(replayTimer);
  msgs.forEach((m) => m.classList.add("hidden"));
  let i = 0;
  const next = () => {
    if (i >= msgs.length) return;
    const m = msgs[i++];
    m.classList.remove("hidden");
    m.classList.add("appear");
    m.scrollIntoView({ behavior: "smooth", block: "nearest" });
    const delay = m.classList.contains("user") ? 1400 : m.querySelector(".call") ? 1600 : m.querySelector(".result") ? 2000 : 2200;
    replayTimer = window.setTimeout(next, delay);
  };
  next();
}

/* ---------- wiring ---------- */
function wire() {
  app.querySelector(".qcards")!.addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest<HTMLElement>(".qcard");
    if (b) selectQuestion(b.dataset.q!);
  });
  const ol = app.querySelector(".answers")!;
  const pick = (e: Event) => {
    const li = (e.target as HTMLElement).closest<HTMLElement>(".answer");
    if (li) selectAnswer(curQ.answers.find((a) => String(a.rank) === li.dataset.rank) ?? null);
  };
  ol.addEventListener("click", pick);
  ol.addEventListener("keydown", (e) => (e as KeyboardEvent).key === "Enter" && pick(e));

  app.querySelector(".copy")!.addEventListener("click", async (e) => {
    const b = e.currentTarget as HTMLButtonElement;
    try {
      await navigator.clipboard.writeText(curQ.cypher);
      b.textContent = "Copied ✓";
    } catch {
      b.textContent = "Copy failed";
    }
    setTimeout(() => (b.textContent = "Copy"), 1500);
  });
  app.querySelector(".btn.live")!.addEventListener("click", runLive);

  app.querySelectorAll<HTMLButtonElement>(".gpanel .seg button").forEach((b) =>
    b.addEventListener("click", () => {
      app.querySelectorAll(".gpanel .seg button").forEach((x) => x.classList.toggle("on", x === b));
      graph.setMode(b.dataset.mode as "answers" | "full");
      app.querySelector(".gscope")!.textContent = b.dataset.mode === "full" ? "· whole graph, answer path lit" : "· answer subgraph";
      graph.showQuestion(curQ);
      graph.highlight(curA);
    }),
  );
  app.querySelector<HTMLInputElement>(".simtoggle")!.addEventListener("change", (e) => graph.setShowSimilar((e.target as HTMLInputElement).checked));
  app.querySelectorAll<HTMLButtonElement>("#sources .seg button").forEach((b) =>
    b.addEventListener("click", () => {
      app.querySelectorAll("#sources .seg button").forEach((x) => x.classList.toggle("on", x === b));
      auditAll = b.dataset.scope === "all";
      renderSources();
    }),
  );
  app.querySelector(".replay")!.addEventListener("click", replay);
  app.querySelector(".showall")!.addEventListener("click", () => {
    window.clearTimeout(replayTimer);
    app.querySelectorAll(".chat .msg").forEach((m) => m.classList.remove("hidden"));
  });

  graph.onNodeClick = (id) => {
    const a = curQ.answers.find((x) => x.path.nodeIds.includes(id));
    if (a && a !== curA) selectAnswer(a);
  };

  document.addEventListener("keydown", (e) => {
    if (getDataset() !== "demo") return;
    const t = e.target as HTMLElement;
    if (t.closest("input, textarea")) return;
    const qs = D.questions.questions;
    if (/^[1-9]$/.test(e.key) && qs[+e.key - 1]) selectQuestion(qs[+e.key - 1].id);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!curQ.answers.length) return;
      e.preventDefault();
      const i = curA ? curQ.answers.indexOf(curA) : -1;
      const n = Math.max(0, Math.min(curQ.answers.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)));
      selectAnswer(curQ.answers[n]);
    }
  });
  app.querySelector(".liveout")!.addEventListener("click", (e) => {
    if ((e.target as HTMLElement).closest(".to-console")) cx?.load(curQ.id);
  });
  window.addEventListener("hashchange", () => {
    const id = new URLSearchParams(location.hash.slice(1)).get("q");
    if (id && D.questions.questions.some((q) => q.id === id) && id !== curQ.id) {
      selectQuestion(id);
      document.getElementById("explore")?.scrollIntoView();
    }
  });
  window.addEventListener("resize", () => {
    cx?.resize();
    graph.resize();
    map.resize();
  });
}

async function main() {
  try {
    D = await loadData();
  } catch (e) {
    app.innerHTML = `<div class="loading error">Could not load data: ${esc((e as Error).message)}</div>`;
    return;
  }
  const hp = new URLSearchParams(location.hash.slice(1));
  curQ = D.questions.questions.find((q) => q.id === hp.get("q")) ?? D.questions.questions[0];
  shell();
  renderCoverage();
  renderAgentSays();
  renderReroute();
  renderBench();
  renderLegend();
  renderFacts();
  renderSession();
  renderVerifySession();
  void mountStoreUi(app.querySelector<HTMLElement>(".store-status")!, D);
  cx = mountConsole(app.querySelector<HTMLElement>("#console")!, D, demoDate(), (n) => nameHtml(n));
  graph = new GraphView(document.getElementById("cy")!, D);
  map = new MapView(document.getElementById("map")!, D);
  wire();
  app.querySelector(".dataset-switch")!.addEventListener("click", (e) => { if ((e.target as HTMLElement).closest("[data-dataset]")) resetReplay(); }, true);
  mountDatasets(app, () => { cx?.resize(); graph.resize(); map.resize(); });
  selectQuestion(curQ.id);
  const sec = hp.get("section");
  if (sec) document.getElementById(sec)?.scrollIntoView();
}
main();
