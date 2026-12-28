#!/usr/bin/env node
// Do the languages of a live site hold, for a reader and for a search engine?
//
//   node languages-check.mjs https://example.com/ [https://example.com/pricing/ ...] [--pages 6] [--cookie NEXT_LOCALE] [--pause 150]
//
// Asks from outside, reads only, no browser. What it looks at:
//   - Does the edge keep `/`? Then `/` may not look at the reader: the redirect made for one would go to all.
//   - Any other page answers the same whatever language the browser or the cookie names, without a redirect.
//   - A page that is kept for everybody sets no cookie.
//   - Canonical, hreflang and the sitemap name addresses that answer 200 themselves, and hreflang points back.
// The requests with a reader's language carry a query of their own, so that an edge that keys by the whole address keeps none of our answers.
// Exit code: 0 fine, 1 something is RED. A `note` is worth a look and no fault.
const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(`--${name}`); return i < 0 ? fallback : args.splice(i, 2)[1]; };
const SAMPLE = Number(option('pages', 6));
const COOKIE = option('cookie', 'NEXT_LOCALE');
const PAUSE = Number(option('pause', 150)); // one request at a time, with so many milliseconds between: a live site is no test bench
if (!args.length || args.some((url) => !/^https?:\/\//.test(url))) {
  console.error('usage: languages-check.mjs https://site/ [more pages] [--pages 6] [--cookie NEXT_LOCALE]');
  process.exit(1);
}

let red = 0;
const say = (kind, text) => { red += kind === 'RED'; console.log(`${kind.padEnd(4)} ${text}`); };
const run = Math.random().toString(36).slice(2, 8);
const asked = new Map();

let turn = Promise.resolve();
function ask(url, headers) {
  const mine = turn.then(() => send(url, headers));
  turn = mine.then(() => new Promise((resolve) => { setTimeout(resolve, PAUSE); }));
  return mine;
}

async function send(url, headers = {}) {
  for (let left = 1; ; left -= 1) {
    try {
      const answer = await fetch(url, { redirect: 'manual', headers: { 'user-agent': 'Mozilla/5.0 (compatible; languages-check)', accept: 'text/html,*/*', ...headers }, signal: AbortSignal.timeout(20_000) });
      const location = answer.headers.get('location');
      return { url, status: answer.status, headers: answer.headers, to: location && new URL(location, url).href, body: await answer.text() };
    } catch (error) {
      if (!left) return { url, status: 0, headers: new Headers(), to: null, body: '', error: error.cause?.code ?? error.name };
    }
  }
}
/** As a search engine asks: no cookie and no language. Each address once. */
const plain = (url) => asked.get(url) ?? asked.set(url, ask(url)).get(url);
const reader = (url, language, cookie) => {
  const own = new URL(url);
  own.searchParams.set('languages-check', `${run}${language}${cookie ?? ''}`);
  return ask(own.href, { 'accept-language': `${language},${language};q=0.9`, ...(cookie ? { cookie: `${COOKIE}=${cookie}` } : {}) });
};

/** Whether something between us and the server answered, or took the answer to keep it. */
const kept = ({ headers }) => /^(HIT|STALE|EXPIRED|UPDATING|REVALIDATED|MISS)$/i.test(headers.get('cf-cache-status') ?? '')
  || Number(headers.get('age')) > 0 || /\bhit\b/i.test(headers.get('x-cache') ?? '');
const forAll = ({ headers }) => /s-maxage|public/.test(headers.get('cache-control') ?? '') && !/private|no-store/.test(headers.get('cache-control') ?? '');
const challenged = ({ headers }) => headers.get('cf-mitigated') === 'challenge';
const path = (url) => { const { pathname, search } = new URL(url); return pathname + search; };
const same = (a, b) => a.replace(/\/$/, '') === b.replace(/\/$/, '');

const attribute = (tag, name) => new RegExp(`\\b${name}\\s*=\\s*("([^"]*)"|'([^']*)')`, 'i').exec(tag)?.slice(2).find((value) => value !== undefined)?.replace(/&amp;/g, '&');
function named({ url, body, headers }) {
  const links = [...body.matchAll(/<link\b[^>]*>/gi)].map(([tag]) => ({ rel: attribute(tag, 'rel'), language: attribute(tag, 'hreflang'), href: attribute(tag, 'href') }));
  for (const [, href, rest] of (headers.get('link') ?? '').matchAll(/<([^>]*)>([^,]*)/g)) links.push({ rel: attribute(rest, 'rel'), language: attribute(rest, 'hreflang'), href });
  const absolute = (href) => new URL(href, url).href;
  return {
    canonical: links.filter(({ rel, href }) => rel === 'canonical' && href).map(({ href }) => absolute(href)),
    languages: new Map(links.filter(({ rel, language, href }) => rel === 'alternate' && language && href).map(({ language, href }) => [language, absolute(href)])),
    lang: attribute(/<html\b[^>]*>/i.exec(body)?.[0] ?? '', 'lang'),
    noindex: /<meta\b[^>]*name=["']robots["'][^>]*noindex/i.test(body) || /noindex/i.test(headers.get('x-robots-tag') ?? ''),
  };
}

async function sitemap(origin) {
  const robots = await plain(`${origin}/robots.txt`);
  const queue = [...robots.body.matchAll(/^\s*sitemap:\s*(\S+)/gim)].map(([, url]) => url);
  if (!queue.length) queue.push(`${origin}/sitemap.xml`);
  for (let depth = 0; depth < 4 && queue.length; depth += 1) {
    const { status, body, url } = await plain(queue.shift());
    const found = [...body.matchAll(/<loc>\s*([^<\s]+)\s*<\/loc>/g)].map(([, loc]) => loc.replace(/&amp;/g, '&'));
    if (status !== 200 || !found.length) { say('note', `${path(url)} | no addresses in the sitemap (${status})`); continue; }
    if (/<sitemapindex/.test(body)) { queue.unshift(...found); continue; }
    const step = Math.max(1, Math.floor(found.length / SAMPLE));
    return found.filter((_, i) => i % step === 0).slice(0, SAMPLE);
  }
  return [];
}

async function look(url, isHome) {
  const first = await plain(url);
  const at = path(url);
  if (challenged(first)) return say('note', `${at} | the edge asks scripts to prove that they are people: look at this page in a browser`);
  if (first.status !== 200) return say('RED', `${at} | answers ${first.status || first.error}${first.to ? ` to ${path(first.to)}` : ''} to somebody without a cookie, as search engines are`);
  const { canonical, languages, lang, noindex } = named(first);
  // Again: the first answer may be the one that filled the edge.
  const second = await ask(url);
  const isKept = kept(first) || kept(second);
  if (first.headers.getSetCookie().length && (isKept || forAll(first))) say('RED', `${at} | kept for everybody and sets a cookie: ${first.headers.getSetCookie().map((one) => one.split('=')[0]).join(', ')}`);

  const others = [...languages.keys()].filter((one) => one !== 'x-default' && one.toLowerCase() !== (lang ?? '').toLowerCase());
  const other = others[0] ?? (lang?.startsWith('en') === false ? 'en' : 'ru');
  const answers = await Promise.all([[other], [lang ?? 'en', other], [other, lang ?? 'en']].map(([language, cookie]) => reader(url, language, cookie).then((answer) => ({ ...answer, who: `a browser in ${language}${cookie ? ` with the choice ${cookie}` : ''}` }))));
  const moved = answers.filter((answer) => answer.to || (named(answer).lang ?? lang) !== lang);
  for (const answer of answers.filter(({ status, to }) => status !== 200 && !to)) say('note', `${at} | ${answer.who} gets ${answer.status || answer.error}`);
  const said = moved.map((answer) => `${answer.who} ${answer.to ? `is sent to ${new URL(answer.to).pathname}` : `reads ${named(answer).lang}`}`).join('; ');
  if (moved.length && !isHome) say('RED', `${at} | the same address answers by the reader: ${said}`);
  else if (moved.length && (isKept || moved.some((answer) => forAll(answer)))) say('RED', `${at} | the edge keeps it, and it answers by the reader, so one reader's language goes to all: ${said}`);
  else if (moved.length) say('ok', `${at} | by the reader, and nobody keeps it: ${said}`);
  else say('ok', `${at} | the same for every reader${isKept ? ', kept by the edge' : ''}`);

  if (noindex) return say('note', `${at} | noindex: canonical and hreflang are not looked at`);
  if (canonical.length !== 1) say(canonical.length ? 'RED' : 'note', `${at} | ${canonical.length} canonical links`);
  else if (!same(canonical[0], url)) say('note', `${at} | its canonical is another address: ${canonical[0]}`);
  const targets = new Map([...canonical.map((href) => ['canonical', href]), ...[...languages].map(([language, href]) => [`hreflang ${language}`, href])]);
  const wrong = [];
  await Promise.all([...targets].map(async ([what, href]) => {
    const answer = await plain(href);
    if (challenged(answer)) return;
    if (answer.status !== 200) wrong.push(`${what} ${href} answers ${answer.status || answer.error}${answer.to ? ` to ${path(answer.to)}` : ''}`);
    else if (named(answer).noindex) wrong.push(`${what} ${path(href)} is noindex`);
    else if (what.startsWith('hreflang') && what !== 'hreflang x-default' && ![...named(answer).languages.values()].some((back) => same(back, url))) wrong.push(`${what} ${path(href)} does not point back`);
  }));
  if (languages.size && ![...languages.values()].some((href) => same(href, url))) wrong.push('hreflang does not name the page itself');
  if (wrong.length) say('RED', `${at} | ${wrong.slice(0, 4).join('; ')}${wrong.length > 4 ? `; and ${wrong.length - 4} more` : ''}`);
  else if (targets.size) say('ok', `${at} | canonical and ${languages.size} hreflang answer themselves`);
}

for (const [i, url] of args.entries()) {
  const { origin, pathname } = new URL(url);
  if (i === 0 || new URL(args[i - 1]).origin !== origin) console.log(`\n${origin}`);
  await look(url, pathname === '/');
  if (pathname !== '/' || args.length > 1) continue;
  // One page given, the home page: the sitemap and one page of each kind of address.
  const listed = await sitemap(origin);
  const wrong = (await Promise.all(listed.map(plain))).filter((one) => one.status !== 200 && !challenged(one));
  if (wrong.length) say('RED', `sitemap | ${wrong.length} of ${listed.length} looked at: ${wrong.slice(0, 3).map((one) => `${path(one.url)} answers ${one.status || one.error}${one.to ? ` to ${path(one.to)}` : ''}`).join('; ')}`);
  else if (listed.length) say('ok', `sitemap | ${listed.length} looked at, all answer themselves`);
  // One more page in the language of the home page and one in another: the first has no prefix on many sites, and there a reader's language does its harm.
  const home = named(await plain(url)).lang;
  const inside = listed.filter((one) => new URL(one).pathname !== '/' && !wrong.some((bad) => bad.url === one));
  const speaks = await Promise.all(inside.map(async (one) => named(await plain(one)).lang === home));
  for (const page of new Set([inside[speaks.indexOf(true)], inside[speaks.indexOf(false)]])) if (page) await look(page, false);
}
process.exit(red ? 1 : 0);
