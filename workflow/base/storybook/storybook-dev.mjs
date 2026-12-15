/** One owned Storybook child. Poll only its config tree; ordinary stories keep HMR. */
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
import { appRequire, configStamp } from './check-static-dirs.mjs';

const scriptDir = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
function option(names, fallback) {
  let result = fallback;
  for (let i = 0; i < args.length; i++) for (const name of names) {
    if (args[i] === name) result = args[i + 1];
    else if (args[i].startsWith(name + '=')) result = args[i].slice(name.length + 1);
  }
  return result;
}
const port = Number(option(['--port', '-p'], '6017'));
if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error('Invalid Storybook port');
const configDir = resolve(option(['--config-dir', '-c'], '.storybook'));
const origin = 'http://127.0.0.1:' + port;
const manifest = appRequire().resolve('storybook/package.json');
const bin = JSON.parse(readFileSync(manifest, 'utf8')).bin;
const cli = join(dirname(manifest), typeof bin === 'string' ? bin : bin.storybook);
// One fixed local origin: http://127.0.0.1:<port>. Never localhost or *.localhost (a MapKit token is valid for one
// exact origin); a busy port is an error (--exact-port), never a move to another project's port.
const cliArgs = [
  'dev',
  ...(option(['--host'], null) ? [] : ['--host', '127.0.0.1']),
  ...(option(['--port', '-p'], null) ? [] : ['--port', String(port)]),
  '--no-open',
  '--exact-port',
  ...args,
];

let closing = false;
let child;
let probe;
let probeFailure;
let generation = 0;
let startedAt;
let exitCode;
const terminate = (process, signal = 'SIGTERM') => {
  if (!process?.pid || process.exitCode !== null || process.signalCode !== null) return;
  try { if (globalThis.process.platform !== 'win32') globalThis.process.kill(-process.pid, signal); else process.kill(signal); }
  catch (error) { if (error.code !== 'ESRCH') throw error; }
};
function runChild(command, argv) {
  const proc = spawn(command, argv, { stdio: 'inherit', detached: process.platform !== 'win32' });
  const done = new Promise(resolve => {
    proc.once('exit', (code, signal) => resolve(code ?? (signal ? 1 : 0)));
    proc.once('error', error => { console.error(error.message); resolve(1); });
  });
  return { proc, done };
}
async function stop(entry) {
  if (!entry) return;
  terminate(entry.proc);
  const graceful = await Promise.race([entry.done.then(() => true), delay(5000, false, { ref: false })]);
  if (!graceful) { terminate(entry.proc, 'SIGKILL'); await entry.done; }
}
async function ensurePortFree() {
  const server = createServer();
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, '127.0.0.1', () => server.close(resolve));
  });
}
function start() {
  generation++;
  startedAt = new Date().toISOString();
  probeFailure = null;
  exitCode = null;
  const current = generation;
  child = runChild(process.execPath, [cli, ...cliArgs]);
  child.done.then(code => { if (current === generation) exitCode = code; });
  console.log('Storybook supervisor: started generation ' + current + ' at ' + startedAt + ' (PID ' + child.proc.pid + ')');
  // Do not let a stalled startup probe block config watching.
  void (async () => {
    const deadline = Date.now() + 120_000;
    while (!closing && current === generation && exitCode === null && Date.now() < deadline) {
      try {
        const response = await fetch(origin + '/index.json', { redirect: 'manual', signal: AbortSignal.timeout(2000) });
        if (response.status === 200 && (await response.json()).entries) {
          if (closing || current !== generation) return;
          probe = runChild(process.execPath, [join(scriptDir, 'check-static-dirs.mjs'), '--url', origin, '--config-dir', configDir, '--started-at', startedAt]);
          const code = await probe.done;
          if (current === generation && code !== 0) probeFailure = 'startup staticDirs probe failed';
          return;
        }
        await response.body?.cancel();
      } catch { /* Not ready yet. */ }
      await delay(500);
    }
    if (!closing && current === generation && exitCode === null) probeFailure = 'startup index did not become ready';
  })();
}
for (const signal of ['SIGTERM', 'SIGINT']) process.once(signal, () => { closing = true; });

try {
  await ensurePortFree();
  let active = (await configStamp(configDir)).key;
  let pending = null;
  start();
  while (!closing) {
    await delay(500);
    let stamp;
    try { stamp = (await configStamp(configDir)).key; }
    catch (error) { if (error.code === 'ENOENT') { pending = null; continue; } throw error; }
    // Require two consecutive equal snapshots to coalesce a checkout/edit.
    if (stamp !== active) {
      if (stamp !== pending) { pending = stamp; continue; }
      console.log('Storybook supervisor: configuration changed; restarting on port ' + port);
      generation++; // Invalidate the old readiness/probe callback first.
      await stop(probe); probe = undefined;
      await stop(child); child = undefined;
      if (closing) break;
      await ensurePortFree();
      active = stamp; pending = null; start();
      continue;
    }
    pending = null;
    if (probeFailure) throw Error(probeFailure + '; fix the mapping and restart, or run check-static-dirs.mjs for details');
    if (exitCode !== null) { process.exitCode = exitCode; break; }
  }
} catch (error) {
  console.error('Storybook supervisor: ' + error.message);
  process.exitCode = 1;
} finally {
  closing = true;
  generation++;
  await stop(probe);
  await stop(child);
}
