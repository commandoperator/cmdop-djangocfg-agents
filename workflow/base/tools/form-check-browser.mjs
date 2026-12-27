#!/usr/bin/env node
// The browser's half of the form check (django_cfg.modules.django_form_check): a real browser opens the page, fills the form in and presses the button.
//
//   node form-check-browser.mjs contact --steps form.json --server "docker exec -i site-django python manage.py"
//
// `--server` is how `manage.py` of the site is reached; the key never leaves it. Run it where `playwright` is installed (a frontend workspace).
// form.json, in the words that a visitor sees:
//   { "steps": [ {"fill": "Name", "value": "Form check"}, {"fill": "Email", "value": "team+form-check@example.com"}, {"check": "I agree"}, {"click": "Send"} ],
//     "says": "Thank you", "block": ["googletagmanager.com"] }
//
// The page sends its form as it always does. The request is held for a moment, signed by the server for its exact body, and let go. Unsigned it never leaves: a
// check must not become a customer. Exit code: 0 green, 1 red, 2 a way is not proven.
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(`--${name}`); return i < 0 ? fallback : args[i + 1]; };
const form = args[0];
const server = option('server');
const stepsFile = option('steps');
const seconds = Number(option('timeout', 30));
if (!form || form.startsWith('--') || !server || !stepsFile) {
  console.error('usage: form-check-browser.mjs <form> --steps form.json --server "<how manage.py is run>" [--timeout 30]');
  process.exit(1);
}

/** `manage.py form_check_browser ...`: the words of `--server`, no shell. */
function ask(words, input) {
  const [command, ...rest] = server.split(/\s+/).filter(Boolean);
  const done = spawnSync(command, [...rest, 'form_check_browser', ...words], { input, encoding: 'utf8', timeout: 30 * 60_000 });
  const line = (done.stdout ?? '').trim().split('\n').reverse().find((text) => text.startsWith('{'));
  if (!line) throw new Error(`the server did not answer: ${(done.stderr || done.error?.message || '').trim().split('\n').pop()}`);
  return { ...JSON.parse(line), exit: done.status };
}

const { steps, says, block = [] } = JSON.parse(readFileSync(stepsFile, 'utf8'));
const { chromium } = createRequire(join(process.cwd(), 'package.json'))('playwright');

const run = ask(['begin', form]);
if (run.state !== 'open') {
  console.log(`${form} (page): RED | ${run.reason}`);
  process.exit(1);
}

const seen = []; // what the browser complained about: a blocked script explains more than "the button is not there"
let problem = '';
let answered;
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(seconds * 1000);
  page.on('pageerror', (error) => seen.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') seen.push(message.text()); });
  const done = new Promise((resolve) => { answered = resolve; });
  await page.route((url) => block.some((host) => url.hostname === host || url.hostname.endsWith(`.${host}`)), (route) => route.abort());
  // Host and path of the endpoint, whatever its query. Registered last, so it is asked first.
  const endpoint = new URL(run.url);
  await page.route((url) => url.host === endpoint.host && url.pathname === endpoint.pathname, async (route) => {
    const request = route.request();
    if (request.method() !== 'POST') return route.continue();
    try {
      const header = ask(['sign', run.run], request.postDataBuffer() ?? Buffer.alloc(0));
      delete header.exit;
      const response = await route.fetch({ headers: { ...(await request.allHeaders()), ...header }, maxRedirects: 0 });
      await route.fulfill({ response });
      answered(response.ok() ? '' : `${response.status()}: the form refused the page's lead`);
    } catch (error) {
      await route.abort().catch(() => {});
      answered(`the page's lead was not sent: ${error.message}`);
    }
  });

  const response = await page.goto(run.page, { waitUntil: 'load' });
  if (!response?.ok()) throw new Error(`the page answers ${response?.status()}`);
  for (const step of steps) {
    try {
      if (step.fill) await page.getByLabel(step.fill).first().fill(String(step.value));
      else if (step.select) await page.getByLabel(step.select).first().selectOption(String(step.value));
      else if (step.check) await page.getByLabel(step.check).first().check();
      else if (step.click) await page.getByRole('button', { name: step.click }).first().click();
      else throw new Error('no such step');
    } catch (error) {
      throw new Error(`${JSON.stringify(step)}: ${error.name === 'TimeoutError' ? `not on the page within ${seconds} s` : error.message}`);
    }
  }
  let timer;
  const late = new Promise((resolve) => { timer = setTimeout(() => resolve('the page sent no form'), seconds * 1000); });
  problem = await Promise.race([done, late]);
  clearTimeout(timer);
  if (!problem && says) await page.getByText(says).first().waitFor().catch(() => { problem = `the visitor does not read "${says}"`; });
} catch (error) {
  problem = error.message.split('\n')[0];
} finally {
  await browser.close();
}
if (problem && seen.length) problem += `. The browser says: ${seen[0]}`;

const result = ask(['end', run.run, ...(problem ? [`--problem=${problem.slice(0, 280)}`] : [])]);
console.log(`${form} (page): ${result.state.toUpperCase().replace('_', ' ')}${result.reason ? ` | ${result.reason}` : ''}`);
process.exit(result.state === 'green' ? 0 : result.state === 'not_proven' ? 2 : 1);
