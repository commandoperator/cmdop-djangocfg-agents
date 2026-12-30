#!/usr/bin/env node
// The browser's half of the form check (django_cfg.modules.django_form_check): a real browser opens the page, fills the form in and presses the button.
//
//   node form-check-browser.mjs contact --steps form.json --server "docker exec -i site-django python manage.py"
//   node form-check-browser.mjs --pipe        inside a container, for form-checks-daily.py: it cannot reach manage.py and only asks for a signature.
//                                             The browser then reaches public addresses only; --any-address lifts that for a site on this machine
//   node form-check-browser.mjs --look --page https://example.com/contact --steps form.json
//                                             sends nothing: walks the steps up to the last button and looks whether it can be pressed. Before a
//                                             release that touches the form, also on localhost
//
// `--server` is how `manage.py` of the site is reached; the key never leaves it. Run it where `playwright` is installed (a frontend workspace).
// form.json, in the words that a visitor sees:
//   { "steps": [ {"fill": "Name", "value": "Form check"}, {"fill": "Email", "value": "team+form-check@example.com"}, {"check": "I agree"}, {"click": "Send"} ],
//     "says": "Thank you", "block": ["googletagmanager.com"] }
// "block" names hosts that are not asked (analytics, or the check counts as a visitor). "only" turns it round: besides the page and its endpoint nothing but these hosts.
//
// The page sends its form as it always does. The request is held for a moment, signed by the server for its exact body, and let go. Unsigned it never leaves: a
// check must not become a customer. Exit code: 0 green, 1 red, 2 a way is not proven.
import { spawnSync } from 'node:child_process';
import { lookup } from 'node:dns/promises';
import { readFileSync, realpathSync } from 'node:fs';
import http from 'node:http';
import { createRequire } from 'node:module';
import { BlockList, connect, isIPv6 } from 'node:net';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(`--${name}`); return i < 0 ? fallback : args[i + 1]; };

/** Opens the page and does the steps. Returns what went wrong, or ''. `sign` gets the exact body and returns the header. */
async function browse({ page: address, url, steps, says, block = [], only, seconds = 30, look = false }, sign, launch = () => chromium().launch()) {
  const seen = []; // what the browser complained about: a blocked script explains more than "the button is not there"
  const under = (host, hosts) => hosts.some((one) => host === one || host.endsWith(`.${one}`));
  let problem = '';
  let answered;
  const browser = await launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(seconds * 1000);
    page.on('pageerror', (error) => seen.push(error.message));
    page.on('console', (message) => { if (message.type() === 'error') seen.push(message.text()); });
    const done = new Promise((resolve) => { answered = resolve; });
    // Host and path of the endpoint, whatever its query. Registered last, so it is asked first.
    const endpoint = look ? null : new URL(url);
    const known = only && [new URL(address).hostname, ...(endpoint ? [endpoint.hostname] : []), ...only];
    await page.route((to) => under(to.hostname, block) || (known && /^http/.test(to.protocol) && !under(to.hostname, known)), (route) => route.abort());
    // A look changes nothing anywhere, whatever a step sets off: neither a form nor a count of a visitor.
    if (look) await page.route(() => true, (route) => (/^(GET|HEAD|OPTIONS)$/.test(route.request().method()) ? route.fallback() : route.abort()));
    else await page.route((to) => to.host === endpoint.host && to.pathname === endpoint.pathname, async (route) => {
      const request = route.request();
      if (request.method() !== 'POST') return route.continue();
      try {
        const header = await sign(request.postDataBuffer() ?? Buffer.alloc(0));
        const response = await route.fetch({ headers: { ...(await request.allHeaders()), ...header }, maxRedirects: 0 });
        await route.fulfill({ response });
        answered(response.ok() ? '' : `${response.status()}: the form refused the page's lead`);
      } catch (error) {
        await route.abort().catch(() => {});
        answered(`the page's lead was not sent: ${error.message}`);
      }
    });

    const response = await page.goto(address, { waitUntil: 'load' });
    if (!response?.ok()) throw new Error(`the page answers ${response?.status()}`);
    const send = steps.findLastIndex((step) => step.click);
    for (const [i, step] of steps.entries()) {
      try {
        if (look && i === send) {
          const button = page.getByRole('button', { name: step.click }).first();
          await button.waitFor();
          if (!(await button.isEnabled())) throw new Error('it is there and cannot be pressed after the steps before it');
          break;
        }
        if (step.fill) await page.getByLabel(step.fill).first().fill(String(step.value));
        else if (step.select) await page.getByLabel(step.select).first().selectOption(String(step.value));
        else if (step.check) await page.getByLabel(step.check).first().check();
        else if (step.click) {
          const button = page.getByRole('button', { name: step.click });
          // What opens the form may be a link: it works before the scripts are there. What sends it is a button.
          await (i < send ? button.or(page.getByRole('link', { name: step.click })) : button).first().click();
        }
        else throw new Error('no such step');
      } catch (error) {
        const missing = error.name === 'TimeoutError';
        const there = look && missing ? await names(page, step.click ? 'button, [role=button], input[type=submit], a[href]' : 'label, input, textarea, select') : '';
        throw new Error(`${JSON.stringify(step)}: ${missing ? `not on the page within ${seconds} s${there && `. There is: ${there}`}` : error.message}`);
      }
    }
    if (look) return '';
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
  // A look has cut requests off itself, so what the browser says about them explains nothing.
  return (problem && seen.length && !look ? `${problem}. The browser says: ${seen[0]}` : problem).slice(0, 280);
}

