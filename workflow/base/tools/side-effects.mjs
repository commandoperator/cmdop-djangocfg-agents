#!/usr/bin/env node
/**
 * Every package of the workspace says which of its files do something merely by being imported: side-effects.mjs [frontend folder]
 *
 * Without `sideEffects` in its package.json a bundler has to keep all that a package's index.ts names, on every page that imports one thing from it.
 * Checked are the packages that others import (`exports`, `main` or `module`), not apps. Exit code 1 names those that say nothing, and those that say
 * `false` or give a list without their stylesheets although they have some: a sheet that is not named disappears from the page, silently.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const SKIP = new Set(['node_modules', 'dist', '.next', '.git', '.turbo', 'coverage']);

function* packages(folder, depth = 4) {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    if (!entry.isDirectory() || SKIP.has(entry.name)) continue;
    const at = join(folder, entry.name);
    if (existsSync(join(at, 'package.json'))) yield at;
    if (depth > 1) yield* packages(at, depth - 1);
  }
}

function hasStylesheet(folder) {
  return readdirSync(folder, { withFileTypes: true }).some((entry) => {
    if (SKIP.has(entry.name)) return false;
    return entry.isDirectory() ? hasStylesheet(join(folder, entry.name)) : /\.(css|scss)$/.test(entry.name);
  });
}

export function problems(root) {
  const found = [];
  for (const folder of packages(root)) {
    const said = JSON.parse(readFileSync(join(folder, 'package.json'), 'utf8'));
    if (!said.exports && !said.main && !said.module) continue;
    const name = `${said.name ?? 'a package without a name'} (${relative(root, folder)})`;
    if (said.sideEffects === undefined) found.push(`${name}: no "sideEffects"`);
    else if (said.sideEffects !== true && hasStylesheet(folder) && !(Array.isArray(said.sideEffects) && said.sideEffects.some((file) => /css/.test(file)))) {
      found.push(`${name}: has stylesheets that "sideEffects" does not name`);
    }
  }
  return found;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const found = problems(resolve(process.argv[2] ?? '.'));
  found.forEach((line) => console.log(line));
  console.log(found.length ? `side-effects: ${found.length} to mend, usually with "sideEffects": ["**/*.css"]` : 'side-effects: every package says it');
  process.exitCode = found.length ? 1 : 0;
}
