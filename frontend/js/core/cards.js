/**
 * Scalable playing-card faces as inline SVG.
 *
 * The old UI hardcoded pixel sizes for every rank, suit and pip, so the card
 * could not scale. One `viewBox="0 0 100 140"` fixes that: the face is vector
 * and stays crisp from a 44 px phone card to a 200 px desktop card.
 */

export const SUIT_GLYPH = {
  hearts: '\u2665',
  diamonds: '\u2666',
  clubs: '\u2663',
  spades: '\u2660',
};

export const SUIT_NAME = {
  hearts: 'hearts',
  diamonds: 'diamonds',
  clubs: 'clubs',
  spades: 'spades',
};

/** The card face grid, in user units. The board layout works in the same grid. */
export const CARD_VIEW = { w: 100, h: 140 };

/**
 * Corner index geometry, in card units.
 *
 * The tableau fan in `core/layout.js` must expose this much of a covered card,
 * otherwise the rank is cut in half and the suit is hidden, which makes the
 * board unreadable on a wide, short window. Keep the two in sync from here.
 */
export const CORNER_INDEX = {
  rankY: 14,
  rankSize: 19,
  tenSize: 16,
  suitY: 27,
  suitSize: 11.5,
};

// Bottom of the suit glyph, conservatively: measured 30.5 units for a 11.5em
// suit in Chromium (it is drawn from y=24.5 to y=30.5), rounded up.
const SUIT_BOTTOM = CORNER_INDEX.suitY + CORNER_INDEX.suitSize * 0.26;

/**
 * Fraction of the card height the fan has to expose to show rank *and* suit:
 * the ink ends at 30 units, plus one unit of breathing room, out of 140 — about
 * 22 %, which is what `stripMin` in `core/layout.js` enforces.
 */
export const CORNER_INDEX_H = (SUIT_BOTTOM + 1) / CARD_VIEW.h;

const RED = '#c8102e';
const BLACK = '#1b1b1b';
const INK = (card) => (card.color === 'red' ? RED : BLACK);

/**
 * Pip centres on the 100x140 face: (x, y). All text uses the glyph centre.
 *
 * The pip band runs from y=38 to y=106, close to the corner markers but never
 * under them: the corners only occupy the left and right edges (x<22, x>78),
 * while the pips sit at x=28..72. This uses the card's height instead of
 * leaving a small square of symbols in the middle.
 */
export const PIP_LAYOUT = {
  2: [[50, 38], [50, 106]],
  3: [[50, 38], [50, 72], [50, 106]],
  4: [[30, 38], [70, 38], [30, 106], [70, 106]],
  5: [[30, 38], [70, 38], [50, 72], [30, 106], [70, 106]],
  6: [[30, 38], [70, 38], [30, 72], [70, 72], [30, 106], [70, 106]],
  7: [[30, 38], [70, 38], [50, 55], [30, 72], [70, 72], [30, 106], [70, 106]],
  8: [[30, 38], [70, 38], [50, 55], [30, 72], [70, 72], [50, 89], [30, 106], [70, 106]],
  9: [[28, 38], [72, 38], [28, 62], [72, 62], [50, 73], [28, 84], [72, 84], [28, 106], [72, 106]],
  10: [[28, 38], [72, 38], [50, 50], [28, 62], [72, 62], [28, 84], [72, 84], [50, 96], [28, 106], [72, 106]],
};

const FONT = "Georgia, 'Times New Roman', serif";

// dominant-baseline=central makes the coordinates the *centre* of the glyph,
// which keeps the corner markers and pips predictable (suit glyphs are symbols
// and would otherwise hang below their baseline).
const corner = (card) => {
  const glyph = SUIT_GLYPH[card.suit];
  const ink = INK(card);
  const rankSize = card.rank === '10' ? CORNER_INDEX.tenSize : CORNER_INDEX.rankSize;
  return `
    <g fill="${ink}" font-family="${FONT}" text-anchor="middle" dominant-baseline="central">
      <text x="11" y="${CORNER_INDEX.rankY}" font-size="${rankSize}" font-weight="700" letter-spacing="-0.6">${card.rank}</text>
      <text x="11" y="${CORNER_INDEX.suitY}" font-size="${CORNER_INDEX.suitSize}">${glyph}</text>
    </g>`;
};

