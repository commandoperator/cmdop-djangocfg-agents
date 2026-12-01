#!/usr/bin/env node
// Renders a story at desktop width next to its design references as one image,
// so a page is reviewed against the reference, not from memory.
//
//   node pair.mjs --story <story-id> --ref <file|url> [--ref ...]
//        [--out pair.png] [--url http://127.0.0.1:6017] [--width 1440] [--theme light|dark]
//   node pair.mjs --story <story-id> --screens <screens.json> [--theme light|dark] [...]
//
// The Storybook dev server (or a served static build) must be running.
// --ref: images (png, jpg, webp, svg) on disk or at a URL, shown left, the story right.
// --screens: the reference is a live HTML page served by the same Storybook, found in the
// project's story→screen map (the map that feeds Compare and the Design panel):
//   { "themeKey": "<localStorage key the reference reads, optional>",
//     "screens": [{ "story": "<story id>", "src": "reference/app.html#anchor", "label": "#anchor" }] }
// A state story with no entry of its own pairs with the screen whose story has the same id
// before `--`. --theme applies to both sides: the reference through same-origin storage
// (themeKey) and the colour scheme, the story through `globals=theme:`.
//
// playwright is found from the current directory first: run it from the
// Storybook app (`cd apps/storybook && node ../../@workflow/base/storybook/pair.mjs`),
// because in a pnpm workspace the vendored copy sits outside that app's node_modules.
import { readFile, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { extname, resolve } from 'node:path';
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

const { values } = parseArgs({
  options: {
    story: { type: 'string' },
    ref: { type: 'string', multiple: true, default: [] },
    screens: { type: 'string' },
    theme: { type: 'string' },
    out: { type: 'string', default: 'pair.png' },
    url: { type: 'string', default: 'http://127.0.0.1:6017' },
    width: { type: 'string', default: '1440' },
  },
});

if (!values.story || (!values.ref.length && !values.screens) || (values.theme && !['light', 'dark'].includes(values.theme))) {
  console.error('usage: pair.mjs --story <story-id> (--ref <file|url> ... | --screens <screens.json>) [--theme light|dark] [--out pair.png]');
  process.exit(2);
}

const base = values.url.replace(/\/$/, '');
const width = Number(values.width);
const theme = values.theme;
const MIME = { '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml' };
const ROOT = '#storybook-root > :not(script)';

async function toSrc(ref) {
  if (/^https?:\/\//.test(ref)) return ref;
  const mime = MIME[extname(ref).toLowerCase()] ?? 'application/octet-stream';
  return `data:${mime};base64,${(await readFile(resolve(ref))).toString('base64')}`;
}

/** The mapped story itself, else a state story of the same screen (the same id before `--`). */
async function findScreen(file, id) {
  const map = JSON.parse(await readFile(resolve(file), 'utf8'));
  const screens = map.screens ?? [];
  const found = screens.find((s) => s.story === id) ?? screens.find((s) => s.story?.split('--')[0] === id.split('--')[0]);
  if (!found) throw new Error(`no screen in ${file} names ${id}`);
  return { ...found, themeKey: map.themeKey };
}

const chromium = await loadPlaywright();
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width, height: 900 }, ...(theme ? { colorScheme: theme } : {}) });
  /** 'load', not 'networkidle': a dev server's HMR socket keeps the network busy; `ready` is the real wait. */
  const shot = async (url, ready, settle = 0) => {
    await page.goto(url, { waitUntil: 'load', timeout: 120_000 });
    // A theme provider may render a <script> first, which is never visible: wait for the first rendered element.
    if (ready) await page.waitForSelector(ready, { timeout: 30_000 });
    if (settle) await page.waitForTimeout(settle); // fonts and transitions
    return `data:image/png;base64,${(await page.screenshot({ fullPage: true })).toString('base64')}`;
  };

  const columns = [];
  if (values.screens) {
    const screen = await findScreen(values.screens, values.story);
    if (theme && screen.themeKey) {
      await page.goto(`${base}/iframe.html`, { waitUntil: 'load' });
      await page.evaluate(([k, t]) => localStorage.setItem(k, t), [screen.themeKey, theme]);
    }
    const src = /^https?:\/\//.test(screen.src) ? screen.src : `${base}/${screen.src.replace(/^\.?\//, '')}`;
    columns.push([await shot(src, null, 1500), `Reference ${screen.label ?? screen.src} (wins)`]);
  } else {
    const refs = await Promise.all(values.ref.map(toSrc));
    refs.forEach((src, i) => columns.push([src, `Reference ${i + 1}: ${values.ref[i]} (wins)`]));
  }
  const globals = theme ? `&globals=theme:${theme}` : '';
  const story = await shot(`${base}/iframe.html?id=${encodeURIComponent(values.story)}&viewMode=story${globals}`, ROOT, values.screens ? 1500 : 0);
  columns.push([story, `Story ${values.story}`]);

  const column = ([src, label]) => `<figure><figcaption>${label}</figcaption><img src="${src}"></figure>`;
  const html = `<!doctype html><html><body style="margin:0;background:#777;font:14px system-ui">
    <style>main{display:flex;gap:24px;padding:24px;align-items:flex-start}
    figure{margin:0;width:${width}px}img{width:100%;display:block}
    figcaption{padding:0 0 8px;color:#fff}</style>
    <main>${columns.map(column).join('')}</main></body></html>`;

  const sheet = await browser.newPage({ viewport: { width: (width + 24) * columns.length + 24, height: 900 } });
  await sheet.setContent(html, { waitUntil: 'load' });
  await writeFile(values.out, await sheet.screenshot({ fullPage: true }));
  console.log(`wrote ${values.out}`);
} finally {
  await browser.close();
}
