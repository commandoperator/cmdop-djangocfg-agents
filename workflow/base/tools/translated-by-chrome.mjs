#!/usr/bin/env node
// Do pages live on in Chrome's own translation? `translated-page-check.mjs` does what the translator does; this one lets the real one work.
//
//   node translated-by-chrome.mjs https://example.com/ https://example.com/pricing/ [--to ru] [--channel chrome|msedge]
//
// For a person's computer and not for CI: a window opens (off the screen where the system lets it), with an empty profile that is made for the run and thrown
// away, never the person's. The page's text goes to Google or Microsoft as it does for every reader who translates, so use it on public pages only. Before a new
// version of `translation-resilience`, and for a browser that nobody has tried. Reads only: a request that is not GET, HEAD or OPTIONS is cut off, no
// analytics are told, and submit buttons are not pressed. Run it where `playwright` is installed. Exit code: 0 alive, 1 not, 2 the browser did not translate.
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(`--${name}`); return i < 0 ? fallback : args.splice(i, 2)[1]; };
const to = option('to', 'ru');
const channel = option('channel', 'chrome');
if (!args.length) {
  console.error('usage: translated-by-chrome.mjs URL... [--to ru] [--channel chrome|msedge]');
  process.exit(1);
}
const { chromium } = createRequire(join(process.cwd(), 'package.json'))('playwright');

const profile = mkdtempSync(join(tmpdir(), 'translated-'));
mkdirSync(join(profile, 'Default'));
writeFileSync(join(profile, 'Default/Preferences'), JSON.stringify({
  translate: { enabled: true }, translate_blocked_languages: [to], translate_allowlists: { en: to }, intl: { accept_languages: `${to},en`, selected_languages: `${to},en` },
}));
// Playwright's own arguments switch the translator off, so none of them is taken.
const context = await chromium.launchPersistentContext(profile, {
  channel, headless: false, ignoreDefaultArgs: true, viewport: null,
  args: ['--remote-debugging-pipe', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--window-position=2400,1400', '--window-size=1280,900', `--lang=${to}`, 'about:blank'],
});
const COUNTS = /(^|\.)(google-analytics\.com|analytics\.google\.com|googletagmanager\.com|doubleclick\.net)$/;
const TRANSLATOR = /(^|\.)(translate[\w-]*\.(googleapis|google)\.com|microsofttranslator\.com|edge\.microsoft\.com|bing\.com)$/;
await context.route('**/*', (route) => {
  const request = route.request();
  const { hostname } = new URL(request.url());
  const writes = !/^(GET|HEAD|OPTIONS)$/.test(request.method()) && !TRANSLATOR.test(hostname);
  return writes || COUNTS.test(hostname) ? route.abort() : route.continue();
});

let code = 0;
for (const url of args) {
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message.split('\n')[0].slice(0, 160)));
  const look = () => page.evaluate(() => ({ fonts: document.querySelectorAll('font').length, length: document.body.innerText.trim().length, on: /translated-/.test(document.documentElement.className) }));
  let said = '';
  try {
    await page.goto(url, { waitUntil: 'load' });
    await page.waitForFunction(() => /translated-/.test(document.documentElement.className) && document.querySelectorAll('font').length > 4, null, { timeout: 20_000 }).catch(() => {});
    const before = await look();
    if (!before.on || before.fonts < 5) {
      code = Math.max(code, 2);
      said = `NOT TRANSLATED ${url} | is the page in English, and is this ${channel} allowed to translate?`;
    } else {
      let pressed = 0;
      for (const button of (await page.locator('button:visible, [role=tab]:visible, summary:visible').all()).slice(0, 14)) {
        if (/log ?out|sign ?out|delete|remove/i.test(await button.innerText().catch(() => ''))) continue;
        if (await button.evaluate((node) => node.type === 'submit' && Boolean(node.form)).catch(() => true)) continue;
        pressed += await button.click({ timeout: 1000 }).then(() => 1, () => 0);
        await page.waitForTimeout(250);
        await page.keyboard.press('Escape');
        if (page.url().split('#')[0] !== url.split('#')[0]) break;
      }
      const after = await look();
      const red = after.length < before.length * 0.2 || errors.some((text) => /insertBefore|removeChild|not a child|NotFoundError/.test(text));
      if (red) code = 1;
      said = `${red ? 'RED ' : 'ok  '} ${url} | ${before.fonts} translated texts, ${pressed} presses, ${before.length} then ${after.length} letters${errors.length ? ` | ${[...new Set(errors)].slice(0, 2).join(' | ')}` : ''}`;
    }
  } catch (error) {
    code = 1;
    said = `RED  ${url} | ${error.message.split('\n')[0]}`;
  }
  console.log(said);
  await page.close();
}
await context.close();
rmSync(profile, { recursive: true, force: true });
process.exit(code);
