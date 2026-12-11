// "Try your own Cypher": an editable, read-only Cypher console on Relate WASM over the full exported graph.
import { type Data, type GNode, colorOf, esc, hopText, names } from "./data";
import { highlightCypher } from "./cypher";
import { ResultGraph, type ResultEls } from "./graph";
import { runRelate } from "./engine";
import { EXAMPLES } from "./examples";
import type { RNode, RRel } from "./relate-worker";

const MAX_ROWS = 200;
const fmt = new Intl.NumberFormat("en-US");

const isNode = (v: unknown): v is RNode => !!v && typeof v === "object" && typeof (v as RNode).$n === "string";
const isRel = (v: unknown): v is RRel => !!v && typeof v === "object" && typeof (v as RRel).$r === "string";

interface Ex { id: string; label: string; hint: string; query: string; params?: Record<string, unknown> }

export function mountConsole(root: HTMLElement, D: Data, demoDate: string, nameHtml: (n: GNode) => string) {
  const examples: Ex[] = [
    ...D.questions.questions.map((q, i) => ({
      // Use the exported query. Evening walk already binds p through its final
      // WITH; projecting it also gives the console a graph without changing rows.
      id: q.id, label: `${i + 1}. ${q.title}`, hint: `the same query as question ${i + 1}${q.id === "walk_chain" ? ", also returning its path" : ""}: ${q.questionEn}`,
      query: q.id === "walk_chain" ? q.cypher.trim().replace(/^RETURN /m, "RETURN p, ") : q.cypher.trim(), params: q.params as Record<string, unknown>,
    })),
    ...EXAMPLES.filter((e) => (!e.needsVectors || D.hasVectors) && !D.questions.questions.some((q) => q.id === e.id)),
  ];
  root.innerHTML = `
    <div class="phead">
      <h2>Try your own Cypher <span class="muted">· Relate WASM in your browser, read-only</span></h2>
      <span class="hint">${fmt.format(D.meta.counts.nodes)} nodes · ${fmt.format(D.meta.counts.relationships)} relationships, rebuilt from graph.json${D.hasVectors ? " + stored embeddings" : ""}</span>
    </div>
    <div class="cx-chips" role="group" aria-label="Example queries">
      ${examples.map((e) => `<button class="cx-chip" data-ex="${esc(e.id)}" title="${esc(e.hint)}">${esc(e.label)}</button>`).join("")}
    </div>
    <div class="cx-editor">
      <pre class="cypher cx-hl" aria-hidden="true"><code></code></pre>
      <textarea class="cx-text" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Cypher query"></textarea>
    </div>
    <div class="cx-bar">
      <button class="btn live cx-run" title="Ctrl+Enter">▶ Run <kbd>Ctrl</kbd><kbd>Enter</kbd></button>
      <label class="cx-param" title="Every example reads the demo date from this parameter, so the answers are reproducible. It is not today's date.">
        <code>$date</code> <input type="date" class="cx-date" value="${esc(demoDate)}" /></label>
      <span class="cx-bound" title="Parameters bound from the selected example (queries/params.json); $date comes from the date input"></span>
      <span class="cx-rules">read-only (writes are refused) · first ${MAX_ROWS} rows shown · 10 s time limit</span>
    </div>
    <div class="cx-status" hidden></div>
    <div class="cx-out" hidden>
      <div class="table-wrap cx-table"></div>
      <div class="cx-graphbox"><div class="cx-ghead">Returned nodes and paths</div><div class="cx-graph"></div></div>
    </div>`;

  const ta = root.querySelector<HTMLTextAreaElement>(".cx-text")!;
  const hl = root.querySelector<HTMLElement>(".cx-hl code")!;
  const pre = root.querySelector<HTMLElement>(".cx-hl")!;
  const status = root.querySelector<HTMLElement>(".cx-status")!;
  const out = root.querySelector<HTMLElement>(".cx-out")!;
  const runBtn = root.querySelector<HTMLButtonElement>(".cx-run")!;
  const dateIn = root.querySelector<HTMLInputElement>(".cx-date")!;
  let cur: Ex = examples[0];
  let rg: ResultGraph | null = null;

  const paint = () => {
    hl.innerHTML = highlightCypher(ta.value) + "\n";
    pre.scrollTop = ta.scrollTop;
    pre.scrollLeft = ta.scrollLeft;
  };
  const load = (e: Ex) => {
    cur = e;
    ta.value = e.query;
    paint();
    root.querySelectorAll<HTMLElement>(".cx-chip").forEach((b) => b.classList.toggle("on", b.dataset.ex === e.id));
    const extra = Object.entries(e.params ?? {}).filter(([k]) => k !== "date");
    root.querySelector(".cx-bound")!.innerHTML = extra.map(([k, v]) => `<code>$${esc(k)}</code> = <span class="mono">${esc(JSON.stringify(v))}</span>`).join(" · ");
  };
  ta.addEventListener("input", paint);
  ta.addEventListener("scroll", () => { pre.scrollTop = ta.scrollTop; pre.scrollLeft = ta.scrollLeft; });
  ta.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); run(); }
    if (ev.key === "Tab" && !ev.shiftKey) {
      ev.preventDefault();
      ta.setRangeText("  ", ta.selectionStart, ta.selectionEnd, "end");
      paint();
    }
  });
  root.querySelector(".cx-chips")!.addEventListener("click", (ev) => {
    const b = (ev.target as HTMLElement).closest<HTMLElement>(".cx-chip");
    const e = b && examples.find((x) => x.id === b.dataset.ex);
    if (e) { load(e); run(); }
  });
  runBtn.addEventListener("click", run);
  load(cur);

  /* ---------- rendering ---------- */
  const nodeOf = (v: RNode): GNode =>
    D.nodeById.get(v.$n) ?? { id: v.$n, label: v.labels[0] ?? "?", name: String(v.props.name ?? v.$n), nameKo: v.props.nameKo as string | undefined, props: {} };
  const nodeChip = (v: RNode) => {
    const n = nodeOf(v);
    return `<span class="cx-node" style="--c:${colorOf(n.label)}"><i>${esc(n.label)}</i>${nameHtml(n)}</span>`;
  };
  const relChip = (r: RRel) => `<span class="cx-rel">${esc(r.type)}${hopText({ id: r.$r, type: r.type, source: r.s, target: r.t, props: r.props as Record<string, never> }) !== r.type.toLowerCase() ? ` · ${esc(hopText({ id: r.$r, type: r.type, source: r.s, target: r.t, props: r.props as Record<string, never> }))}` : ""}</span>`;
  const cell = (v: unknown): string => {
    if (v == null) return `<span class="muted">null</span>`;
    if (isNode(v)) return nodeChip(v);
    if (isRel(v)) return relChip(v);
    if (Array.isArray(v)) {
      if (v.length && v.every((x) => isNode(x) || isRel(x)))
        return `<span class="cx-path">${v.map((x, i) => {
          if (isNode(x)) return nodeChip(x);
          // a hop can run against the relationship's direction in an undirected pattern
          const prev = v[i - 1], fwd = !isNode(prev) || (x as RRel).s === prev.$n;
          return fwd ? `<span class="arrow">─</span>${relChip(x as RRel)}<span class="arrow">→</span>` : `<span class="arrow">←</span>${relChip(x as RRel)}<span class="arrow">─</span>`;
        }).join("")}</span>`;
      const t = JSON.stringify(v);
      return esc(t.length > 160 ? t.slice(0, 159) + "…" : t);
    }
    if (typeof v === "object") { const t = JSON.stringify(v); return `<span class="mono">${esc(t.length > 160 ? t.slice(0, 159) + "…" : t)}</span>`; }
    const t = String(v);
    if (/^https?:\/\//.test(t)) return `<a href="${esc(t)}" target="_blank" rel="noopener noreferrer">${esc(t.replace(/^https?:\/\//, "").slice(0, 60))}</a>`;
    return esc(t.length > 160 ? t.slice(0, 159) + "…" : t);
  };

  /** Nodes and relationships in the rows, for the graph. Nodes without returned relationships get their graph.json edges. */
  const elements = (rows: Record<string, unknown>[]): ResultEls => {
    const nodes = new Map<string, ResultEls["nodes"][number]>();
    const edges = new Map<string, ResultEls["edges"][number]>();
    const paths = new Map<string, string[]>();
    const addNode = (id: string, fallback?: RNode) => {
      if (nodes.has(id) || nodes.size >= 150) return;
      const n = D.nodeById.get(id) ?? (fallback ? nodeOf(fallback) : undefined);
      if (!n) return;
      const nm = names(n);
      nodes.set(id, { id, label: n.label, name: nm.en, ko: nm.ko });
    };
    const walk = (v: unknown) => {
      if (isNode(v)) addNode(v.$n, v);
      else if (isRel(v)) {
        addNode(v.s); addNode(v.t);
        edges.set(v.$r, { id: v.$r, type: v.type, source: v.s, target: v.t, hop: hopText({ id: v.$r, type: v.type, source: v.s, target: v.t, props: v.props as Record<string, never> }) });
      } else if (Array.isArray(v)) {
        if (v.length > 1 && v.every((x) => isNode(x) || isRel(x))) { const ids = v.filter(isNode).map((x) => x.$n); paths.set(ids.join(" "), ids); }
        v.forEach(walk);
      } else if (v && typeof v === "object") Object.values(v).forEach(walk);
    };
    rows.forEach((r) => Object.values(r).forEach(walk));
    if (!edges.size && nodes.size > 1)
      for (const e of D.graph.edges)
        if (e.type !== "SIMILAR_TO" && nodes.has(e.source) && nodes.has(e.target)) edges.set(e.id, { id: e.id, type: e.type, source: e.source, target: e.target, hop: hopText(e) });
    return { nodes: [...nodes.values()], edges: [...edges.values()], paths: [...paths.values()] };
  };

  /** Before the first run: the exported result of a fixed question (from data/golmok.rl via the CLI), so the panel is never empty. */
  function showExported(e: Ex) {
    const q = D.questions.questions.find((x) => x.id === e.id);
    if (!q) return;
    status.hidden = false;
    status.className = "cx-status ok";
    status.innerHTML = `<b>${q.answers.length}</b> row${q.answers.length === 1 ? "" : "s"} · <b>${q.elapsedMs}</b> ms <span class="muted">· exported result of this query on <span class="mono">${esc(D.meta.storePath)}</span> (Relate CLI). Press <b>▶ Run</b> to run it live in your browser, or edit it first.</span>`;
    out.hidden = false;
    const pathCell = (ids: string[]) => `<span class="cx-path">${ids.map((id) => D.nodeById.get(id)).filter((n): n is GNode => !!n && n.label !== "Source")
      .map((n) => `<span class="cx-node" style="--c:${colorOf(n.label)}"><i>${esc(n.label)}</i>${nameHtml(n)}</span>`).join(`<span class="arrow">→</span>`)}</span>`;
    root.querySelector(".cx-table")!.innerHTML = q.answers.length
      ? `<table class="srctable"><thead><tr><th>#</th><th>path</th><th>receipts</th></tr></thead><tbody>${q.answers
          .map((a) => `<tr><td class="num">${a.rank}</td><td>${pathCell(a.path.nodeIds)}</td><td class="num">${a.sources.length}</td></tr>`).join("")}</tbody></table>`
      : `<p class="muted cx-empty">No rows for this question on the demo date.</p>`;
    const nodes = new Map<string, ResultEls["nodes"][number]>();
    const edges = new Map<string, ResultEls["edges"][number]>();
    const paths: string[][] = [];
    for (const a of q.answers) {
      for (const id of a.path.nodeIds) { const n = D.nodeById.get(id); if (n && !nodes.has(id)) { const nm = names(n); nodes.set(id, { id, label: n.label, name: nm.en, ko: nm.ko }); } }
      for (const id of a.path.edgeIds) { const x = D.edgeById.get(id); if (x && nodes.has(x.source) && nodes.has(x.target)) edges.set(id, { id, type: x.type, source: x.source, target: x.target, hop: hopText(x) }); }
      paths.push(a.path.nodeIds.filter((id) => nodes.has(id)));
    }
    const gb = root.querySelector<HTMLElement>(".cx-graphbox")!;
    gb.hidden = !nodes.size;
    out.classList.toggle("nograph", !nodes.size);
    if (nodes.size) {
      rg ??= new ResultGraph(root.querySelector<HTMLElement>(".cx-graph")!);
      rg.show({ nodes: [...nodes.values()], edges: [...edges.values()], paths });
      root.querySelector(".cx-ghead")!.textContent = `Exported answer paths · ${nodes.size} nodes, ${edges.size} relationships`;
    }
  }
  showExported(cur);

  let seq = 0;
  async function run() {
    const my = ++seq;
    const query = ta.value.trim();
    if (!query) return;
    runBtn.disabled = true;
    status.hidden = false;
    status.className = "cx-status";
    status.innerHTML = `<span class="spinner"></span><span class="lt">Starting…</span>`;
    const t0 = performance.now();
    // the selected example's own parameters (e.g. $eventId, $keyword), with $date from the date input
    const params = { ...(cur.params ?? {}), date: dateIn.value || demoDate };
    const m = await runRelate({ query, params, console: true, maxRows: MAX_ROWS }, (t) => {
      const lt = status.querySelector(".lt");
      if (lt && my === seq) lt.textContent = t;
    });
    if (my !== seq) return;
    runBtn.disabled = false;
    if (m.type === "error" || m.error) {
      const msg = m.type === "error" ? m.message : m.error!;
      status.className = "cx-status err";
      const ours = /^This console is read-only|^vectors\.json is not available/.test(msg);
      status.innerHTML = `<b>Query failed.</b> <span class="muted">${ours ? "Console:" : "Relate's message:"}</span><pre class="json">${esc(msg)}</pre>${/read access mode|read-only/i.test(msg) ? "" : `<span class="muted">Tip: labels are Event, Venue, Place (also :Restaurant / :Attraction), Source, Course, Area, District, Kind, Heritage. Dates are Cypher dates: compare with <code>date($date)</code>.</span>`}`;
      out.hidden = true;
      return;
    }
    const total = ((performance.now() - t0) / 1000).toFixed(1);
    status.className = "cx-status ok";
    status.innerHTML = `<b>${fmt.format(m.totalRows)}</b> row${m.totalRows === 1 ? "" : "s"} · <b>${(m.engineMs ?? m.wallMs).toFixed(1)}</b> ms in Relate WASM` +
      (m.totalRows > m.rows.length ? ` · <span class="warn-text">showing the first ${m.rows.length}; add LIMIT to narrow it</span>` : "") +
      ` <span class="muted">· graph rebuilt in memory in ${(m.loadMs / 1000).toFixed(2)} s${m.vectors ? `, ${m.vectors.loaded} embeddings` : ""}${+total >= 0.1 ? ` · ${total} s including start-up` : ""}</span>`;
    out.hidden = false;
    root.querySelector(".cx-table")!.innerHTML = m.rows.length
      ? `<table class="srctable"><thead><tr>${m.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${m.rows
          .map((r) => `<tr>${m.columns.map((c) => `<td>${cell(r[c])}</td>`).join("")}</tr>`)
          .join("")}</tbody></table>`
      : `<p class="muted cx-empty">No rows. Try another keyword or date.</p>`;
    const els = elements(m.rows);
    const gb = root.querySelector<HTMLElement>(".cx-graphbox")!;
    gb.hidden = !els.nodes.length;
    out.classList.toggle("nograph", !els.nodes.length);
    if (els.nodes.length) {
      rg ??= new ResultGraph(root.querySelector<HTMLElement>(".cx-graph")!);
      rg.show(els);
      root.querySelector(".cx-ghead")!.textContent = `Returned nodes and paths · ${els.nodes.length} nodes, ${els.edges.length} relationships`;
    }
  }
  return {
    resize: () => rg?.resize(),
    /** put an example (e.g. a fixed question id) in the editor */
    load: (id: string) => { const e = examples.find((x) => x.id === id); if (e) load(e); },
  };
}
