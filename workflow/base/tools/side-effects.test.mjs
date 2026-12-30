import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { look } from './side-effects.mjs';

const TOOLS = dirname(fileURLToPath(import.meta.url));

function workspace(files) {
  const root = mkdtempSync(join(tmpdir(), 'side-effects-'));
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), typeof text === 'string' ? text : JSON.stringify(text));
  }
  return root;
}

test('names the package that says nothing and the one that forgets its styles', () => {
  const root = workspace({
    'packages/silent/package.json': { name: 'silent', exports: './index.ts' },
    'packages/bare/package.json': { name: 'bare', exports: './index.ts', sideEffects: false },
    'packages/bare/src/styles/index.css': 'a{}',
    'packages/right/package.json': { name: 'right', exports: './index.ts', sideEffects: ['**/*.css'] },
    'packages/right/src/index.css': 'a{}',
    'packages/pure/package.json': { name: 'pure', main: 'index.js', sideEffects: false },
    'packages/loud/package.json': { name: 'loud', main: 'index.js', sideEffects: true },
    'packages/right/node_modules/other/package.json': { name: 'other', main: 'index.js' },
    'apps/site/package.json': { name: 'site' },
  });
  try {
    const { checked, found } = look(root);
    assert.equal(checked, 5);
    assert.deepEqual(found.sort(), [
      'bare (packages/bare): has stylesheets that "sideEffects" does not name',
      'silent (packages/silent): no "sideEffects"',
    ]);
  } finally {
    rmSync(root, { recursive: true });
  }
});

test('called through a link it still looks, and having seen nothing is no success', () => {
  const root = workspace({ 'packages/silent/package.json': { name: 'silent', exports: './index.ts' }, 'empty/readme.md': '' });
  try {
    symlinkSync(TOOLS, join(root, 'tools'));
    const run = (folder) => spawnSync(process.execPath, [join(root, 'tools', 'side-effects.mjs'), join(root, folder)], { encoding: 'utf8' });
    const bad = run('packages');
    assert.equal(bad.status, 1);
    assert.match(bad.stdout, /silent.*no "sideEffects"/);
    assert.match(bad.stdout, /1 packages, 1 to mend/);
    const nothing = run('empty');
    assert.equal(nothing.status, 2);
    assert.match(nothing.stderr, /no package/);
  } finally {
    rmSync(root, { recursive: true });
  }
});
