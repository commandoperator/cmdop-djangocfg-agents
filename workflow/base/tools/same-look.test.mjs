import assert from 'node:assert/strict';
import test from 'node:test';

import { compare, STYLES } from './same-look.mjs';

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
