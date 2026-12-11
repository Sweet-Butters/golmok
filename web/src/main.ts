import "./style.css";
import {
  type Data, type Question, type Answer, type SessionStep,
  loadData, ageDays, STALE_DAYS, LABEL_ORDER, colorOf, esc,
} from "./data";
import { highlightCypher } from "./cypher";
import { GraphView } from "./graph";
import { MapView } from "./map";

const app = document.getElementById("app")!;
const fmt = new Intl.NumberFormat("en-US");

let D: Data;
let graph: GraphView;
let map: MapView;
let curQ: Question;
let curA: Answer | null = null;
let auditAll = false;

const QUESTION_HINT: Record<string, string> = {
  tonight: "Event → Venue → walk → Place → Source",
  extend_course: "Course → last stop → walk → Place → Heritage → Source",
  trust_audit: "Place → Source, aged > 30 days",
};

function fmtTime(iso: string) {
  const d = new Date(iso);
  if (isNaN(+d)) return iso;
  return d.toLocaleString("en-GB", { timeZone: "Asia/Seoul", year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" }) + " KST";
}

function shell() {
  const m = D.meta;
  app.innerHTML = `
  <header class="top">
    <div class="brand">
      <div class="logo" aria-hidden="true"><span></span><span></span><span></span></div>
      <div>
        <h1>Golmok <span class="dash">—</span> <span class="sub">connected local context for agents, powered by Relate</span></h1>
        <div class="tagline">Seoul events → venue → walkable 30+ year-old restaurants → sources, in one Relate file, served to AI agents over MCP.</div>
      </div>
    </div>
    <div class="badges">
      ${D.isMock ? `<span class="badge mock" title="These files are placeholders until the core exports real data">MOCK DATA</span>` : ""}
      <span class="badge"><b>Relate</b> ${esc(m.relateVersion)}</span>
      <span class="badge"><b>mode</b> ${esc(m.mode)}</span>
      <span class="badge mono"><b>store</b> ${esc(m.storePath)}</span>
      <span class="badge"><b>${fmt.format(m.counts.nodes)}</b> nodes</span>
      <span class="badge"><b>${fmt.format(m.counts.relationships)}</b> relationships</span>
    </div>
    <nav class="tabs">
      <a href="#explore">Explore</a><a href="#sources">Sources</a><a href="#session">Agent session</a><a href="#relate">How it uses Relate</a>
    </nav>
  </header>
  ${D.isMock ? `<div class="mockbar">Showing <b>mock</b> placeholder data with fictional names. The real build replaces these files with results exported from <code>${esc(m.storePath)}</code>.</div>` : ""}
  <main>
    <section id="explore">
      <div class="qcards" role="tablist"></div>
      <div class="explore-grid">
        <div class="panel qpanel">
          <div class="qdetail"></div>
          <div class="answers-head"><h3>Ranked answers</h3><span class="hint">click an answer to trace its path · keys ↑ ↓</span></div>
          <ol class="answers"></ol>
        </div>
        <div class="panel gpanel">
          <div class="phead">
            <h3>Graph <span class="muted gscope">· answer subgraph</span></h3>
            <div class="seg" role="group" aria-label="Graph scope">
              <button data-mode="answers" class="on">Answer paths</button><button data-mode="full">Whole graph</button>
            </div>
          </div>
          <div id="cy"></div>
          <div class="legend"></div>
        </div>
        <div class="panel mpanel">
          <div class="phead"><h3>Map <span class="muted">· walking hops</span></h3><span class="hint">numbers = hop order</span></div>
          <div id="map"></div>
        </div>
      </div>
      <div class="panel cypher-panel">
        <div class="phead">
          <h3>Cypher <span class="muted cyfile"></span></h3>
          <div class="cymeta"></div>
          <button class="btn copy">Copy</button>
        </div>
        <pre class="cypher"><code></code></pre>
      </div>
    </section>

    <section id="sources" class="panel">
      <div class="phead">
        <h2>Sources &amp; trust audit</h2>
        <div class="seg" role="group" aria-label="Audit scope">
          <button data-scope="q" class="on">This question</button><button data-scope="all">All questions</button>
        </div>
      </div>
      <p class="lead src-summary"></p>
      <div class="table-wrap"><table class="srctable"><thead><tr>
        <th>#</th><th>Fact (answer)</th><th>Publisher</th><th>Source URL</th><th>Retrieved</th><th>Age</th><th>Status</th>
      </tr></thead><tbody></tbody></table></div>
    </section>

    <section id="session" class="panel">
      <div class="phead">
        <h2>Agent session <span class="muted sess-client"></span></h2>
        <div class="row-gap"><button class="btn replay">▶ Replay</button><button class="btn showall">Show all</button></div>
      </div>
      <p class="lead">A recorded conversation where an AI agent answers a local question by calling the Relate MCP server's <code>read_cypher</code> tool on the same <code>${esc(m.storePath)}</code> file.</p>
      <div class="chat"></div>
    </section>

    <section id="relate" class="panel">
      <h2>How it uses Relate</h2>
      <div class="relate-grid">
        <div>
          <ol class="flow">
            <li><b>Build one file.</b> The Python core loads Seoul open data (events, venues, long-running restaurants, heritage, walking courses) and writes it as a graph into a single Relate store: <code>${esc(m.storePath)}</code>.</li>
            <li><b>Connect by walking.</b> <code>NEAR</code> relationships carry real walking distance (meters, minutes), so “within a 7-minute walk” is a graph hop, not a guess.</li>
            <li><b>Ask in Cypher.</b> Each question on this page is a fixed Cypher file run against that store. The exact query text, its parameters, run time and results are exported to JSON.</li>
            <li><b>Show, don’t fake.</b> This page only renders those exported files. It does not compute, rank or invent answers; every path, timing and source here came out of Relate.</li>
            <li><b>Serve agents.</b> The same file is opened by the Relate MCP server, so Claude Code (or any MCP client) can call <code>read_cypher</code> and get the same connected, sourced context.</li>
          </ol>
          ${D.isMock ? `<p class="warn-note">Current files are <b>mock</b> placeholders (marked <code>"mock": true</code>). Running <code>python -m golmok export</code> overwrites them with real results.</p>` : ""}
        </div>
        <div class="facts"></div>
      </div>
    </section>
  </main>
  <footer>Golmok · Relate hackathon entry · Map data &copy; OpenStreetMap contributors · Data snapshot built ${esc(fmtTime(m.builtAt))}</footer>`;
}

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
        <div class="qfoot"><span>${q.answers.length} answers</span><span>${q.elapsedMs} ms</span><span class="qhint">${esc(QUESTION_HINT[q.id] ?? "")}</span></div>
      </div>
    </button>`,
    )
    .join("");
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
    ${q.questionKo ? `<p class="qko">${esc(q.questionKo)}</p>` : ""}
    <div class="stats">
      <div class="stat"><div class="v">${q.elapsedMs}<small> ms</small></div><div class="k">query time</div></div>
      <div class="stat"><div class="v">${q.answers.length}</div><div class="k">answers</div></div>
      <div class="stat"><div class="v small">${esc(fmtTime(q.ranAt))}</div><div class="k">ran at</div></div>
    </div>`;
  const ol = app.querySelector(".answers")!;
  ol.scrollTop = 0;
  ol.innerHTML = q.answers.length
    ? q.answers
        .map((a) => {
          const stale = a.sources.filter((s) => ageDays(s.retrievedOn, q.ranAt) > STALE_DAYS).length;
          return `<li class="answer" data-rank="${a.rank}" tabindex="0">
        <div class="rank">${a.rank}</div>
        <div class="abody">
          <div class="asum">${esc(a.summaryEn)}</div>
          <div class="ameta">${pathChips(a)}
            ${a.score != null ? `<span class="score">score ${a.score}</span>` : ""}
            <span class="srcn">${a.sources.length} source${a.sources.length === 1 ? "" : "s"}</span>
            ${stale ? `<span class="stale-pill">${stale} stale</span>` : ""}
          </div>
        </div></li>`;
        })
        .join("")
    : `<li class="empty">No rows returned for this question.</li>`;

  const code = app.querySelector(".cypher code")!;
  code.innerHTML = highlightCypher(q.cypher);
  const fileMatch = q.cypher.match(/queries\/[\w.-]+\.cypher/);
  app.querySelector(".cyfile")!.textContent = fileMatch ? `· ${fileMatch[0]}` : "";
  app.querySelector(".cymeta")!.innerHTML = `<span><b>params</b> <span class="mono">${esc(params)}</span></span><span><b>elapsed</b> ${q.elapsedMs} ms</span>`;
}

function renderLegend() {
  const present = new Set(D.graph.nodes.map((n) => n.label));
  app.querySelector(".legend")!.innerHTML = LABEL_ORDER.filter((l) => present.has(l))
    .map((l) => `<span class="lg"><i style="--c:${colorOf(l)}"></i>${l}</span>`)
    .join("");
}

function selectAnswer(a: Answer | null) {
  curA = a;
  const ol = app.querySelector<HTMLElement>(".answers")!;
  app.querySelectorAll<HTMLElement>(".answer").forEach((li) => {
    const on = !!a && li.dataset.rank === String(a.rank);
    li.classList.toggle("on", on);
    if (on && (li.offsetTop < ol.scrollTop || li.offsetTop + li.offsetHeight > ol.scrollTop + ol.clientHeight))
      ol.scrollTo({ top: li.offsetTop - 8, behavior: "smooth" });
  });
  graph.highlight(a);
  map.highlight(a);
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

function renderSources() {
  const qs = auditAll ? D.questions.questions : [curQ];
  const rows: string[] = [];
  let total = 0, stale = 0;
  const urls = new Set<string>();
  for (const q of qs)
    for (const a of q.answers)
      for (const s of a.sources) {
        total++;
        urls.add(s.url);
        const age = ageDays(s.retrievedOn, q.ranAt);
        const isStale = age > STALE_DAYS;
        if (isStale) stale++;
        const on = !auditAll && curA && a.rank === curA.rank;
        rows.push(`<tr class="${isStale ? "stale" : ""}${on ? " on" : ""}">
          <td class="num">${auditAll ? `${esc(q.title)} · ` : ""}${a.rank}</td>
          <td class="fact">${esc(a.summaryEn)}</td>
          <td>${esc(s.publisher)}</td>
          <td class="url"><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.url)}</a></td>
          <td class="mono">${esc(s.retrievedOn)}</td>
          <td class="num">${age} d</td>
          <td>${isStale ? `<span class="flag bad">older than ${STALE_DAYS} days</span>` : `<span class="flag ok">fresh</span>`}</td>
        </tr>`);
      }
  app.querySelector(".srctable tbody")!.innerHTML = rows.join("") || `<tr><td colspan="7" class="empty">No sources.</td></tr>`;
  app.querySelector(".src-summary")!.innerHTML =
    `<b>${total}</b> fact–source links across <b>${urls.size}</b> distinct sources. ` +
    (stale
      ? `<span class="bad-text"><b>${stale}</b> rely on a source retrieved more than ${STALE_DAYS} days before the query ran</span> — an agent should re-check these before answering.`
      : `All sources were retrieved within ${STALE_DAYS} days of the query.`) +
    ` Age is measured from <code>retrievedOn</code> to the query's <code>ranAt</code>.`;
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
    </dl>
    ${byLabel.length ? `<h4>Nodes by label</h4>${bars(byLabel, maxL, true)}` : ""}
    ${byType.length ? `<h4>Relationships by type</h4>${bars(byType, maxT, false)}` : ""}`;
}

/* ---------- Agent session ---------- */
function mdLite(s: string) {
  return esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\n/g, "<br>");
}
function stepHtml(s: SessionStep, i: number) {
  if (s.role === "user") return `<div class="msg user" data-i="${i}"><div class="who">User</div><div class="bubble">${mdLite(s.text ?? "")}</div></div>`;
  if (s.role === "assistant") return `<div class="msg assistant" data-i="${i}"><div class="who">${esc(D.session?.client ?? "Agent")}</div><div class="bubble">${mdLite(s.text ?? "")}</div></div>`;
  if (s.role === "tool_call") {
    const inp = (s.input ?? {}) as Record<string, unknown>;
    const query = typeof inp.query === "string" ? inp.query : null;
    const rest = { ...inp };
    delete rest.query;
    return `<div class="msg tool" data-i="${i}"><div class="tool-card call">
      <div class="tool-head"><span class="tag">MCP tool call</span><span class="mono tname">${esc(s.tool)}</span><span class="muted">→ Relate · ${esc(D.meta.storePath)}</span></div>
      ${query ? `<pre class="cypher small"><code>${highlightCypher(query)}</code></pre>` : ""}
      ${Object.keys(rest).length ? `<pre class="json">${esc(JSON.stringify(rest, null, 2))}</pre>` : ""}
    </div></div>`;
  }
  const out = typeof s.output === "string" ? s.output : JSON.stringify(s.output, null, 2);
  return `<div class="msg tool" data-i="${i}"><div class="tool-card result">
    <div class="tool-head"><span class="tag ok">result</span><span class="mono tname">${esc(s.tool)}</span></div>
    <pre class="json">${esc(out)}</pre></div></div>`;
}
function renderSession() {
  const sec = app.querySelector<HTMLElement>("#session")!;
  if (!D.session || !D.session.steps?.length) {
    sec.querySelector(".chat")!.innerHTML = `<p class="muted">No recorded MCP session in this build (mcp_session.json is optional).</p>`;
    sec.querySelectorAll("button").forEach((b) => ((b as HTMLButtonElement).disabled = true));
    return;
  }
  sec.querySelector(".sess-client")!.textContent = `· ${D.session.client ?? "MCP client"} ↔ Relate MCP`;
  sec.querySelector(".chat")!.innerHTML = D.session.steps.map(stepHtml).join("");
}
let replayTimer = 0;
function replay() {
  const msgs = [...app.querySelectorAll<HTMLElement>(".chat .msg")];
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

  app.querySelectorAll<HTMLButtonElement>(".gpanel .seg button").forEach((b) =>
    b.addEventListener("click", () => {
      app.querySelectorAll(".gpanel .seg button").forEach((x) => x.classList.toggle("on", x === b));
      graph.setMode(b.dataset.mode as "answers" | "full");
      app.querySelector(".gscope")!.textContent = b.dataset.mode === "full" ? "· whole graph, answer path lit" : "· answer subgraph";
      graph.showQuestion(curQ);
      graph.highlight(curA);
    }),
  );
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
  window.addEventListener("resize", () => {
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
  const want = new URLSearchParams(location.hash.slice(1)).get("q");
  curQ = D.questions.questions.find((q) => q.id === want) ?? D.questions.questions[0];
  shell();
  renderLegend();
  renderFacts();
  renderSession();
  graph = new GraphView(document.getElementById("cy")!, D);
  map = new MapView(document.getElementById("map")!, D);
  wire();
  selectQuestion(curQ.id);
  const sec = new URLSearchParams(location.hash.slice(1)).get("section");
  if (sec) document.getElementById(sec)?.scrollIntoView();
}
main();
