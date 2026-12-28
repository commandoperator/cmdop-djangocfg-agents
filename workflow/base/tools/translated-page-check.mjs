#!/usr/bin/env node
// Does a page live on when the browser translates it? A translator takes text nodes out that React still holds; the next press then left an empty page.
//
//   node translated-page-check.mjs https://example.com / /catalog/ /auth/ [--presses 14] [--ignore 'Log out|Delete']
//
// Every text is wrapped in <font> as Chrome does it, from an isolated world, and up to 14 buttons, tabs and lists are pressed on each page. Reads only: a request that is
// not GET, HEAD or OPTIONS is cut off, and submit buttons are not pressed. Run it where `playwright` is installed (a frontend workspace). Exit code: 0 alive, 1 not.
import { createRequire } from 'node:module';
import { join } from 'node:path';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(`--${name}`); return i < 0 ? fallback : args.splice(i, 2)[1]; };
const presses = Number(option('presses', 14));
const ignore = new RegExp(option('ignore', 'log ?out|sign ?out|delete|remove'), 'i');
const [base, ...paths] = args;
if (!base || !presses) {
  console.error("usage: translated-page-check.mjs https://example.com [/path/ ...] [--presses 14] [--ignore 'Log out']");
  process.exit(1);
}
const { chromium } = createRequire(join(process.cwd(), 'package.json'))('playwright');

/** Runs in the page's isolated world: the page's own patches of the DOM methods do not see it, as with the real translator. Returns the number of wrapped texts. */
const TRANSLATE = `(async () => {
  const skip = (node) => !node.data.trim() || !node.parentElement || node.parentElement.closest('font,script,style,noscript,textarea,code,pre,svg,[translate=no],.notranslate');
  const wrap = (node) => {
    if (skip(node)) return 0;
    const outer = document.createElement('font'), inner = document.createElement('font');
    outer.style.verticalAlign = inner.style.verticalAlign = 'inherit';
    inner.textContent = '\\u00ab' + node.data + '\\u00bb';
    outer.append(inner);
    node.parentNode.insertBefore(outer, node);
    node.remove();
    return 1;
  };
  const walk = (root) => {
    if (root.nodeType === 3) return wrap(root);
    if (root.nodeType !== 1) return 0;
    root.normalize();
    const texts = [], walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) texts.push(walker.currentNode);
    return texts.reduce((sum, node) => sum + wrap(node), 0);
  };
  document.documentElement.classList.add('translated-ltr');
  await new Promise((resolve) => setTimeout(resolve, 200));
  const count = walk(document.body);
  new MutationObserver((records) => records.forEach((record) => {
    if (record.type === 'characterData') { if (record.target.isConnected) wrap(record.target); }
    else record.addedNodes.forEach((node) => { if (node.isConnected && node.nodeName !== 'FONT') walk(node); });
  })).observe(document.body, { childList: true, subtree: true, characterData: true });
  return count;
})()`;

const LOST = /insertBefore|removeChild|not a child|NotFoundError/;
const length = (page) => page.evaluate(() => document.body.innerText.trim().length);

async function check(browser, url) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
  await page.route('**/*', (route) => (/^(GET|HEAD|OPTIONS)$/.test(route.request().method()) ? route.continue() : route.abort()));
  try {
    const response = await page.goto(url, { waitUntil: 'domcontentloaded' });
    if (!response?.ok()) return `the page answers ${response?.status()}`;
    await page.waitForLoadState('load', { timeout: 8000 }).catch(() => {}); // one slow picture does not matter
    await page.waitForTimeout(1500);
    const before = await length(page);
    const session = await context.newCDPSession(page);
    const { frameTree } = await session.send('Page.getFrameTree');
    const { executionContextId } = await session.send('Page.createIsolatedWorld', { frameId: frameTree.frame.id, worldName: 'translate' });
    const { result } = await session.send('Runtime.evaluate', { expression: TRANSLATE, contextId: executionContextId, awaitPromise: true, returnByValue: true });
    if (!result.value) return 'there was no text to translate';
    await page.waitForTimeout(300);

    const start = page.url().split('#')[0];
    const open = await page.evaluate(() => [...document.querySelectorAll('code,pre,kbd')]
      .filter((node) => {
        // Only text that is really open counts: a <pre> is fine when the <code> inside it has the mark.
        const words = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
        while (words.nextNode()) if (words.currentNode.data.trim() && !words.currentNode.parentElement.closest('[translate=no],.notranslate')) return true;
        return false;
      }).map((node) => node.textContent.trim().slice(0, 40)));
    if (open.length) console.log(`note ${url} | ${open.length} <code>, <pre> or <kbd> without translate="no", a browser translates them: ${[...new Set(open)].slice(0, 5).join(' | ')}`);
    const pressed = new Set();
    let least = Infinity;
    for (let i = 0; i < 60 && pressed.size < presses; i++) {
      const target = page.locator('button:visible, [role=tab]:visible, [role=combobox]:visible, [role=switch]:visible, summary:visible').nth(i);
      if (!(await target.count())) break;
      const name = `${await target.getAttribute('aria-label').catch(() => '')} ${await target.innerText().catch(() => '')}`;
      if (ignore.test(name)) continue;
      if (await target.evaluate((node) => node.type === 'submit' && Boolean(node.form)).catch(() => true)) continue; // also a button without a type
      if (!(await target.click({ timeout: 700 }).then(() => true, () => false))) continue;
      pressed.add(i);
      await page.waitForTimeout(250);
      if (page.url().split('#')[0] !== start) break; // it was a way to another page; that one is not translated
      least = Math.min(least, await length(page));
      await page.keyboard.press('Escape');
    }
    const lost = errors.find((text) => LOST.test(text));
    if (least < before * 0.2) return `EMPTY after a press${lost ? `: ${lost.split('\n')[0].slice(0, 160)}` : ''}`;
    if (lost) return lost.split('\n')[0].slice(0, 200);
    if (!pressed.size) return 'nothing to press: is this the right page?';
    console.log(`ok   ${url} | ${result.value} texts, ${pressed.size} presses`);
    return '';
  } catch (error) {
    return error.message.split('\n')[0];
  } finally {
    await context.close();
  }
}

const browser = await chromium.launch();
let red = 0;
for (const path of paths.length ? paths : ['/']) {
  const url = new URL(path, base).href;
  const problem = await check(browser, url);
  if (problem) { red += 1; console.log(`RED  ${url} | ${problem}`); }
}
await browser.close();
process.exit(red ? 1 : 0);
