// node --test languages-check.test.mjs. A stand-in site for each fault that real sites had.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { join } from 'node:path';
import test from 'node:test';

const TOOL = join(import.meta.dirname, 'languages-check.mjs');

/** A good site in en (without a prefix) and de; `fault` changes one thing. */
async function check(fault = {}) {
  const seen = [];
  const server = createServer((request, response) => {
    const at = new URL(request.url, `http://${request.headers.host}`);
    seen.push({ method: request.method, url: request.url, headers: request.headers });
    const origin = at.origin;
    const send = (status, headers = {}, body = '') => response.writeHead(status, headers).end(body);
    if (at.pathname === '/robots.txt') return send(200, {}, `User-agent: *\nSitemap: ${origin}/sitemap.xml\n`);
    if (at.pathname === '/sitemap.xml') return send(200, {}, `<urlset>${['/', '/about', '/de', '/de/about', ...(fault.listed ?? [])].map((one) => `<url><loc>${origin}${one}</loc></url>`).join('')}</urlset>`);
    if (/^\/en(\/|$)/.test(at.pathname)) return send(307, { location: at.pathname.replace(/^\/en/, '') || '/' });
    if (fault.challenge && at.pathname === '/about') return send(403, { 'cf-mitigated': 'challenge' });
    const lang = /^\/de(\/|$)/.test(at.pathname) ? 'de' : 'en';
    const page = lang === 'de' ? at.pathname.slice(3) : at.pathname.replace(/\/$/, '');
    if (!['', '/about'].includes(page)) return send(404);
    const wanted = /NEXT_LOCALE=(\w+)/.exec(request.headers.cookie ?? '')?.[1] ?? request.headers['accept-language']?.slice(0, 2);
    const byReader = page === '' ? fault.home : fault.everywhere;
    if (byReader && lang === 'en' && wanted === 'de') return send(307, { location: `/de${page}`, 'cache-control': fault.edge ? 's-maxage=60' : 'private, no-store' });
    const en = `${origin}${fault.prefixed ? '/en' : ''}${page || '/'}`;
    const de = fault.oneWay && lang === 'de' ? '' : `<link rel="alternate" hrefLang="en" href="${en}"/>`;
    const head = `<link rel="canonical" href="${lang === 'en' ? en : `${origin}/de${page}`}"/>${de}<link rel="alternate" hrefLang="de" href="${origin}/de${page}"/>${de.replace('"en"', '"x-default"')}`;
    send(200, { 'content-type': 'text/html', 'cache-control': 's-maxage=60', ...(fault.edge ? { 'cf-cache-status': 'HIT' } : {}), ...(fault.draft && lang === 'de' ? { 'x-robots-tag': 'noindex' } : {}), ...(fault.cookie ? { 'set-cookie': 'NEXT_LOCALE=en; Path=/' } : {}) },
      `<!doctype html><html lang="${lang}"><head>${head}</head><body>${page}</body></html>`);
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const child = spawn(process.execPath, [TOOL, `http://127.0.0.1:${server.address().port}/`, '--pause', '0']);
  let out = '';
  for (const stream of [child.stdout, child.stderr]) stream.on('data', (data) => { out += data; });
  const code = await new Promise((resolve) => child.on('close', resolve));
  server.close();
  return { code, out, seen };
}

test('a good site is green, and it was only read', async () => {
  const { code, out, seen } = await check({ edge: true });
  assert.equal(code, 0, out);
  assert.doesNotMatch(out, /RED|note/);
  assert.ok(seen.every(({ method }) => method === 'GET'));
  // Our own language may never fill the edge: such a request has a query of its own.
  assert.ok(seen.filter(({ headers }) => headers.cookie || (headers['accept-language'] ?? '*') !== '*').every(({ url }) => url.includes('languages-check=')));
});

test('one reader\'s language for all: `/` is kept and looks at the reader', async () => {
  const { code, out } = await check({ home: true, edge: true });
  assert.equal(code, 1, out);
  assert.match(out, /RED {2}\/ \| the edge keeps it.*browser in de is sent to \/de/);
  assert.match(out, /ok .*\/about \| the same for every reader/);
});

test('`/` may look at the reader where nobody keeps it', async () => {
  const { code, out } = await check({ home: true });
  assert.equal(code, 0, out);
  assert.match(out, /\/ \| by the reader, and nobody keeps it/);
});

for (const [name, fault, words] of [
  ['another page redirects by the reader', { everywhere: true }, /RED {2}\/about \| the same address answers by the reader/],
  ['a kept page sets a cookie', { cookie: true }, /RED {2}\/ \| kept for everybody and sets a cookie: NEXT_LOCALE/],
  ['canonical and hreflang name addresses that redirect', { prefixed: true }, /RED {2}\/ \| canonical http\S+\/en\/ answers 307 to \//],
  ['hreflang does not point back', { oneWay: true }, /RED .*hreflang de \/de does not point back/],
  ['hreflang names an edition that is not indexed', { draft: true }, /RED {2}\/ \| hreflang de \/de is noindex/],
  ['the sitemap names an old address', { listed: ['/en/about'] }, /RED {2}sitemap \| 1 of \d+ looked at: \/en\/about answers 307 to \/about/],
]) {
  test(name, async () => {
    const { code, out } = await check(fault);
    assert.equal(code, 1, out);
    assert.match(out, words);
  });
}

test('a page behind a challenge for scripts is no fault of its languages', async () => {
  const { code, out } = await check({ challenge: true });
  assert.equal(code, 0, out);
});
