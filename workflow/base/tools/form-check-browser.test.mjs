// node --test form-check-browser.test.mjs. The site's side and the browser are stand-ins; what is tested is that nothing leaves unsigned and that each end has its exit code.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';

const TOOL = join(import.meta.dirname, 'form-check-browser.mjs');

/** A browser that knows one page: its button sends the form to the endpoint through the tool's own route. */
const PLAYWRIGHT = `
const { appendFileSync } = require('node:fs');
const say = (text) => appendFileSync(process.env.LOG, text + '\\n');
const routes = [];
const send = async () => {
  const url = new URL('https://api.example.com/contact/');
  const [, handler] = routes.toReversed().find(([matches]) => matches(url));
  await handler({
    request: () => ({ method: () => 'POST', postDataBuffer: () => Buffer.from('{"name":"x"}'), allHeaders: async () => ({ origin: 'https://example.com' }) }),
    fetch: async ({ headers }) => { say('SENT ' + (headers['X-Form-Check'] ?? 'UNSIGNED')); return { ok: () => true, status: () => 201 }; },
    fulfill: async () => {}, abort: async () => say('ABORTED'), continue: async () => say('SENT UNSIGNED'),
  });
};
const one = (it) => ({ first: () => it });
const page = {
  setDefaultTimeout() {}, on() {}, route: async (matches, handler) => { routes.push([matches, handler]); }, goto: async () => ({ ok: () => true, status: () => 200 }),
  getByLabel: () => one({ fill: async () => {} }), getByRole: (role, { name }) => role === 'link' ? name : {
    or: (link) => one({ click: async () => say('OPENED by a button or a link: ' + link) }),
    ...one({ click: async () => { if (!process.env.SILENT) send(); }, waitFor: async () => {}, isEnabled: async () => !process.env.SILENT }),
  }, getByText: () => one({ waitFor: async () => {} }),
};
exports.chromium = { launch: async () => ({ newPage: async () => page, close: async () => {} }) };
`;

function run({ begin = 'open', sign = true, end = 'green', silent = false } = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'form-check-'));
  const log = join(dir, 'log');
  mkdirSync(join(dir, 'node_modules/playwright'), { recursive: true });
  writeFileSync(join(dir, 'node_modules/playwright/index.js'), PLAYWRIGHT);
  writeFileSync(join(dir, 'package.json'), '{}');
  writeFileSync(join(dir, 'form.json'), '{"steps":[{"click":"Write to us"},{"fill":"Name","value":"x"},{"click":"Send"}],"says":"Thank you"}');
  const manage = join(dir, 'manage.mjs');
  writeFileSync(manage, `#!${process.execPath}
import { appendFileSync, readFileSync } from 'node:fs';
const [, action, ...rest] = process.argv.slice(2);
appendFileSync(${JSON.stringify(log)}, action + ' ' + rest.join(' ') + '\\n');
if (action === 'begin') console.log(JSON.stringify({ run: 'r1', state: ${JSON.stringify(begin)}, reason: 'why', page: 'https://example.com/contact', url: 'https://api.example.com/contact/' }));
if (action === 'sign') { if (!${sign}) process.exit(1); console.log(JSON.stringify({ 'X-Form-Check': 'for ' + readFileSync(0, 'utf8') })); }
if (action === 'end') { const red = rest.some((word) => word.startsWith('--problem')); console.log(JSON.stringify({ run: 'r1', state: red ? 'red' : ${JSON.stringify(end)}, reason: '' })); }
`);
  chmodSync(manage, 0o755);
  const done = spawnSync(process.execPath, [TOOL, 'contact', '--steps', 'form.json', '--server', manage, '--timeout', '1'],
    { cwd: dir, encoding: 'utf8', env: { ...process.env, LOG: log, SILENT: silent ? '1' : '' } });
  return { code: done.status, out: done.stdout + done.stderr, log: existsSync(log) ? readFileSync(log, 'utf8') : '' };
}

test('the page sends its form, signed for its exact body', () => {
  const { code, out, log } = run();
  assert.equal(code, 0, out);
  assert.match(log, /OPENED by a button or a link: Write to us\n/);
  assert.match(log, /SENT for \{"name":"x"\}/);
  assert.match(out, /contact \(page\): GREEN/);
});