/** What a visitor reads on the fields or buttons that can be seen: whoever renamed one finds the new word here. */
async function names(page, selector) {
  const found = await page.locator(selector).evaluateAll((all) => all.filter((one) => one.getClientRects().length)
    .map((one) => (one.innerText || one.getAttribute('aria-label') || one.getAttribute('placeholder') || one.value || '').trim().replace(/\s+/g, ' ').slice(0, 40)).filter(Boolean)).catch(() => []);
  return [...new Set(found)].slice(0, 6).join(', ');
}

function chromium() {
  const load = createRequire(join(process.cwd(), 'package.json'));
  try { return load('playwright').chromium; } catch { return load('playwright-core').chromium; }
}

const PRIVATE = new BlockList();
for (const net of ['0.0.0.0/8', '10.0.0.0/8', '100.64.0.0/10', '127.0.0.0/8', '169.254.0.0/16', '172.16.0.0/12', '192.0.0.0/24', '192.168.0.0/16', '198.18.0.0/15', '224.0.0.0/3']) {
  const [start, bits] = net.split('/');
  PRIVATE.addSubnet(start, Number(bits), 'ipv4');
}
const isPublic = (ip) => (isIPv6(ip) ? /^[23]/.test(ip) && !/^(2002|2001:0{0,3}:|2001::)/i.test(ip) : !PRIVATE.check(ip, 'ipv4'));

/** A proxy that looks a name up once and connects to the address it has judged: a second look-up could give another one. */
export async function publicOnly() {
  const find = async (host) => {
    const found = await lookup(host.replace(/^\[|\]$/g, ''), { all: true });
    if (!found.length || !found.every(({ address }) => isPublic(address))) throw new Error('not a public address');
    return (found.find(({ family }) => family === 4) ?? found[0]).address;
  };
  const proxy = http.createServer(async (asked, answer) => {
    try {
      const url = new URL(asked.url);
      const onward = http.request({ host: await find(url.hostname), port: url.port || 80, method: asked.method, path: url.pathname + url.search, headers: asked.headers },
        (got) => { answer.writeHead(got.statusCode, got.headers); got.pipe(answer); });
      onward.on('error', () => answer.destroy());
      asked.pipe(onward);
    } catch { answer.writeHead(403).end(); }
  });
  proxy.on('connect', async (asked, socket, head) => {
    socket.on('error', () => {});
    try {
      const url = new URL(`http://${asked.url}`);
      const onward = connect(Number(url.port || 80), await find(url.hostname), () => { socket.write('HTTP/1.1 200 OK\r\n\r\n'); onward.write(head); onward.pipe(socket); socket.pipe(onward); });
      onward.on('error', () => socket.destroy());
      socket.on('close', () => onward.destroy());
    } catch { socket.end('HTTP/1.1 403 Forbidden\r\n\r\n'); }
  });
  await new Promise((resolve) => { proxy.listen(0, '127.0.0.1', resolve); });
  proxy.unref(); // it serves the browser and does not keep the program alive
  return { server: `http://127.0.0.1:${proxy.address().port}` };
}

