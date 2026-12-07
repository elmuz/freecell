import assert from 'node:assert/strict';
import { test } from 'node:test';

import { CORNER_INDEX_H } from '../core/cards.js';
import { MIN_CARD_W, computeLayout, fanOffsets } from '../core/layout.js';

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

test('the board fits inside every common viewport after a fresh deal', () => {
  for (const [vw, vh] of VIEWPORTS) {
    const l = computeLayout({ vw, vh, columnLengths: LENGTHS });
    assert.ok(l.cardW >= MIN_CARD_W, `${vw}x${vh}: card ${l.cardW}`);
    assert.ok(l.boardW <= vw - 2 * l.pad + 1, `${vw}x${vh}: board ${l.boardW} > ${vw}`);
    assert.ok(l.boardH <= vh + 1, `${vw}x${vh}: board ${l.boardH} > ${vh}`);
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

test('card size is a property of the viewport, not of the tallest column', () => {
  // Regression: every new card in a column made the whole table smaller, so
  // cards visibly shrank after a move. Geometry must not depend on fan height.
  for (const [vw, vh] of [...VIEWPORTS, ...BOARD_VIEWPORTS]) {
    const baseline = computeLayout({ vw, vh, columnLengths: LENGTHS });
    for (const maxN of [8, 10, 13, 20, 30]) {
      const grown = computeLayout({ vw, vh, columnLengths: [maxN, 7, 5, 4, 4, 4, 4, 4] });
      assert.equal(grown.cardW, baseline.cardW, `${vw}x${vh}, maxN ${maxN}: card width changed`);
      assert.equal(grown.cardH, baseline.cardH, `${vw}x${vh}, maxN ${maxN}: card height changed`);
      assert.equal(grown.gap, baseline.gap, `${vw}x${vh}, maxN ${maxN}: column gap changed`);
      assert.equal(grown.tableauY, baseline.tableauY, `${vw}x${vh}, maxN ${maxN}: tableau moved`);
      assert.equal(grown.strip, baseline.strip, `${vw}x${vh}, maxN ${maxN}: full fan pitch changed`);
    }
  }
});

test('a growing column compresses the buried gaps before the visible ones', () => {
  const l = computeLayout({ vw: 1440, vh: 900, columnLengths: [9, 7, 5, 4, 4, 4, 4, 4] });
  const offsets = l.offsets[0];
  const gaps = offsets.slice(1).map((y, i) => y - offsets[i]);
  assert.ok(gaps.length >= 7);
  for (let i = 1; i < gaps.length; i += 1) {
    assert.ok(gaps[i] >= gaps[i - 1], `gap ${i} (${gaps[i]}) is tighter than gap ${i - 1} (${gaps[i - 1]})`);
  }
  assert.ok(gaps[0] < l.strip, 'the first (buried) gap must compress');
  assert.equal(gaps[gaps.length - 1], l.strip, 'the last (visible) gap keeps full spacing');
  assert.ok(l.boardH <= 900, 'a nine-card column should still fit');
});

test('past the minimum fan the board grows and scrolls instead of shrinking cards', () => {
  // A short, wide window is where a real column can outgrow the board. Tiny
  // phone cards have enough height that even a very long fan fits.
  for (const [vw, vh] of BOARD_VIEWPORTS) {
    const normal = computeLayout({ vw, vh, columnLengths: LENGTHS });
    const long = computeLayout({ vw, vh, columnLengths: [30, 7, 5, 4, 4, 4, 4, 4] });
    assert.equal(long.cardW, normal.cardW, `${vw}x${vh}: card width changed`);
    assert.equal(long.cardH, normal.cardH, `${vw}x${vh}: card height changed`);
    assert.ok(long.boardH > vh, `${vw}x${vh}: board ${long.boardH} should overflow ${vh}`);
    const gaps = long.offsets[0].slice(1).map((y, i) => y - long.offsets[0][i]);
    const need = long.cardH * CORNER_INDEX_H;
    assert.ok(Math.min(...gaps) >= need - 1, `${vw}x${vh}: fan ${Math.min(...gaps)} < ${need}`);
  }
});

test('the fan offsets stop at the minimum rather than going negative', () => {
  const offsets = fanOffsets(12, 20, 8, 0);
  const gaps = offsets.slice(1).map((y, i) => y - offsets[i]);
  assert.ok(gaps.every((gap) => gap === 8));
  assert.equal(offsets[offsets.length - 1], 11 * 8);
  assert.deepEqual(fanOffsets(1, 20, 8, 400), [0]);
  assert.deepEqual(fanOffsets(0, 20, 8, 400), [0]);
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

test('the full fan pitch is bounded so covered cards still show their corner', () => {
  const l = computeLayout({ vw: 1440, vh: 900, columnLengths: LENGTHS });
  assert.ok(l.strip <= Math.round(l.cardH * 0.3) + 1, 'strip must not exceed 30% of the card');
  assert.ok(l.strip >= l.stripMin, 'strip must clear the corner-index minimum');
});

test('a covered card always exposes its whole corner index (rank *and* suit)', () => {
  // Regression: cards were sized from the viewport width alone and the fan was
  // squeezed to 10% of the card height, so on a wide, short window the rank
  // was clipped and the suit was invisible. The fan now has to clear
  // CORNER_INDEX_H of the card, which is ~22%.
  for (const [vw, vh] of BOARD_VIEWPORTS) {
    for (const lengths of [LENGTHS, [12, 7, 5, 4, 4, 4, 4, 4]]) {
      const l = computeLayout({ vw, vh, columnLengths: lengths });
      const need = l.cardH * CORNER_INDEX_H;
      const gaps = l.offsets.flatMap((offsets) => offsets.slice(1).map((y, i) => y - offsets[i]));
      assert.ok(
        Math.min(...gaps) >= need - 1,
        `${vw}x${vh}: fan ${Math.min(...gaps)}/${l.cardH} < ${(100 * need / l.cardH).toFixed(1)}%`,
      );
    }
  }
});
