import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  CARD_VIEW,
  CORNER_INDEX,
  CORNER_INDEX_H,
  PIP_LAYOUT,
  SUIT_GLYPH,
  cardBack,
  cardFace,
  cardLabel,
  pileAriaLabel,
} from '../core/cards.js';
import { RANKS, SUITS } from '../core/rules.js';
import { card } from './helpers.js';

// Pip nodes are exactly `<text x="N" y="N">`; corner and court texts carry
// extra attributes, so they are not counted.
const countPips = (svg) => (svg.match(/<text x="[0-9.]+" y="[0-9.]+">/g) || []).length;

test('every rank 2-10 has the right number of pip centres', () => {
  for (let n = 2; n <= 10; n += 1) {
    assert.equal(PIP_LAYOUT[n].length, n, `rank ${n}`);
  }
});

test('pip centres stay inside the safe area of the card', () => {
  for (const [rank, coords] of Object.entries(PIP_LAYOUT)) {
    for (const [x, y] of coords) {
      assert.ok(x >= 20 && x <= 80, `rank ${rank} x=${x}`);
      assert.ok(y >= 34 && y <= 112, `rank ${rank} y=${y} must clear the corner marker`);
    }
  }
});

test('pip layouts use the card height instead of a central square', () => {
  for (const [rank, coords] of Object.entries(PIP_LAYOUT)) {
    const ys = coords.map(([, y]) => y);
    assert.ok(Math.min(...ys) <= 40, `rank ${rank}: top pip at ${Math.min(...ys)}`);
    assert.ok(Math.max(...ys) >= 104, `rank ${rank}: bottom pip at ${Math.max(...ys)}`);
  }
});

test('the corner index height matches the rendered markup', () => {
  // The layout fan is sized from CORNER_INDEX_H, so it has to describe the same
  // text nodes the face draws: rank at rankY, suit at suitY, both in-card.
  const svg = cardFace(card('hearts', 'K'));
  assert.ok(svg.includes(`y="${CORNER_INDEX.rankY}" font-size="${CORNER_INDEX.rankSize}"`));
  assert.ok(svg.includes(`y="${CORNER_INDEX.suitY}" font-size="${CORNER_INDEX.suitSize}"`));
  const bottom = CORNER_INDEX.suitY + CORNER_INDEX.suitSize * 0.26;
  assert.ok(bottom < CARD_VIEW.h, 'the suit glyph stays on the face');
  assert.ok(Math.abs(CORNER_INDEX_H - (bottom + 1) / CARD_VIEW.h) < 1e-9);
  assert.ok(CORNER_INDEX_H > 0.2 && CORNER_INDEX_H < 0.25, `index is ${CORNER_INDEX_H}`);
});

test('a face renders the rank and suit in both corners', () => {
  for (const suit of SUITS) {
    const svg = cardFace(card(suit, 'Q'));
    assert.ok(svg.includes('>Q<'));
    assert.ok(svg.includes(SUIT_GLYPH[suit]));
    // Two corner groups (one rotated) plus the court block.
    assert.ok(svg.includes('rotate(180)'));
  }
});

test('number cards draw exactly the rank count of pips', () => {
  for (let n = 2; n <= 10; n += 1) {
    const svg = cardFace(card('hearts', String(n)));
    // Pip text nodes have a leading space before the closing bracket.
    assert.equal(countPips(svg), n, `rank ${n}`);
  }
});

test('face cards and aces use their large centre layout', () => {
  for (const rank of ['J', 'Q', 'K']) {
    const svg = cardFace(card('spades', rank));
    assert.ok(svg.includes('font-size="40"'));
    assert.ok(!svg.includes('stroke-opacity="0.18"'), 'the old court outline box is gone');
  }
  assert.ok(cardFace(card('hearts', 'A')).includes('font-size="52"'));
});

test('red suits are red, black suits are black', () => {
  assert.ok(cardFace(card('diamonds', '5')).includes('#c8102e'));
  assert.ok(cardFace(card('clubs', '5')).includes('#1b1b1b'));
});

test('every card id in a deck produces unique, non-empty markup', () => {
  const seen = new Map();
  for (const suit of SUITS) {
    for (const rank of RANKS) {
      const svg = cardFace(card(suit, rank));
      assert.ok(svg.startsWith('<svg viewBox="0 0 100 140"'));
      assert.equal(seen.get(svg), undefined, `duplicate face for ${suit}-${rank}`);
      seen.set(svg, `${suit}-${rank}`);
    }
  }
  assert.equal(seen.size, 52);
});

test('card backs are deterministic', () => {
  assert.equal(cardBack(), cardBack());
  assert.ok(cardBack().includes('<pattern'));
});

test('card labels are human readable', () => {
  assert.equal(cardLabel(card('hearts', 'A')), 'Ace of hearts');
  assert.equal(cardLabel(card('spades', 'Q')), 'Queen of spades');
  assert.equal(cardLabel(card('clubs', '10')), '10 of clubs');
});

test('pile labels describe contents and emptiness', () => {
  assert.equal(pileAriaLabel({ type: 'freecell', index: 0 }, 0, null), 'Free cell 1, empty');
  assert.equal(
    pileAriaLabel({ type: 'tableau', index: 2 }, 2, card('clubs', '9')),
    'Column 3, 2 cards, top 9 of clubs',
  );
  assert.match(pileAriaLabel({ type: 'foundation', index: 0 }, 1, card('hearts', 'A')), /hearts/);
});