test('without a signature nothing leaves', () => {
  const { code, log } = run({ sign: false });
  assert.equal(code, 1);
  assert.match(log, /ABORTED/);
  assert.doesNotMatch(log, /SENT/);
  assert.match(log, /--problem=the page's lead was not sent/);
});

test('an endpoint that does not know the mark: no browser at all', () => {
  const { code, log } = run({ begin: 'red' });
  assert.equal(code, 1);
  assert.equal(log, 'begin contact\n');
});

test('a page that sends nothing is red, a way without a proof is 2', () => {
  const silent = run({ silent: true });
  assert.equal(silent.code, 1);
  assert.match(silent.log, /the page sent no form/);
  assert.equal(run({ end: 'not_proven' }).code, 2);
});

test('in a container it asks for a signature and reaches nothing itself', () => {
  const dir = mkdtempSync(join(tmpdir(), 'form-check-'));
  const log = join(dir, 'log');
  mkdirSync(join(dir, 'node_modules/playwright'), { recursive: true });
  writeFileSync(join(dir, 'node_modules/playwright/index.js'), PLAYWRIGHT);
  writeFileSync(join(dir, 'package.json'), '{}');
  const task = { page: 'https://example.com/contact', url: 'https://api.example.com/contact/', steps: [{ click: 'Send' }], seconds: 1 };
  const pipe = (answer) => spawnSync(process.execPath, [TOOL, '--pipe'], { cwd: dir, encoding: 'utf8', input: [task, answer].map((it) => `${JSON.stringify(it)}\n`).join(''), env: { ...process.env, LOG: log } });
  const said = pipe({ headers: { 'X-Form-Check': 'good' } }).stdout.trim().split('\n').map((line) => JSON.parse(line));
  assert.deepEqual(said, [{ ready: true }, { sign: Buffer.from('{"name":"x"}').toString('base64') }, { problem: '' }]);
  assert.match(readFileSync(log, 'utf8'), /SENT good/);
  writeFileSync(log, '');
  assert.match(pipe({ error: 'no' }).stdout, /the page's lead was not sent: no/);
  assert.doesNotMatch(readFileSync(log, 'utf8'), /SENT/);
});

test('a look presses no last button, and says when it cannot be pressed', () => {
  const dir = mkdtempSync(join(tmpdir(), 'form-check-'));
  const log = join(dir, 'log');
  mkdirSync(join(dir, 'node_modules/playwright'), { recursive: true });
  writeFileSync(join(dir, 'node_modules/playwright/index.js'), PLAYWRIGHT);
  writeFileSync(join(dir, 'package.json'), '{}');
  writeFileSync(join(dir, 'form.json'), '{"steps":[{"fill":"Name","value":"x"},{"click":"Send"}],"says":"Thank you"}');
  const look = (off) => spawnSync(process.execPath, [TOOL, '--look', '--page', 'https://example.com/contact', '--steps', 'form.json'], { cwd: dir, encoding: 'utf8', env: { ...process.env, LOG: log, SILENT: off } });
  assert.deepEqual([look('').status, existsSync(log)], [0, false], 'the last button was pressed');
  const shut = look('1');
  assert.equal(shut.status, 1);
  assert.match(shut.stdout, /RED \| \{"click":"Send"\}: it is there and cannot be pressed/);
});

test('the browser in a container reaches public addresses only', async () => {
  const { createServer } = await import('node:http');
  const { publicOnly } = await import('./form-check-browser.mjs');
  const inside = createServer((_, answer) => answer.end('secret')).listen(0, '127.0.0.1');
  await new Promise((resolve) => { inside.on('listening', resolve); });
  const { port } = inside.address();
  const proxy = new URL((await publicOnly()).server);
  const { request } = await import('node:http');
  const through = (options) => new Promise((resolve) => {
    const asked = request({ host: proxy.hostname, port: proxy.port, agent: false, ...options });
    asked.on('response', (got) => { got.resume(); resolve(got.statusCode); }).on('connect', (got, socket) => { socket.destroy(); resolve(got.statusCode); }).on('error', () => resolve('error')).end();
  });
  for (const host of [`127.0.0.1:${port}`, `localhost:${port}`, `2130706433:${port}`, `[::1]:${port}`, `[::ffff:127.0.0.1]:${port}`, '10.0.0.1:80', '172.17.0.1:80', '192.168.1.1:80', '169.254.169.254:80', '100.64.0.1:80', '0.0.0.0:80', '[fd00::1]:80', '[fe80::1]:80']) {
    assert.equal(await through({ method: 'CONNECT', path: host }), 403, `CONNECT ${host}`);
    assert.equal(await through({ path: `http://${host}/` }), 403, `GET ${host}`);
  }
  inside.close();
});
