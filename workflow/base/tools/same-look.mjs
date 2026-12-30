#!/usr/bin/env node
/**
 * Does a new build look like the live site? Every element with a class, on a desktop and on a phone, and the weight of the scripts.
 *
 *   node same-look.mjs <folder whose node_modules has playwright> http://localhost:3000 https://live.example / /search /contact
 *
 * It reads both pages as any visitor does: it presses nothing and sends no form. Elements are paired by tag, classes and order. `differ` counts kinds of
 * elements whose styles differ, `size` those whose box alone does (more than 1 px: often other data, not another look), `gone` those the new page has not.
 * What only shows after a press (menus, dialogs, a second step) is not seen: open it by hand. Give the local build the settings of production: hosts of
 * pictures, the API, and whatever switches a part on, such as the key of a map; or pictures differ, and a part that is missing makes the page look light.
 * The inside of maps and other foreign parts is left out, for reading thousands of their styles can kill the page: more of them with --skip '.selector'. Exit code 1 when a style differs, an element is gone or the new page throws.
 */
import { realpathSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const STYLES = [
  'display', 'position', 'margin', 'padding', 'gap', 'grid-template-columns', 'flex-direction', 'font-family', 'font-size', 'font-weight', 'line-height',
  'color', 'background-color', 'border-top-width', 'border-radius', 'box-shadow', 'max-width', 'overflow-x', 'opacity', 'text-align', 'justify-content',
  'align-items', 'z-index', 'letter-spacing',
];
const WIDTHS = [1280, 390];
const FOREIGN = ['svg svg, svg svg *', '.mk-map-view *', '.gm-style *', '.leaflet-container *', '.maplibregl-map *', '.mapboxgl-map *'];

/** The arguments, with every `--skip selector` taken out. */
export function parse(argv) {
  const rest = [];
  const skip = [...FOREIGN];
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--skip') skip.push(argv[(i += 1)]);
    else rest.push(argv[i]);
  }
  return { rest, skip: skip.filter(Boolean).join(', ') };
}

/** `live` and `fresh`: kind of element -> its elements in order, each `{ style: [...], box: [width, height] }`. */
export function compare(live, fresh) {
  const differ = {};
  const size = [];
  const gone = [];
  let same = 0;
  for (const [kind, before] of Object.entries(live)) {
    const after = fresh[kind];
    if (!after) {
      gone.push(kind);
      continue;
    }
    const changes = new Set();
    let resized = false;
    for (let i = 0; i < Math.min(before.length, after.length); i += 1) {
      STYLES.forEach((name, at) => {
        const [was, is] = [before[i].style[at], after[i].style[at]];
        if (was !== is) changes.add(`${name}: ${was.slice(0, 40)} => ${is.slice(0, 40)}`);
      });
      if (before[i].box.some((length, at) => Math.abs(length - after[i].box[at]) > 1)) resized = true;
    }
    if (changes.size) differ[kind] = [...changes];
    else if (resized) size.push(kind);
    else same += 1;
  }
  return { differ, size, gone, same };
}

async function look(browser, address, width, skip) {
  const context = await browser.newContext({ viewport: { width, height: 900 } });
  const page = await context.newPage();
  const errors = [];
  const types = {};
  let bytes = 0;
  page.on('pageerror', (error) => errors.push(error.message.slice(0, 140)));
  const cdp = await context.newCDPSession(page);
  await cdp.send('Network.enable');
  cdp.on('Network.responseReceived', (event) => { types[event.requestId] = event.type; });
  cdp.on('Network.loadingFinished', (event) => { if (types[event.requestId] === 'Script') bytes += event.encodedDataLength; });
  try {
    await page.goto(address, { waitUntil: 'load', timeout: 45_000 });
    await page.waitForTimeout(3000);
    const elements = await page.evaluate(([names, foreign]) => {
      const kinds = {};
      for (const element of document.querySelectorAll('body *')) {
        const classes = [...element.classList].filter((name) => !/^(motion|animate|data)/.test(name)).join('.');
        if (!classes || element.matches(foreign)) continue;
        const style = getComputedStyle(element);
        const box = element.getBoundingClientRect();
        (kinds[`${element.tagName}.${classes}`] ??= []).push({ style: names.map((name) => style.getPropertyValue(name)), box: [box.width, box.height] });
      }
      return kinds;
    }, [STYLES, skip]);
    return { elements, errors, kb: Math.round(bytes / 1024) };
  } finally {
    await context.close();
  }
}

async function main(argv) {
  const { rest: [root, fresh, live, ...paths], skip } = parse(argv);
  if (!root || !fresh || !live || !paths.length) {
    console.error('same-look.mjs <folder with playwright> <new build> <live site> <path> ... [--skip selector]');
    return 2;
  }
  const { chromium } = createRequire(join(resolve(root), 'package.json'))('playwright');
  const browser = await chromium.launch();
  let bad = false;
  try {
    for (const width of WIDTHS) {
      for (const path of paths) {
        const [now, was] = await Promise.all([look(browser, fresh + path, width, skip), look(browser, live + path, width, skip)]);
        const result = compare(was.elements, now.elements);
        const kinds = Object.keys(result.differ);
        if (!Object.keys(was.elements).length) throw new Error(`nothing to compare on ${live + path}`);
        bad ||= Boolean(kinds.length || result.gone.length || now.errors.length);
        console.log(`${width} ${path}  scripts ${was.kb} -> ${now.kb} KB  same ${result.same}  differ ${kinds.length}  size ${result.size.length}  gone ${result.gone.length}`);
        now.errors.slice(0, 3).forEach((error) => console.log('     error', error));
        kinds.slice(0, 8).forEach((kind) => console.log('     ', kind.slice(0, 90), '|', result.differ[kind].slice(0, 3).join('; ')));
        result.gone.slice(0, 5).forEach((kind) => console.log('      gone', kind.slice(0, 90)));
      }
    }
  } finally {
    await browser.close();
  }
  return bad ? 1 : 0;
}

// By the real path: this folder is a link in most projects, and node names the module by where the link leads.
if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) process.exitCode = await main(process.argv.slice(2));