/** Lines of JSON: {"ready":true} once the browser runs, the task comes in, {"sign": base64} goes out and its headers come back, {"problem": ""} ends it. */
async function pipe() {
  const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
  const read = async () => { const { value, done } = await lines.next(); if (done) throw new Error('nobody answers'); return JSON.parse(value); };
  const say = (word) => process.stdout.write(`${JSON.stringify(word)}\n`);
  // `<-loopback>`: without it Chromium goes to localhost past the proxy. WebRTC would go past it too.
  const launch = args.includes('--any-address') ? {}
    : { proxy: { ...(await publicOnly()), bypass: '<-loopback>' }, args: ['--force-webrtc-ip-handling-policy=disable_non_proxied_udp'] };
  let browser;
  try { browser = await chromium().launch(launch); } catch (error) {
    // No {"ready":true}: the caller opens no run, and no site is told that its form is red.
    console.error(error.message.split('\n')[0]);
    process.exit(1);
  }
  say({ ready: true });
  const problem = await browse(await read(), async (body) => {
    say({ sign: body.toString('base64') });
    const { headers, error } = await read();
    if (!headers) throw new Error(error ?? 'no signature');
    return headers;
  }, () => browser).catch((error) => error.message.split('\n')[0]);
  say({ problem });
  process.exit(0);
}

/** A person's look at a page of theirs: no server, no run, nothing sent. */
async function lookOnly() {
  const [address, stepsFile] = [option('page'), option('steps')];
  if (!address || !stepsFile) {
    console.error('usage: form-check-browser.mjs --look --page https://site/contact --steps form.json [--timeout 10]');
    process.exit(1);
  }
  const problem = await browse({ ...JSON.parse(readFileSync(stepsFile, 'utf8')), page: address, seconds: Number(option('timeout', 10)), look: true });
  console.log(`${address}: ${problem ? `RED | ${problem}` : 'every step is there; nothing was sent'}`);
  process.exit(problem ? 1 : 0);
}

async function direct() {
  const [form, server, stepsFile] = [args[0], option('server'), option('steps')];
  if (!form || form.startsWith('--') || !server || !stepsFile) {
    console.error('usage: form-check-browser.mjs <form> --steps form.json --server "<how manage.py is run>" [--timeout 30]');
    process.exit(1);
  }
  /** `manage.py form_check_browser ...`: the words of `--server`, no shell. */
  const ask = (words, input) => {
    const [command, ...rest] = server.split(/\s+/).filter(Boolean);
    const done = spawnSync(command, [...rest, 'form_check_browser', ...words], { input, encoding: 'utf8', timeout: 30 * 60_000 });
    const line = (done.stdout ?? '').trim().split('\n').reverse().find((text) => text.startsWith('{'));
    if (!line) throw new Error(`the server did not answer: ${(done.stderr || done.error?.message || '').trim().split('\n').pop()}`);
    return JSON.parse(line);
  };
  const task = JSON.parse(readFileSync(stepsFile, 'utf8'));
  chromium(); // before a run is opened: without a browser there is nothing to check
  const run = ask(['begin', form]);
  if (run.state !== 'open') {
    console.log(`${form} (page): RED | ${run.reason}`);
    process.exit(1);
  }
  const problem = await browse({ ...task, page: run.page, url: run.url, seconds: Number(option('timeout', 30)) }, (body) => ask(['sign', run.run], body));
  const result = ask(['end', run.run, ...(problem ? [`--problem=${problem}`] : [])]);
  console.log(`${form} (page): ${result.state.toUpperCase().replace('_', ' ')}${result.reason ? ` | ${result.reason}` : ''}`);
  process.exit(result.state === 'green' ? 0 : result.state === 'not_proven' ? 2 : 1);
}

if (realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) await (args.includes('--pipe') ? pipe() : args.includes('--look') ? lookOnly() : direct());
