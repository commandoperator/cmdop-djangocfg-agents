// node --test translated-page-check.test.mjs. Needs a real browser: skipped where `playwright` is not installed (WORKSPACE names a folder that has it).
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createServer } from 'node:http';
import { join } from 'node:path';
import test from 'node:test';

const TOOL = join(import.meta.dirname, 'translated-page-check.mjs');
const workspace = process.env.WORKSPACE ?? join(import.meta.dirname, '../../../frontend/apps/storybook');
const skip = existsSync(join(workspace, 'node_modules/playwright')) ? false : 'no playwright here';

/** A page that holds on to its text node, as React does, and empties itself when the node is gone. */
const page = (careful, more) => `<!doctype html><title>x</title><p>${'Some words to read. '.repeat(20)}</p>${more}<button type="button">Copy</button><form><button>Send</button></form><script>
const button = document.querySelector('button'), text = button.firstChild;
button.onclick = () => { fetch('/posted', { method: 'POST' }).catch(() => {}); if (${careful}) { button.textContent = 'Done'; return; } try { button.removeChild(text); } catch (error) { document.body.replaceChildren(); throw error; } };
</script>`;

let more = '';
async function run(careful, ...options) {
  const posted = [];
  const server = createServer((request, response) => {
    if (request.method === 'POST') posted.push(request.url);
    response.setHeader('content-type', 'text/html').end(page(careful, more));
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const child = spawn(process.execPath, [TOOL, `http://127.0.0.1:${server.address().port}`, '/', ...options], { cwd: workspace });
  let out = '';
  child.stdout.on('data', (data) => { out += data; });
  child.stderr.on('data', (data) => { out += data; });
  const code = await new Promise((resolve) => child.on('close', resolve));
  server.close();
  return { code, out, posted };
}

test('a page that loses its text is red and says why', { skip }, async () => {
  const { code, out } = await run(false);
  assert.equal(code, 1, out);
  assert.match(out, /RED .*EMPTY after a press.*removeChild/);
});

test('a page that lives on is green, and nothing was posted', { skip }, async () => {
  const { code, out, posted } = await run(true);
  assert.equal(code, 0, out);
  assert.match(out, /ok .* 1 presses/);
  assert.deepEqual(posted, []);
});

test('a page with nothing to press proves nothing', { skip }, async () => {
  const { code, out } = await run(true, '--ignore', 'Copy');
  assert.equal(code, 1);
  assert.match(out, /nothing to press/);
});

test('code that a browser would translate is noted, and only that', { skip }, async (t) => {
  t.after(() => { more = ''; });
  more = '<pre>\n<code translate="no">inside</code>\n</pre><div class="notranslate"><kbd>key</kbd></div>';
  assert.doesNotMatch((await run(true)).out, /note/);
  more += '<pre>open words <code translate="no">x</code></pre><code>bare</code>';
  const { code, out } = await run(true);
  assert.equal(code, 0, 'a note is not red');
  assert.match(out, /note .* 2 <code>, <pre> or <kbd>.*open words x \| bare/);
});
