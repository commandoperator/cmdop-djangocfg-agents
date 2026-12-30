import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import test from 'node:test';

import { problems } from './side-effects.mjs';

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
    assert.deepEqual(problems(root).sort(), [
      'bare (packages/bare): has stylesheets that "sideEffects" does not name',
      'silent (packages/silent): no "sideEffects"',
    ]);
  } finally {
    rmSync(root, { recursive: true });
  }
});
