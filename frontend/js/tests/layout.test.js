import assert from 'node:assert/strict';
import { test } from 'node:test';

import { MIN_CARD_W, computeLayout } from '../core/layout.js';

const VIEWPORTS = [
  [1280, 720],
  [1440, 900],
  [1920, 1080],
  [2560, 1440],
  [390, 844],
  [900, 600],
];

const LENGTHS = [7, 7, 7, 7, 6, 6, 6, 6];

test('the board fits inside every common viewport', () => {
  for (const [vw, vh] of VIEWPORTS) {
    const l = computeLayout({ vw, vh, columnLengths: LENGTHS });
    assert.ok(l.cardW >= MIN_CARD_W, `${vw}x${vh}: card ${l.cardW}`);
    assert.ok(l.boardW <= vw - 2 * l.pad + 1, `${vw}x${vh}: board ${l.boardW} > ${vw}`);
    const lastBottom = l.tableauY + l.cardH + (Math.max(...LENGTHS) - 1) * l.strip;
    assert.ok(lastBottom <= vh, `${vw}x${vh}: cards end at ${lastBottom} > ${vh}`);
    assert.ok(l.cardH > l.cardW, 'cards are portrait');
  }
});

test('columns never overlap: the gap is always positive', () => {
  for (const [vw, vh] of VIEWPORTS) {
    const l = computeLayout({ vw, vh, columnLengths: LENGTHS });
    assert.ok(l.gap >= 5, `${vw}x${vh}: gap ${l.gap}`);
    const xs = l.piles.tableau.map((p) => p.x);
    for (let i = 1; i < xs.length; i += 1) {
      assert.ok(xs[i] >= xs[i - 1] + l.cardW + 4, `${vw}x${vh}: columns ${i - 1}/${i} overlap`);
    }
  }
});

test('a very long column still fits on screen', () => {
  for (const [vw, vh] of VIEWPORTS) {
    const lengths = [20, 7, 5, 4, 4, 4, 4, 4];
    const l = computeLayout({ vw, vh, columnLengths: lengths });
    const lastBottom = l.tableauY + l.cardH + 19 * l.strip;
    assert.ok(lastBottom <= vh + 1, `${vw}x${vh}: long column ends at ${lastBottom} > ${vh}`);
    assert.ok(l.strip >= 5, `strip collapsed to ${l.strip}`);
  }
});

test('the layout is deterministic', () => {
  const a = computeLayout({ vw: 1440, vh: 900, columnLengths: LENGTHS });
  const b = computeLayout({ vw: 1440, vh: 900, columnLengths: LENGTHS });
  assert.deepEqual(a, b);
});

test('cards grow with the viewport up to the cap', () => {
  const small = computeLayout({ vw: 1280, vh: 720, columnLengths: LENGTHS });
  const large = computeLayout({ vw: 2560, vh: 1440, columnLengths: LENGTHS });
  assert.ok(large.cardW > small.cardW);
  assert.ok(large.cardW <= 170);
});

test('the top row is aligned with the tableau grid', () => {
  const l = computeLayout({ vw: 1440, vh: 900, columnLengths: LENGTHS });
  assert.equal(l.piles.freecell[0].x, l.piles.tableau[0].x);
  assert.equal(l.piles.foundation[0].x, l.piles.tableau[4].x);
  assert.equal(l.piles.freecell[0].y, l.pad);
  assert.ok(l.piles.tableau[0].y > l.piles.freecell[0].y + l.cardH);
});

test('the strip is bounded so covered cards still show their corner', () => {
  const l = computeLayout({ vw: 1440, vh: 900, columnLengths: [12, 7, 5, 4, 4, 4, 4, 4] });
  assert.ok(l.strip <= Math.round(l.cardH * 0.3) + 1, 'strip must not exceed 30% of the card');
  assert.ok(l.strip >= Math.round(l.cardH * 0.1) - 1, 'strip must stay readable');
});
