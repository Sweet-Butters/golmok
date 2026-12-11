// npm run build && CHROMIUM_PATH=<installed chrome> npm run test:browser -- http://127.0.0.1:4173
// Optional second argument: screenshot directory (outside Git).
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const web = resolve(dirname(fileURLToPath(import.meta.url)), '..'), root = resolve(web, '..');
const base = process.argv[2] ?? 'http://127.0.0.1:4173/';
const shots = process.argv[3] && resolve(process.argv[3]);
const cli = process.env.RELATE_CLI ?? join(process.env.LOCALAPPDATA ?? '', 'Programs/relate/relate.exe');
const executablePath = process.env.CHROMIUM_PATH ?? join(process.env.LOCALAPPDATA ?? '', 'ms-playwright/chromium-1259/chrome-win64/chrome.exe');
const lock = JSON.parse(readFileSync(join(web, 'public/store/golmok/store.lock.json')));
const exported = JSON.parse(readFileSync(join(web, 'public/store/golmok/queries.json'))).queries;
const workerFile = readdirSync(join(web, 'dist/assets')).find(n => /^relate-worker-.*\.js$/.test(n));
const report = { chromium: '', store: lock.rl_sha256, lsn: lock.checkpoint_lsn, queries: [], chips: [], fallback: [], screenshots: [] };
// Check prebuild refusal using an isolated fixture; never modify the user's source store.
const fixture = mkdtempSync(join(tmpdir(), 'golmok-lock-check-'));
try {
  mkdirSync(join(fixture, 'web/scripts'), { recursive: true });
  mkdirSync(join(fixture, 'data'));
  cpSync(join(web, 'scripts/validate-data.mjs'), join(fixture, 'web/scripts/validate-data.mjs'));
  cpSync(join(web, 'public'), join(fixture, 'web/public'), { recursive: true });
  cpSync(join(root, 'data/golmok.rl'), join(fixture, 'data/golmok.rl'));
  const validate = () => spawnSync(process.execPath, [join(fixture, 'web/scripts/validate-data.mjs')], { encoding: 'utf8' });
  assert.equal(validate().status, 0, 'valid clone prebuild');
  writeFileSync(join(fixture, 'data/golmok.rl'), 'changed fixture');
  const stale = validate();
  assert.equal(stale.status, 1);
  assert.match(stale.stderr, /browser store is stale/);
  cpSync(join(root, 'data/golmok.rl'), join(fixture, 'data/golmok.rl'));
  writeFileSync(join(fixture, 'web/public/store/golmok/wal/00000001.log'), 'bad WAL');
  const corrupted = validate();
  assert.equal(corrupted.status, 1);
  assert.match(corrupted.stderr, /browser store file mismatch/);
  report.prebuild = 'Valid clone passes; changed source and corrupted native WAL fail';
} finally { rmSync(fixture, { recursive: true, force: true }); }
function cliQuery(query, params = {}) {
  const output = execFileSync(cli, ['query', '--database', join(root, 'data/golmok.rl'), '--read-only', '--mode', 'envelope', '--no-agent-mode',
    ...Object.entries(params).flatMap(([k, v]) => ['--param', `${k}=${JSON.stringify(v)}`])], { input: query, encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 });
  const env = JSON.parse(output.trim().split('\n').pop());
  assert.equal(env.error ?? null, null);
  return env;
}
const gids = new Map(cliQuery("MATCH (n) RETURN id(n) AS i, labels(n)[0] + ':' + n.id AS g").rows.map(r => [r.i, r.g]));
function convert(v) {
  if (Array.isArray(v)) return v.map(convert);
  if (!v || typeof v !== 'object') return v;
  if (v.kind === 'node') return { $n: gids.get(v.id), labels: v.labels, props: Object.fromEntries(Object.entries(v.properties).filter(([k]) => !['embedding', 'gid', 'location'].includes(k))) };
  if (v.kind === 'relationship') {
    const s = gids.get(v.start_node), t = gids.get(v.end_node);
    return { $r: `${v.type}:${s}->${t}`, type: v.type, s, t, props: v.properties };
  }
  if ('srid' in v && 'latitude' in v) return `point(${v.latitude}, ${v.longitude})`;
  return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, convert(x)]));
}
function matches(actual, expected, name) {
  assert.equal(actual.type, 'result', `${name}: ${actual.message}`);
  assert.equal(actual.error, null, `${name}: ${actual.error}`);
  assert.deepEqual(actual.columns, expected.columns, `${name}: columns`);
  assert.deepEqual(actual.rows, convert(expected.rows), `${name}: every row in order`);
}
const browser = await chromium.launch({ executablePath, headless: true });
try {
  report.chromium = browser.version();
  const page = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
  const pageErrors = [], consoleErrors = [], requests = [];
  page.on('pageerror', e => pageErrors.push(e.message));
  page.on('console', e => { if (e.type() === 'error') consoleErrors.push(e.text()); });
  page.on('request', r => requests.push(r.url()));
  await page.addInitScript(() => {
    window.__workerResults = [];
    const Original = window.Worker;
    window.Worker = class extends Original {
      constructor(...args) { super(...args); this.addEventListener('message', e => { if (e.data.type !== 'progress') window.__workerResults.push(e.data); }); }
    };
  });
  await page.goto(base);
  await page.waitForSelector('.verify-store');
  await page.click('.verify-store');
  await page.waitForFunction(() => ['passed', 'failed'].includes(document.querySelector('.store-verdict')?.dataset.state), null, { timeout: 60_000 });
  assert.equal(await page.locator('.store-verdict').getAttribute('data-state'), 'passed', await page.locator('.store-verdict').innerText());
  assert.equal(await page.locator('.store-badge').getAttribute('data-mode'), 'opfs');
  const initial = await page.evaluate(() => window.__workerResults);
  report.boot = { initMs: initial[0].initMs, loadMs: initial[0].loadMs, counts: initial[0].counts };
  assert.deepEqual(initial[0].counts, { nodes: lock.nodes, relationships: lock.relationships });
  // Run every CLI-exported query through the production worker, including vector/full-text SEARCH and receipts.
  const queryResults = await page.evaluate(async ({ queries, workerFile }) => {
    const worker = new Worker(new URL(`assets/${workerFile}`, location.href), { type: 'module' });
    const run = (q, id) => new Promise(resolve => {
      const listener = e => { if (e.data.id === id && e.data.type !== 'progress') { worker.removeEventListener('message', listener); resolve(e.data); } };
      worker.addEventListener('message', listener);
      worker.postMessage({ type: 'run', id, storeUrl: new URL('store/golmok/', location.href).href, query: q.cypher, params: q.params });
    });
    const results = [];
    for (const [i, q] of queries.entries()) results.push(await run(q, 1000 + i));
    worker.terminate();
    return results;
  }, { queries: exported, workerFile });
  for (const [i, m] of queryResults.entries()) {
    matches(m, exported[i], exported[i].file);
    assert.equal(m.store.opened, 'opfs');
    report.queries.push({ file: exported[i].file, rows: m.totalRows, ms: m.wallMs });
  }
  // Exercise the actual UI chips; derive exact expected envelopes from the same source .rl.
  for (const chip of await page.locator('.cx-chip').all()) {
    const id = await chip.getAttribute('data-ex');
    const before = await page.evaluate(() => window.__workerResults.length);
    await chip.click();
    await page.waitForFunction(n => window.__workerResults.length > n, before, { timeout: 60_000 });
    const actual = await page.evaluate(() => window.__workerResults.at(-1));
    const query = await page.locator('.cx-text').inputValue();
    const normalized = s => s.replace(/\r\n/g, '\n').trim();
    const q = exported.find(q => normalized(query) === normalized(q.cypher));
    // Extra exploratory examples have their bound params shown beside the editor.
    const params = q?.params ?? { date: '2026-12-11', ...(id === 'walk_between' ? { from: 'cheongsongok-namdaemun', to: 'nampo-myeonok-euljiro' } : {}), ...(id === 'keyword' ? { keyword: '축제' } : {}), ...(id === 'vector' ? { eventId: 'seoul-159756' } : {}) };
    matches(actual, cliQuery(query, params), `chip ${id}`);
    report.chips.push({ id, rows: actual.totalRows, ms: actual.wallMs });
  }
  assert.ok(!requests.some(u => /data\/vectors\.json/.test(u)), 'OPFS must never fetch fallback embeddings');
  // A successful table must disappear after either syntax failure or write refusal.
  await page.locator('.cx-text').fill('MATCH (e:Event) RETURN e.name AS name');
  let previous = await page.evaluate(() => window.__workerResults.length);
  await page.click('.cx-run');
  await page.waitForFunction(n => window.__workerResults.length > n, previous);
  await page.waitForFunction(() => document.querySelectorAll('.cx-table tbody tr').length === 200);
  assert.equal(await page.locator('.cx-out').isVisible(), true);
  await page.locator('.cx-text').fill('THIS IS NOT CYPHER');
  previous = await page.evaluate(() => window.__workerResults.length);
  await page.click('.cx-run');
  await page.waitForFunction(n => window.__workerResults.length > n, previous);
  await page.waitForSelector('.cx-status.err');
  assert.equal(await page.locator('.cx-out').isVisible(), false);
  assert.equal(await page.locator('.cx-table tbody tr').count(), 0);
  // Read-only guard must reject writes; the opened clone must retain its counts.
  await page.locator('.cx-text').fill('CREATE (:Event {id: "forbidden"})');
  const before = await page.evaluate(() => window.__workerResults.length);
  await page.click('.cx-run');
  await page.waitForFunction(n => window.__workerResults.length > n, before);
  assert.match((await page.evaluate(() => window.__workerResults.at(-1))).message, /read-only/);
  assert.equal(await page.locator('.cx-out').isVisible(), false);
  await page.locator('.cx-text').fill('MATCH (n) RETURN count(n) AS nodes');
  previous = await page.evaluate(() => window.__workerResults.length);
  await page.click('.cx-run');
  await page.waitForFunction(n => window.__workerResults.length > n, previous);
  await page.waitForSelector('.cx-status.ok');
  assert.equal(await page.locator('.cx-out').isVisible(), true);
  assert.match(await page.locator('.cx-table').innerText(), new RegExp(String(lock.nodes)));
  report.consoleRecovery = '200 rows -> syntax error -> write refusal: table hidden and cleared; next valid read succeeds';
  assert.equal(await page.locator('#recheck .verify-chat .msg').count() > 0, true);
  assert.match(await page.locator('#recheck').innerText(), /one writer|One writer/);
  // The concert is absent from recommendations, but its immutable fact and receipt remain inspectable.
  await page.evaluate(() => { location.hash = '#q=tonight'; });
  await page.waitForFunction(() => document.querySelector('.qdetail .qlabel .mono')?.textContent === 'tonight');
  assert.equal(await page.locator('.answer .changed-warning').count(), 0);
  assert.doesNotMatch(await page.locator('.answers').innerText(), /Culture Flows at Seoul Plaza/);
  assert.match(await page.locator('.qdetail .excluded-events summary').innerText(), /Excluded after re-check: 1/);
  await page.locator('.qdetail .excluded-events summary').click();
  assert.match(await page.locator('.qdetail .verification.changed').innerText(), /2026-10-21/);
  assert.match(await page.locator('.qdetail .verification.changed').innerText(), /2026-12-31/);
  await page.evaluate(() => { location.hash = '#q=walk_chain'; });
  await page.waitForFunction(() => document.querySelector('.qdetail .qlabel .mono')?.textContent === 'walk_chain');
  const market = page.locator('.answer').filter({ hasText: 'Gwanghwamun Market' });
  await market.click();
  assert.match(await market.innerText(), /28 min/);
  assert.match(await market.innerText(), /Lantern Festival/);
  assert.doesNotMatch(await market.innerText(), /Culture Flows at Seoul Plaza/);
  assert.match(await page.locator('.receipts').innerText(), /title & dates only/);
  report.receiptRouting = 'Concert excluded; stored dates still visible; market route now 28 min via Lantern Festival';
  if (shots) {
    mkdirSync(shots, { recursive: true });
    await page.locator('.store-info summary').click();
    await page.locator('.hero').screenshot({ path: join(shots, '50_after_hero_parity.png') });
    await market.scrollIntoViewIfNeeded();
    await page.setViewportSize({ width: 1500, height: 1400 });
    await page.evaluate(() => window.scrollTo({ top: document.querySelector('.explore-grid').getBoundingClientRect().top + window.scrollY - 80, behavior: 'instant' }));
    await page.waitForTimeout(1200); // finish graph/map resize animations before capturing their final state
    await page.locator('.explore-grid').screenshot({ path: join(shots, '50_after_receipt_route.png') });
    report.screenshots = ['50_after_hero_parity.png', '50_after_receipt_route.png'];
  }
  assert.deepEqual(pageErrors, [], 'page errors');
  assert.deepEqual(consoleErrors, [], 'console errors');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => window.scrollTo(0, 0));
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390, 'mobile overflow');
  const order = await page.evaluate(() => ['.hero h1', '.agent-says', '.store-status'].map(s => document.querySelector(s).getBoundingClientRect().top));
  assert.ok(order[0] < order[1] && order[1] < order[2], 'mobile headline and visitor answer precede store details');
  report.mobile = '390 px: no document overflow; headline and visitor answer before store proof';
  // Simulate an unavailable OPFS API only in a fresh test context's worker.
  const fallback = await browser.newPage();
  await fallback.route('**/relate-worker-*.js', async route => {
    const response = await route.fetch();
    await route.fulfill({ response, body: 'Object.defineProperty(navigator.storage,"getDirectory",{value:undefined});\n' + await response.text() });
  });
  await fallback.goto(base);
  await fallback.click('.verify-store');
  await fallback.waitForFunction(() => ['passed', 'failed'].includes(document.querySelector('.store-verdict')?.dataset.state), null, { timeout: 60_000 });
  assert.equal(await fallback.locator('.store-verdict').getAttribute('data-state'), 'passed', await fallback.locator('.store-verdict').innerText());
  assert.equal(await fallback.locator('.store-badge').getAttribute('data-mode'), 'fallback');
  assert.match(await fallback.locator('.store-badge').textContent(), /fallback: rebuilt from export/);
  report.fallback.push('OPFS unavailable: labelled rebuild; all four exported questions identical');
  const corrupt = await browser.newPage();
  await corrupt.route('**/store/golmok/graph.json', async route => {
    const response = await route.fetch();
    await route.fulfill({ response, body: await response.text() + ' ' });
  });
  await corrupt.goto(base);
  await corrupt.click('.verify-store');
  await corrupt.waitForFunction(() => document.querySelector('.store-verdict')?.dataset.state === 'failed', null, { timeout: 60_000 });
  assert.match(await corrupt.locator('.store-verdict').innerText(), /checksum mismatch/);
  report.corruption = 'Checksum mismatch fails visibly without falling back';
  report.pageErrors = pageErrors;
  report.consoleErrors = consoleErrors;
  if (shots) writeFileSync(join(shots, '50_browser_validation.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report, null, 2));
} finally { await browser.close(); }
