import { esc, linkNote } from "./data";
import { getDataset, setDataset, runRelate, type Dataset } from "./engine";
import { canonical, queryExports, type QueryExport } from "./store-ui";
import { highlightCypher } from "./cypher";
import { displayEventName, districtOf } from "./venue-label";
import { placeBlurb } from "./places";
import { SEOUL_VENUE_DISTRICT } from "./seoul-venue-districts";

interface SubsetManifest {
  counts: { byLabel: Record<string, number> };
  rules: { exactForDatesUpTo: string };
}

/** Preserve the mounted demo, including the selected answer, receipts and edited console. */
export function mountDatasets(root: HTMLElement, resizeDemo: () => void) {
  const panel = root.querySelector<HTMLElement>("#seoul-dataset")!;
  const demo = root.querySelector<HTMLElement>("#demo-dataset")!;
  const tabs = root.querySelector<HTMLElement>(".topbar .tabs")!;
  panel.innerHTML = `<h1>Find an evening across Seoul</h1>
    <p class="seoul-banner" role="status">Loading Seoul public data…</p>
    <div class="seoul-controls">
      <button class="btn seoul-query" data-query="0">Find a free evening</button>
      <button class="btn seoul-query" data-query="1">Explore around Hongdae</button>
      <button class="btn" disabled>Official-page re-checks · Demo only</button>
      <label>Listing date <input class="seoul-date" type="date" value="2026-12-11" max="2026-12-11" required></label>
      <button class="btn seoul-verify">Compare browser and saved results</button>
    </div>
    <p class="hint">Choose a date to find free evening listings paired with restaurants licensed at least 30 years ago, within a 10-minute estimated walk.
    Hongdae covers a 2 km radius around the station. Dates are supported through December 11, 2026.
    Walks use straight-line distances. Check opening hours before visiting; an old licence does not prove the restaurant has been open ever since.</p>
    <div class="seoul-verdict" role="status" aria-live="polite"></div>
    <div class="seoul-status" role="status" aria-live="polite"></div>
    <ol class="seoul-answers"></ol>
    <details class="seoul-cypher"><summary>See the query and its parameters</summary><pre class="cypher"><code></code></pre><pre class="seoul-params"></pre></details>`;
  const banner = panel.querySelector<HTMLElement>(".seoul-banner")!;
  const status = panel.querySelector<HTMLElement>(".seoul-status")!;
  const answers = panel.querySelector<HTMLElement>(".seoul-answers")!;
  const verdict = panel.querySelector<HTMLElement>(".seoul-verdict")!;
  const date = panel.querySelector<HTMLInputElement>(".seoul-date")!;
  const verify = panel.querySelector<HTMLButtonElement>(".seoul-verify")!;
  const queryButtons = [...panel.querySelectorAll<HTMLButtonElement>(".seoul-query")];
  let loaded: Promise<QueryExport[]> | null = null;
  let current = 0;
  let busy = false;

  async function load() {
    loaded ??= (async () => {
      const [response, queries] = await Promise.all([fetch("./data/seoul/subset.manifest.json"), queryExports("seoul")]);
      if (!response.ok) throw new Error(`Seoul manifest unavailable (HTTP ${response.status})`);
      const manifest: SubsetManifest = await response.json();
      banner.textContent = `Explore ${manifest.counts.byLabel.Event.toLocaleString("en-US")} event listings and ${manifest.counts.byLabel.Restaurant.toLocaleString("en-US")} nearby restaurants from Seoul public data, prepared December 12, 2026 (KST). This browser subset has no later official-page checks; use Demo to see those receipts.`;
      date.max = manifest.rules.exactForDatesUpTo;
      return queries;
    })();
    try { return await loaded; }
    catch (e) { loaded = null; throw e; }
  }
  function lock(value: boolean) {
    busy = value;
    verify.disabled = value;
    queryButtons.forEach(b => { b.disabled = value; });
    date.disabled = value;
  }
  const fmtDate = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });
  const source = (url: unknown, label: string, retrieved: unknown) =>
    typeof url === "string" && /^https?:\/\//.test(url)
      ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}</a> · retrieved ${esc(retrieved)}${linkNote(url)}` : "";
  /** Plain-English "where is this" line: the venue's district, or Hongdae for the Hongdae search. */
  const whereHtml = (r: Record<string, unknown>) => {
    const district = districtOf(r.venue) ?? (typeof r.venueId === "string" ? SEOUL_VENUE_DISTRICT[r.venueId] : undefined);
    const name = district ?? (typeof r.metersFromHongdae === "number" ? "Hongdae" : null);
    const blurb = placeBlurb(name);
    if (!name || !blurb) return "";
    const lead = district ? `In ${district}` : `${Number(r.metersFromHongdae).toLocaleString("en-US")} m from Hongdae`;
    return `<p class="where">${esc(lead)} · ${esc(blurb)}</p>`;
  };
  const renderRows = (rows: Record<string, unknown>[]) => {
    answers.innerHTML = rows.length ? rows.map(r => `<li class="seoul-answer">
      <h2>${esc(r.event)}</h2>${displayEventName(r.eventName, r.venue) ? `<p>${esc(displayEventName(r.eventName, r.venue))}</p>` : ""}${whereHtml(r)}
      <p><b>${esc(r.venue)}</b> · ${esc(r.kind)} · free · ${r.runsUntil === "?" ? "time unspecified" : `listed until ${esc(r.runsUntil)}`}<br>
      Schedule: ${esc(r.schedule)}</p>
      <p class="seoul-pair">→ <b>${esc(r.restaurantKo)}</b> · ${esc(r.restaurant)} <abbr class="mt" title="Romanized from Korean by Golmok">ROM</abbr><br>
      <b>${esc(r.meters)} m</b> · ${esc(r.walkMin)} min estimated walk · licensed ${esc(r.licensedSince)} (${esc(r.years)} years)</p>
      <p class="hint">${source(r.eventSource, "Event public record", r.eventRetrievedOn)}<br>${source(r.placeSource, "Restaurant licence record", r.placeRetrievedOn)}</p>
      <p class="hint">Check the linked listing and restaurant hours before visiting. Source pages may be in Korean.</p>
    </li>`).join("") : '<li>No event-and-restaurant pairs match this date, walk limit and restaurant licence age. Try another date or the other search.</li>';
  };
  async function run(index: number) {
    if (busy) return;
    const start = performance.now();
    current = index;
    lock(true);
    answers.replaceChildren();
    status.dataset.state = "running";
    status.textContent = "Loading All of Seoul…";
    try {
      if (!date.value || date.value > date.max) {
        status.dataset.state = "empty";
        status.textContent = `No Seoul-wide data for this date. Try a date on or before ${fmtDate(date.max)}.`;
        return;
      }
      const queries = await load();
      const q = queries[index];
      const params = { ...q.params, date: date.value };
      panel.querySelector(".seoul-cypher code")!.innerHTML = highlightCypher(q.cypher);
      panel.querySelector(".seoul-params")!.textContent = JSON.stringify(params, null, 2);
      queryButtons.forEach((b, i) => b.setAttribute("aria-pressed", String(i === index)));
      const result = await runRelate({ query: q.cypher, params, console: true }, text => { status.textContent = text; }, "seoul");
      if (result.type === "error" || result.error) throw new Error(result.type === "error" ? result.message : result.error!);
      renderRows(result.rows);
      status.dataset.state = "passed";
      status.textContent = `${index === 1 ? "Around Hongdae" : "Tonight"}: ${result.totalRows} ${result.totalRows === 1 ? "result" : "results"} · ${date.value} · ${((performance.now() - start) / 1000).toFixed(2)} s including load · ${(result.engineMs ?? result.wallMs).toFixed(1)} ms in Relate WASM`;
    } catch (e) {
      status.dataset.state = "failed";
      status.textContent = `Could not load these Seoul results: ${(e as Error).message}`;
    } finally { lock(false); }
  }
  verify.onclick = async () => {
    if (busy) return;
    lock(true);
    verdict.dataset.state = "running";
    verdict.textContent = "Comparing both Seoul queries with their checksum-verified CLI export…";
    try {
      const queries = await load();
      const results: string[] = [];
      for (const q of queries) {
        const result = await runRelate({ query: q.cypher, params: q.params, console: true }, () => {}, "seoul");
        if (result.type === "error" || result.error) throw new Error(result.type === "error" ? result.message : result.error!);
        if (canonical(result.columns) !== canonical(q.columns) || canonical(result.rows) !== canonical(q.rows)) throw new Error(`Rows differ: ${q.file}`);
        results.push(`${q.file}: ${result.totalRows} identical rows`);
      }
      verdict.dataset.state = "passed";
      verdict.textContent = `Browser results match the saved export: ${results.join("; ")}. This checks matching query results, not whether a place is open or an event is available.`;
    } catch (e) {
      verdict.dataset.state = "failed";
      verdict.textContent = `Could not confirm matching query results: ${(e as Error).message}`;
    } finally { lock(false); }
  };
  queryButtons.forEach((b, i) => b.onclick = () => void run(i));
  date.onchange = () => void run(current);
  root.querySelectorAll<HTMLButtonElement>(".dataset-switch button").forEach(button => {
    button.onclick = () => {
      const dataset = button.dataset.dataset as Dataset;
      setDataset(dataset);
      root.querySelectorAll<HTMLButtonElement>(".dataset-switch button").forEach(b => b.setAttribute("aria-pressed", String(b === button)));
      demo.hidden = dataset !== "demo";
      panel.hidden = dataset !== "seoul";
      tabs.hidden = dataset !== "demo";
      if (dataset === "seoul") { if (!status.dataset.state || status.dataset.state === "failed") void run(0); }
      else requestAnimationFrame(resizeDemo);
    };
  });
  window.addEventListener("hashchange", () => {
    if (getDataset() === "seoul") root.querySelector<HTMLButtonElement>('[data-dataset="demo"]')!.click();
  });
}
