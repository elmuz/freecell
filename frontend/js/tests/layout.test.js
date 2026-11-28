import assert from 'node:assert/strict';
import { test } from 'node:test';

import { CORNER_INDEX_H } from '../core/cards.js';
import { MIN_CARD_W, computeLayout } from '../core/layout.js';

const VIEWPORTS = [
  [1280, 720],
  [1440, 900],
  [1920, 1080],
  [2560, 1440],
  [390, 844],
  [900, 600],
];

// Board area (viewport minus browser chrome) of real windows that used to
// collapse the fan: wide and short, or with a tall column on screen.
const BOARD_VIEWPORTS = [
  [1024, 500],
  [1280, 620],
  [1366, 568],
  [1440, 700],
  [1600, 600],
  [1920, 880],
  [1920, 600],
  [2560, 1240],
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

test('the top row spans the tableau grid', () => {
  for (const [vw, vh] of [...VIEWPORTS, ...BOARD_VIEWPORTS]) {
    const l = computeLayout({ vw, vh, columnLengths: LENGTHS });
    const top = [...l.piles.freecell, ...l.piles.foundation];
    const left = Math.min(...top.map((p) => p.x));
    const right = Math.max(...top.map((p) => p.x)) + l.cardW;
    assert.equal(left, l.piles.tableau[0].x, `${vw}x${vh}: left edge`);
    assert.equal(right, l.piles.tableau[7].x + l.cardW, `${vw}x${vh}: right edge`);
    assert.equal(l.piles.freecell[0].y, l.pad);
    assert.ok(l.piles.tableau[0].y > l.piles.freecell[0].y + l.cardH);
  }
});

test('the free cells and the foundations read as two groups', () => {
  for (const [vw, vh] of [...VIEWPORTS, ...BOARD_VIEWPORTS]) {
    const l = computeLayout({ vw, vh, columnLengths: LENGTHS });
    const label = `${vw}x${vh}`;
    const fc = l.piles.freecell;
    const fo = l.piles.foundation;
    const intra = fc[1].x - (fc[0].x + l.cardW);
    assert.equal(fo[1].x - (fo[0].x + l.cardW), intra, `${label}: groups use the same inner gap`);
    const between = fo[0].x - (fc[3].x + l.cardW);
    assert.ok(intra >= 3, `${label}: inner gap ${intra}`);
    assert.ok(between >= intra * 3, `${label}: group gap ${between} vs inner ${intra}`);
    assert.ok(between < l.groupGap + l.gap, `${label}: group gap stays sane (${between})`);
  }
});

test('the strip is bounded so covered cards still show their corner', () => {
  const l = computeLayout({ vw: 1440, vh: 900, columnLengths: [12, 7, 5, 4, 4, 4, 4, 4] });
  assert.ok(l.strip <= Math.round(l.cardH * 0.3) + 1, 'strip must not exceed 30% of the card');
  assert.ok(l.strip >= Math.round(l.cardH * 0.1) - 1, 'strip must stay readable');
});

test('a covered card always exposes its whole corner index (rank *and* suit)', () => {
  // Regression: cards were sized from the viewport width alone and the fan was
  // squeezed to 10% of the card height, so on a wide, short window the rank
  // was clipped and the suit was invisible. The fan now has to clear
  // CORNER_INDEX_H of the card, which is ~22%.
  const lengths = [7, 7, 7, 7, 6, 6, 6, 6];
  for (const [vw, vh] of BOARD_VIEWPORTS) {
    const l = computeLayout({ vw, vh, columnLengths: lengths });
    const need = l.cardH * CORNER_INDEX_H;
    assert.ok(
      l.strip >= need - 1,
      `${vw}x${vh}: strip ${l.strip}/${l.cardH} = ${(100 * l.strip / l.cardH).toFixed(1)}% < ${(100 * CORNER_INDEX_H).toFixed(1)}%`,
    );
  }
});

test('the corner index wins over card size as columns grow', () => {
  // More cards in the tallest column means a tighter fan; the card must shrink
  // instead of hiding the index. Legibility is not negotiable.
  let previous = Infinity;
  for (const maxN of [7, 8, 10, 13, 20]) {
    const l = computeLayout({ vw: 1440, vh: 700, columnLengths: [maxN, 7, 5, 4, 4, 4, 4, 4] });
    assert.ok(l.strip >= l.cardH * CORNER_INDEX_H - 1, `maxN ${maxN}: strip ${l.strip}/${l.cardH}`);
    assert.ok(l.cardW <= previous, `maxN ${maxN}: card grew from ${previous} to ${l.cardW}`);
    const bottom = l.tableauY + l.cardH + (maxN - 1) * l.strip;
    assert.ok(bottom <= 700, `maxN ${maxN}: column ends at ${bottom}`);
    previous = l.cardW;
  }
});