const pips = (card) => {
  const coords = PIP_LAYOUT[card.rank === '10' ? 10 : Number(card.rank)];
  if (!coords) return '';
  const glyph = SUIT_GLYPH[card.suit];
  return `<g fill="${INK(card)}" font-family="${FONT}" text-anchor="middle"
      dominant-baseline="central" font-size="19">
    ${coords.map(([x, y]) => `<text x="${x}" y="${y}">${glyph}</text>`).join('')}
  </g>`;
};

const court = (card) => {
  const glyph = SUIT_GLYPH[card.suit];
  const ink = INK(card);
  return `
    <g font-family="${FONT}" text-anchor="middle" dominant-baseline="central">
      <text x="50" y="66" font-size="40" font-weight="700" fill="${ink}">${card.rank}</text>
      <text x="50" y="95" font-size="18" fill="${ink}">${glyph}</text>
    </g>`;
};

const ace = (card) => `
  <g text-anchor="middle" dominant-baseline="central">
    <text x="50" y="72" font-size="52" fill="${INK(card)}" font-family="${FONT}">${SUIT_GLYPH[card.suit]}</text>
  </g>`;

/** Build the inner SVG markup for a face-up card. */
export function cardFace(card) {
  let centre;
  if (card.rank === 'A') centre = ace(card);
  else if (['J', 'Q', 'K'].includes(card.rank)) centre = court(card);
  else centre = pips(card);
  return `<svg viewBox="0 0 ${CARD_VIEW.w} ${CARD_VIEW.h}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
    <rect x="0.6" y="0.6" width="98.8" height="138.8" rx="7" fill="#fffefb" stroke="#2b2b2b" stroke-width="1.1"/>
    <rect x="3.2" y="3.2" width="93.6" height="133.6" rx="5" fill="none"
      stroke="${INK(card)}" stroke-opacity="0.12" stroke-width="0.8"/>
    ${centre}
    ${corner(card)}
    <g transform="translate(100,140) rotate(180)">${corner(card)}</g>
  </svg>`;
}

/** Card back (only used for the deal animation and empty-state flourish). */
export function cardBack() {
  return `<svg viewBox="0 0 100 140" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
    <rect x="0.6" y="0.6" width="98.8" height="138.8" rx="7" fill="#f7f3e8" stroke="#2a2a2a" stroke-width="1.2"/>
    <rect x="5" y="5" width="90" height="130" rx="4" fill="#1c5c9c"/>
    <pattern id="weave" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="10" height="10" fill="#1c5c9c"/>
      <rect width="5" height="5" fill="#2a6dae"/>
      <rect x="5" y="5" width="5" height="5" fill="#2a6dae"/>
    </pattern>
    <rect x="9" y="9" width="82" height="122" rx="3" fill="url(#weave)"/>
    <rect x="9" y="9" width="82" height="122" rx="3" fill="none" stroke="#e8d9a8" stroke-width="2"/>
  </svg>`;
}

/**
 * Accessible label for a card, e.g. "Queen of hearts".
 * Used for aria-label and for the screen-reader move announcements.
 */
export function cardLabel(card) {
  const rankNames = {
    A: 'Ace', J: 'Jack', Q: 'Queen', K: 'King',
  };
  const rank = rankNames[card.rank] || card.rank;
  return `${rank} of ${SUIT_NAME[card.suit]}`;
}

/** Accessible label for a pile and its contents. */
export function pileAriaLabel(pile, count, top) {
  const base = pile.type === 'freecell'
    ? `Free cell ${pile.index + 1}`
    : pile.type === 'foundation'
      ? `Foundation ${pile.index + 1}, ${SUIT_NAME[['hearts', 'diamonds', 'clubs', 'spades'][pile.index]]}`
      : `Column ${pile.index + 1}`;
  if (!count) return `${base}, empty`;
  return `${base}, ${count} card${count === 1 ? '' : 's'}, top ${cardLabel(top)}`;
}
