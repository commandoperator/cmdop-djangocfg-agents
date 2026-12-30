import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { compare, parse, STYLES } from './same-look.mjs';

const element = (changed = {}, box = [100, 20]) => ({ style: STYLES.map((name) => changed[name] ?? 'as before'), box });

test('the same page is the same', () => {
  const page = { 'P.lead': [element(), element()] };
  assert.deepEqual(compare(page, page), { differ: {}, size: [], gone: [], same: 1 });
});

test('a difference in the second element of a kind is seen', () => {
  const { differ, same } = compare({ 'P.lead': [element(), element()] }, { 'P.lead': [element(), element({ color: 'red' })] });
  assert.deepEqual(differ, { 'P.lead': ['color: as before => red'] });
  assert.equal(same, 0);
});

test('a box alone is told apart from a style, and one pixel is nothing', () => {
  const live = { 'P.lead': [element()], 'H1.title': [element()] };
  assert.deepEqual(compare(live, { 'P.lead': [element({}, [100, 60])], 'H1.title': [element({}, [100.6, 20])] }), { differ: {}, size: ['P.lead'], gone: [], same: 1 });
});

test('an element that is gone is named', () => {
  assert.deepEqual(compare({ 'P.lead': [element()] }, {}).gone, ['P.lead']);
});

test('foreign parts are left out, and more of them on request', () => {
  const { rest, skip } = parse(['root', 'http://new', '--skip', '.their-widget *', 'http://live', '/']);
  assert.deepEqual(rest, ['root', 'http://new', 'http://live', '/']);
  assert.match(skip, /\.mk-map-view \*/);
  assert.match(skip, /, \.their-widget \*$/);
});

test('called through a link it still runs', () => {
  const root = mkdtempSync(join(tmpdir(), 'same-look-'));
  try {
    symlinkSync(dirname(fileURLToPath(import.meta.url)), join(root, 'tools'));
    const { status, stderr } = spawnSync(process.execPath, [join(root, 'tools', 'same-look.mjs')], { encoding: 'utf8' });
    assert.equal(status, 2);
    assert.match(stderr, /<new build> <live site>/);
  } finally {
    rmSync(root, { recursive: true });
  }
});
