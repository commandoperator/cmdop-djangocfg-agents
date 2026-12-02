#!/usr/bin/env node
// Brownfield AS-IS evidence (stage 1): capture one representative route per page family of a running site, at a
// wide and a phone width, full page, and write an index with URL, status, time, viewport and page metrics.
// Read-only: GET navigation only, no clicks, forms or sign-in.
//
//   node capture.mjs --config <@design/discovery/capture.json> [--out <dir>]
//
// Config shape: capture.example.json beside this file. Default out: captures/<YYYY-MM-DD>/ beside the config.
// playwright is found from the current directory first: run it from the Storybook app
// (`cd apps/storybook && node ../../@workflow/base/design/discovery/capture.mjs …`), as wireframes/render.mjs.
// Screenshots are evidence, not sources: keep them out of Git; index.json and the audit in as-is.md are the record.
// Inspect the pictures before drawing conclusions; a narrow screenshot alone does not prove an overflow.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

async function loadPlaywright() {
  try {
    const mod = await import(pathToFileURL(createRequire(resolve('package.json')).resolve('playwright')).href);
    return mod.chromium ?? mod.default?.chromium;
  } catch {
    return (await import('playwright')).chromium;
  }
}

const { values } = parseArgs({ options: { config: { type: 'string' }, out: { type: 'string' } } });
if (!values.config) throw new Error('usage: capture.mjs --config <capture.json> [--out <dir>]');
const configPath = resolve(values.config);
const config = JSON.parse(await readFile(configPath, 'utf8'));
const origin = String(config.origin ?? '').replace(/\/$/, '');
if (!/^https?:\/\//.test(origin)) throw new Error('config.origin: an http(s) origin is required');
const families = config.families ?? {};
if (!Object.keys(families).length) throw new Error('config.families: map each page family to one representative path');
const widths = config.widths ?? { wide: { width: 1440, height: 900 }, mobile: { width: 390, height: 844 } };
const day = new Date().toISOString().slice(0, 10);
const out = resolve(values.out ?? join(dirname(configPath), 'captures', day));

const chromium = await loadPlaywright();
await mkdir(out, { recursive: true });
const browser = await chromium.launch();
const rows = [];
try {
  for (const [composition, viewport] of Object.entries(widths)) {
    const context = await browser.newContext({ viewport, deviceScaleFactor: 1, colorScheme: config.colorScheme ?? 'light', reducedMotion: 'reduce' });
    for (const [family, entry] of Object.entries(families)) {
      // A family is a path, or { path, status } when the representative answer is not 2xx (a 404 page).
      const { path, status: expected } = typeof entry === 'string' ? { path: entry } : entry;
      const page = await context.newPage();
      const url = origin + path;
      const row = { family, composition, url, viewport, expected, at: new Date().toISOString() };
      try {
        const response = await page.goto(url, { waitUntil: 'networkidle', timeout: 60_000 });
        await page.waitForTimeout(500);
        Object.assign(row, { status: response?.status() ?? 0, finalUrl: page.url() });
        Object.assign(row, await page.evaluate(() => ({
          innerWidth: window.innerWidth,
          clientWidth: document.documentElement.clientWidth,
          scrollWidth: document.documentElement.scrollWidth,
          height: document.documentElement.scrollHeight,
          title: document.title,
          h1: [...document.querySelectorAll('h1')].map((h) => h.textContent?.trim()).slice(0, 2),
        })));
        row.file = `${family}--${composition}--default.jpg`;
        await page.screenshot({ path: join(out, row.file), fullPage: true, type: 'jpeg', quality: 70 });
      } catch (error) {
        row.error = String(error?.message ?? error).split('\n')[0];
      }
      rows.push(row);
      await page.close();
    }
    await context.close();
  }
} finally {
  await browser.close();
}
await writeFile(join(out, 'index.json'), JSON.stringify({ origin, captured: day, rows }, null, 2) + '\n');
let failed = 0;
for (const r of rows) {
  if (r.error || !r.status || (r.expected ? r.status !== r.expected : r.status >= 400)) failed++;
  const overflow = r.scrollWidth > r.clientWidth ? ` OVERFLOW ${r.scrollWidth}>${r.clientWidth}` : '';
  console.log(`${r.error ? 'ERR' : r.status} ${r.composition.padEnd(6)} ${r.family.padEnd(20)} h=${r.height ?? '-'}${overflow}${r.error ? ' ' + r.error : ''}`);
}
console.log(`${rows.length} captures in ${out}${failed ? `, ${failed} failed or not the expected status` : ''}`);
process.exit(failed ? 1 : 0);
