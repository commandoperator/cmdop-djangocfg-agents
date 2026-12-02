/** Verify the configured static mappings against a running Storybook origin. */
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { readdir, stat } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { basename, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';
import { parseArgs } from 'node:util';

export function appRequire(cwd = process.cwd()) {
  return createRequire(join(cwd, 'package.json'));
}

export async function loadStaticDirs(configDir, cwd = process.cwd()) {
  // Use the same TypeScript/ESM configuration loader as Storybook, not a regex
  // or a second manually maintained list. Resolve from the consuming app.
  const { loadMainConfig } = await import(pathToFileURL(appRequire(cwd).resolve('storybook/internal/common')).href);
  const config = await loadMainConfig({ configDir: resolve(cwd, configDir), cwd, skipCache: true });
  return config.staticDirs ?? [];
}

async function sample(directory) {
  const entries = (await readdir(directory, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name));
  for (const entry of entries) {
    if (entry.name.startsWith('.') || entry.name === 'node_modules') continue;
    const path = join(directory, entry.name);
    if (entry.isFile() && !['index.html', 'iframe.html'].includes(entry.name)) return path;
    if (entry.isDirectory()) {
      const child = await sample(path);
      if (child) return child;
    }
  }
  return null;
}

export async function mappingSample(entry, configDir) {
  let from, to;
  if (typeof entry === 'string') {
    // Storybook accepts a directory string and the historical from:to syntax.
    const colon = entry.lastIndexOf(':');
    [from, to] = colon < 0 || /^[A-Za-z]:[\\/]/.test(entry) && colon === 1
      ? [entry, ''] : [entry.slice(0, colon), entry.slice(colon + 1)];
  } else ({ from, to } = entry);
  if (typeof from !== 'string' || !from || typeof (to ?? '') !== 'string') throw Error('Invalid staticDirs entry');
  const source = resolve(configDir, from);
  const info = await stat(source);
  if (!info.isDirectory() && !info.isFile()) throw Error('Not a static file or directory: ' + from);
  const file = info.isFile() ? source : await sample(source);
  if (!file) throw Error('No probeable file in ' + from);
  const endpoint = to || (info.isFile() ? basename(source) : '/');
  const segments = endpoint.split('/').filter(Boolean);
  if (segments.some(s => s === '.' || s === '..')) throw Error('Invalid static endpoint: ' + endpoint);
  if (info.isDirectory()) segments.push(...relative(source, file).split(sep));
  return { from, file, path: '/' + segments.map(encodeURIComponent).join('/') };
}

async function digest(stream) {
  const hash = createHash('sha256');
  let bytes = 0;
  for await (const chunk of stream) { bytes += chunk.length; hash.update(chunk); }
  return { bytes, sha: hash.digest('hex') };
}

export async function checkStaticDirs(entries, configDir, origin, log = console.log) {
  let failures = 0;
  for (const entry of entries) {
    const label = typeof entry === 'string' ? entry : entry.from;
    try {
      const item = await mappingSample(entry, configDir);
      const response = await fetch(new URL(item.path, origin), { redirect: 'manual', cache: 'no-store', signal: AbortSignal.timeout(10_000) });
      if (response.status !== 200) {
        await response.body?.cancel();
        throw Error(item.path + ' HTTP ' + response.status);
      }
      const expected = await digest(createReadStream(item.file));
      const actual = await digest(response.body);
      if (expected.bytes !== actual.bytes || expected.sha !== actual.sha) throw Error(item.path + ' HTTP 200, wrong bytes (stale mapping or fallback)');
      log('staticDirs PASS ' + item.path + ' (HTTP 200, ' + actual.bytes + ' bytes)');
    } catch (error) {
      failures++;
      log('staticDirs FAIL ' + label + ': ' + error.message);
    }
  }
  log('staticDirs: ' + (entries.length - failures) + '/' + entries.length + ' mapped sources verified');
  return failures === 0;
}

export async function configStamp(configDir) {
  const files = [];
  async function visit(dir) {
    for (const entry of (await readdir(dir, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name))) {
      if (['node_modules', '.git'].includes(entry.name)) continue;
      const path = join(dir, entry.name);
      if (entry.isDirectory()) await visit(path);
      else if (entry.isFile()) {
        const info = await stat(path);
        files.push([relative(configDir, path), info.mtimeMs, info.size, info.ctimeMs, info.ino]);
      }
    }
  }
  await visit(configDir);
  return { key: JSON.stringify(files), newest: Math.max(0, ...files.map(row => row[1])) };
}

export async function main(argv = process.argv.slice(2)) {
  const { values } = parseArgs({ args: argv, options: {
    url: { type: 'string', default: 'http://127.0.0.1:6017' },
    'config-dir': { type: 'string', default: '.storybook' },
    container: { type: 'string' },
    'started-at': { type: 'string' },
  } });
  const origin = new URL(values.url);
  if (!['http:', 'https:'].includes(origin.protocol) || origin.username || origin.password || origin.search || origin.hash || origin.pathname !== '/') throw Error('Use a Storybook origin without credentials, path or query');
  const configDir = resolve(values['config-dir']);
  const stamp = await configStamp(configDir);
  let stale = false;
  let started = values['started-at'];
  if (values.container) {
    const containerStart = execFileSync('docker', ['inspect', '--type', 'container', '--format', '{{.State.StartedAt}}', '--', values.container], { encoding: 'utf8', timeout: 5000 }).trim();
    if (!Number.isFinite(Date.parse(containerStart))) throw Error('Cannot read container start');
    if (stamp.newest > Date.parse(containerStart)) {
      console.warn('Storybook configuration is newer than container start: ' + values.container + '. Restart the container or verify the supervised child start.');
    }
    started ??= containerStart;
  }
  if (started) {
    const time = Date.parse(started);
    if (!Number.isFinite(time)) throw Error('Invalid Storybook start time');
    stale = stamp.newest > time;
    if (stale) console.error('staticDirs FAIL: .storybook configuration changed after server start; restart Storybook' + (values.container ? ' in ' + values.container : ''));
  }
  const entries = await loadStaticDirs(configDir);
  if (!Array.isArray(entries)) throw Error('staticDirs must be an array');
  const ok = await checkStaticDirs(entries, configDir, origin);
  return ok && !stale ? 0 : 1;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { process.exitCode = await main(); } catch (error) { console.error('staticDirs FAIL: ' + error.message); process.exitCode = 1; }
}
