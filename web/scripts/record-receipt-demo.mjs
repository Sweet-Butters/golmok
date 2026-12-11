// Silent, captioned demo: 90 seconds of holds plus UI loading. Saves outside Git; no LLM or external writes.
import { chromium } from 'playwright-core';
import { mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';

const base = process.argv[2] ?? 'http://127.0.0.1:4173/';
const out = resolve(process.argv[3] ?? '../scratch/receipt-demo');
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_PATH ??
  join(process.env.LOCALAPPDATA, 'ms-playwright/chromium-1259/chrome-win64/chrome.exe') });
const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 },
  recordVideo: { dir: out, size: { width: 1366, height: 900 } } });
const page = await ctx.newPage();
async function caption(text, seconds) {
  await page.evaluate(text => {
    const box = document.querySelector('#demo-caption') ?? document.body.appendChild(Object.assign(document.createElement('aside'), { id: 'demo-caption' }));
    box.textContent = text;
    box.style.cssText = 'position:fixed;bottom:12px;left:24px;right:24px;z-index:10000;background:#0f172af5;border:2px solid #fde68a;border-radius:12px;padding:15px 22px;color:#fff;font:600 23px/1.4 Segoe UI,sans-serif;pointer-events:none;';
  }, text);
  await page.waitForTimeout(seconds * 1000);
}
try {
  await page.goto(base);
  await page.waitForSelector('.agent-says');
  await caption('Seoul tonight: a free exhibition → nearby food → public sources.', 10);
  await page.click('.as-see');
  await page.locator('.receipts').scrollIntoViewIfNeeded();
  await caption('Cheongsongok: licensed in 1973. Estimated 2-minute walk; opening hours are unknown.', 10);
  await page.locator('.qdetail .excluded-events summary').click();
  await page.locator('.qdetail .verification.changed').scrollIntoViewIfNeeded();
  await caption('The official concert page disagrees: Oct 21 vs snapshot Dec 31. Its receipt excludes it.', 12);
  await page.evaluate(() => { location.hash = '#q=walk_chain'; });
  const market = page.locator('.answer').filter({ hasText: 'Gwanghwamun Market' });
  await market.click();
  await market.scrollIntoViewIfNeeded();
  await caption('The receipt changes the route: 23 → 28 estimated minutes, via the Lantern Festival.', 15);
  await page.locator('.verify-store').click();
  await page.waitForFunction(() => document.querySelector('.store-verdict')?.dataset.state === 'passed');
  await page.locator('.store-info summary').click();
  await page.locator('.hero').scrollIntoViewIfNeeded();
  await caption('Same file, same queries: four displayed questions match every exported row and its order.', 12);
  await page.locator('.cx-chip[data-ex="walk_chain"]').click();
  await page.waitForSelector('.cx-status.ok');
  await page.locator('.cx-status').scrollIntoViewIfNeeded();
  await caption('Cypher 25 repeats the walking leg and returns sources and receipts for every stop.', 10);
  await page.locator('#recheck').scrollIntoViewIfNeeded();
  await caption('MCP handoff: stop readers → write receipts → close verifier → restart readers.', 10);
  await page.locator('.hero').scrollIntoViewIfNeeded();
  await caption('One Relate context file. Immutable facts. Receipts that change the next decision. Query parity is not availability.', 11);
  const video = page.video();
  await ctx.close();
  await video.saveAs(join(out, '50_receipt_demo.webm'));
  await video.delete();
  console.log(join(out, '50_receipt_demo.webm'));
} finally { await browser.close(); }
