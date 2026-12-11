// Capture the pre-deploy live baseline, then enforce the dataset-switch acceptance checks.
// node scripts/test-allseoul.mjs <base-url> <baseline|check> <evidence-dir> <screenshot-dir>
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { chromium } from 'playwright-core';

const [base, mode, output, shots] = process.argv.slice(2);
assert.ok(base && ['baseline', 'check'].includes(mode) && output && shots, 'Supply URL, mode, evidence directory and screenshot directory');
const baselineFile = join(output, 'c13_live_baseline.json');
const baseline = mode === 'baseline' ? null : JSON.parse(readFileSync(baselineFile));
const report = { base, mode, startedAt: new Date().toISOString(), views: [] };
mkdirSync(output, { recursive: true }); mkdirSync(shots, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? join(process.env.LOCALAPPDATA, 'ms-playwright/chromium-1259/chrome-win64/chrome.exe'), headless: true });
const envelope = m => ({ columns: m.columns, rows: m.rows, totalRows: m.totalRows, error: m.error });
const label = mode === 'baseline' ? 'baseline' : base.startsWith('https:') ? 'live' : 'local';
const save = () => writeFileSync(join(output, `c13_${label}_acceptance.json`), JSON.stringify(report, null, 2));
const done = async (page, selector, timeout = 60000) => {
  await page.waitForFunction(s => ['passed', 'failed'].includes(document.querySelector(s)?.dataset.state), selector, { timeout });
  assert.equal(await page.locator(selector).getAttribute('data-state'), 'passed', await page.locator(selector).innerText());
};
try {
  for (const width of [1440, 390]) {
    const context = await browser.newContext({ viewport: { width, height: width === 390 ? 844 : 1000 } });
    const page = await context.newPage();
    const errors = [], requests = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('request', r => requests.push(r.url()));
    await page.addInitScript(() => {
      window.__workerResults = [];
      const Original = window.Worker;
      window.Worker = class extends Original {
        constructor(...args) { super(...args); this.addEventListener('message', e => { if (e.data.type !== 'progress') window.__workerResults.push(e.data); }); }
      };
    });
    const view = { width, chips: [], errors };
    report.views.push(view);
    const noOverflow = async reason => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, reason);
    const shot = async name => {
      const path = join(shots, `97_web_allseoul_${label}_${name}_${width}.png`);
      await page.screenshot({ path }); return path;
    };
    await page.goto(base);
    await page.waitForSelector('.verify-store');
    if (baseline) {
      assert.equal(await page.locator('[data-dataset="demo"]').getAttribute('aria-pressed'), 'true');
      assert.equal(await page.locator('#seoul-dataset').isVisible(), false);
      assert.ok(!requests.some(u => /data\/seoul\//.test(u)), 'Demo does not fetch Seoul data');
    }
    await page.click('.verify-store');
    await done(page, '.store-verdict');
    view.verify = await page.locator('.store-verdict').innerText();
    view.demoBoot = await page.evaluate(() => ({ initMs: window.__workerResults[0].initMs, loadMs: window.__workerResults[0].loadMs }));
    view.demoHashes = {};
    for (const name of ['bench.json','graph.json','mcp_session.json','meta.json','questions.json','vectors.json','verify_session.json']) {
      const response = await context.request.get(new URL(`data/${name}`, base).href);
      assert.equal(response.status(), 200);
      view.demoHashes[name] = createHash('sha256').update(await response.body()).digest('hex');
    }
    assert.equal(await page.locator('.cx-chip').count(), 9);
    for (const chip of await page.locator('.cx-chip').all()) {
      const id = await chip.getAttribute('data-ex');
      const n = await page.evaluate(() => window.__workerResults.length);
      await chip.click();
      await page.waitForFunction(n => window.__workerResults.length > n, n, { timeout: 60000 });
      const result = await page.evaluate(() => window.__workerResults.at(-1));
      assert.equal(result.type, 'result', `${id}: ${result.message}`);
      assert.equal(result.error, null, `${id}: ${result.error}`);
      const captured = { id, ...envelope(result) };
      if (baseline) assert.deepEqual(captured, baseline.views.find(x => x.width === width).chips.find(x => x.id === id), `${width}: ${id} identical to live baseline`);
      view.chips.push(captured);
      await noOverflow(`Demo ${id}: no overflow`);
    }
    if (baseline) assert.deepEqual(view.demoHashes, baseline.views.find(x => x.width === width).demoHashes, 'Demo data byte-identical to live');
    await page.click('.qcard[data-q="walk_chain"]');
    const market = page.locator('.answer').filter({ hasText: 'Gwanghwamun Market' });
    assert.match(await market.innerText(), /28 min/);
    assert.match(await market.innerText(), /Lantern Festival/);
    assert.match(await page.locator('.reroute').innerText(), /23 min.*28 min/s);
    // Compare persisted content and selection, excluding Leaflet's transient zoom/label layers.
    const demoStateOf = () => page.evaluate(() => ({
      question: document.querySelector('.qcard.on')?.getAttribute('data-q'),
      answer: document.querySelector('.answer.on')?.getAttribute('data-rank'),
      text: ['.agent-says', '.reroute', '.answers', '.receipts', '.cx-table', '.store-verdict'].map(s => document.querySelector(s)?.textContent),
      query: document.querySelector('.cx-text')?.value,
      date: document.querySelector('.cx-date')?.value,
    }));
    const demoState = await demoStateOf();
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    view.demoScreenshot = await shot('demo');
    if (baseline) {
      const started = Date.now();
      await page.click('[data-dataset="seoul"]');
      await done(page, '.seoul-status', 15000);
      view.seoulLoadMs = Date.now() - started;
      view.seoulStatus = await page.locator('.seoul-status').innerText();
      assert.ok(view.seoulLoadMs < 10000, `Seoul loads within 10 s: ${view.seoulLoadMs} ms`);
      const tonight = await page.evaluate(() => window.__workerResults.at(-1));
      assert.equal(tonight.store.dataset, 'seoul');
      assert.ok(tonight.totalRows > 0, 'Seoul Tonight returns rows');
      assert.ok(await page.locator('.seoul-answers .seoul-answer').count() > 0);
      view.tonight = envelope(tonight);
      await page.keyboard.press('1');
      assert.equal(await page.locator('[data-dataset="seoul"]').getAttribute('aria-pressed'), 'true', 'Demo keyboard shortcuts cannot change the active Seoul dataset');
      view.banner = await page.locator('.seoul-banner').innerText();
      assert.match(view.banner, /^All of Seoul: 294 events, \d+ long-running restaurants near them \(public data, 2026-12-12\). No re-check receipts here\.$/);
      assert.ok(await page.getByRole('button', { name: 'Re-check receipts · Demo only', exact: true }).isDisabled());
      await noOverflow('Seoul Tonight: no overflow');
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
      view.tonightScreenshot = await shot('tonight');
      await page.click('.seoul-query[data-query="1"]');
      await done(page, '.seoul-status');
      const hongdae = await page.evaluate(() => window.__workerResults.at(-1));
      view.hongdae = envelope(hongdae);
      assert.ok(hongdae.rows.some(r => r.meters === 171 && /장가네/.test(r.restaurantKo)), 'Hongdae expected restaurant at 171 m');
      assert.match(await page.locator('.seoul-answers').innerText(), /171 m/);
      await noOverflow('Seoul Hongdae: no overflow');
      view.hongdaeScreenshot = join(shots, `97_web_allseoul_${label}_hongdae_${width}.png`);
      await page.locator('#seoul-dataset').screenshot({ path: view.hongdaeScreenshot });
      await page.click('.seoul-verify');
      await done(page, '.seoul-verdict');
      view.seoulVerify = await page.locator('.seoul-verdict').innerText();
      await page.click('[data-dataset="demo"]');
      assert.equal(await page.locator('#demo-dataset').isVisible(), true);
      assert.deepEqual(await demoStateOf(), demoState, 'Restored demo question, selected answer, receipt story, console and results');
      await page.click('.verify-store');
      await done(page, '.store-verdict');
      assert.equal(await page.evaluate(() => window.__workerResults.at(-1).store.dataset), 'demo');
      view.restored = true;
    }
    assert.deepEqual(errors, [], `${width}: zero console and page errors`);
    await context.close(); save();
    console.log(JSON.stringify({ width, mode, demoVerify: 'passed', chips: view.chips.map(x => ({ id: x.id, rows: x.totalRows })), seoulLoadMs: view.seoulLoadMs, seoulVerify: view.seoulVerify, errors }));
  }
  if (baseline) {
    // Judges may opt into Seoul before opening Demo's engine. Bound that cold start too.
    report.coldStarts = [];
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ viewport: { width, height: 1000 } });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
      await page.goto(base);
      await page.waitForSelector('[data-dataset="seoul"]');
      const start = Date.now();
      await page.click('[data-dataset="seoul"]');
      await done(page, '.seoul-status', 15000);
      const ms = Date.now() - start;
      assert.ok(ms < 10000, `${width}: Seoul cold start ${ms} ms`);
      assert.deepEqual(errors, []);
      report.coldStarts.push({ width, ms, errors });
      await context.close();
    }
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.route('**/relate-worker-*.js', async route => {
      const response = await route.fetch();
      await route.fulfill({ response, body: 'Object.defineProperty(navigator.storage,"getDirectory",{value:undefined});\n' + await response.text() });
    });
    await page.goto(base);
    await page.click('[data-dataset="seoul"]');
    await page.waitForFunction(() => document.querySelector('.seoul-status')?.dataset.state === 'failed');
    assert.match(await page.locator('.seoul-status').innerText(), /All of Seoul requires browser storage/);
    assert.equal(await page.locator('.seoul-answer').count(), 0, 'No demo answers on Seoul storage failure');
    await page.click('[data-dataset="demo"]');
    await page.click('.verify-store');
    await done(page, '.store-verdict');
    assert.equal(await page.locator('.store-badge').getAttribute('data-mode'), 'fallback');
    report.seoulStorageFailure = 'Clearly scoped error; no demo answers substituted; Demo fallback still verifies';
    await context.close();
  }
  report.passed = true;
  if (mode === 'baseline') writeFileSync(baselineFile, JSON.stringify(report, null, 2));
  save();
} catch (e) { report.failure = e.stack; save(); throw e; }
finally { await browser.close(); }
