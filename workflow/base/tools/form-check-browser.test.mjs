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
  getByLabel: () => one({ fill: async () => {} }), getByRole: () => one({ click: async () => { if (!process.env.SILENT) send(); } }), getByText: () => one({ waitFor: async () => {} }),
};
exports.chromium = { launch: async () => ({ newPage: async () => page, close: async () => {} }) };
`;

function run({ begin = 'open', sign = true, end = 'green', silent = false } = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'form-check-'));
  const log = join(dir, 'log');
  mkdirSync(join(dir, 'node_modules/playwright'), { recursive: true });
  writeFileSync(join(dir, 'node_modules/playwright/index.js'), PLAYWRIGHT);
  writeFileSync(join(dir, 'package.json'), '{}');
  writeFileSync(join(dir, 'form.json'), '{"steps":[{"fill":"Name","value":"x"},{"click":"Send"}],"says":"Thank you"}');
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
