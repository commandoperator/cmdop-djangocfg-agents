#!/usr/bin/env node
// Render every SVG of a wireframe folder to PNG for review, and fail on an SVG the browser cannot parse.
//
//   node render.mjs <svg dir> <png dir>
//
// playwright is found from the current directory first: run it from the Storybook app
// (`cd apps/storybook && node ../../@workflow/base/design/wireframes/render.mjs …`), as storybook/pair.mjs.
// The PNGs are review evidence, not sources: keep them out of Git; the SVGs and their generator are the sources.
import { mkdir, readdir, readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

async function loadPlaywright() {
  try {
    const mod = await import(pathToFileURL(createRequire(resolve('package.json')).resolve('playwright')).href);
    return mod.chromium ?? mod.default?.chromium;
  } catch {
    return (await import('playwright')).chromium;
  }
}

const [src, out] = process.argv.slice(2);
if (!src || !out) throw new Error('usage: render.mjs <svg dir> <png dir>');
const chromium = await loadPlaywright();
await mkdir(out, { recursive: true });
const browser = await chromium.launch();
let failed = 0;
for (const file of (await readdir(src)).filter((f) => f.endsWith('.svg')).sort()) {
  const svg = await readFile(join(src, file), 'utf8');
  const width = Number(/width="(\d+)"/.exec(svg)?.[1] ?? 1440);
  const page = await browser.newPage({ viewport: { width, height: 800 } });
  const error = await page.evaluate((t) => new DOMParser().parseFromString(t, 'image/svg+xml').querySelector('parsererror')?.textContent ?? null, svg);
  if (error) {
    failed++;
    console.error(`${file}: ${error}`);
  } else {
    await page.setContent(`<!doctype html><body style="margin:0">${svg}</body>`);
    await page.screenshot({ path: join(out, file.replace(/\.svg$/, '.png')), fullPage: true });
    console.log(`${file} ok`);
  }
  await page.close();
}
await browser.close();
if (failed) process.exit(1);
