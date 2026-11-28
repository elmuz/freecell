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

const RED = '#c8102e';
const BLACK = '#1b1b1b';
const INK = (card) => (card.color === 'red' ? RED : BLACK);

/** Pip centres on the 100x140 face: (x, y). All text uses the glyph centre. */
export const PIP_LAYOUT = {
  2: [[50, 45], [50, 105]],
  3: [[50, 45], [50, 75], [50, 105]],
  4: [[30, 45], [70, 45], [30, 105], [70, 105]],
  5: [[30, 45], [70, 45], [50, 75], [30, 105], [70, 105]],
  6: [[30, 45], [70, 45], [30, 75], [70, 75], [30, 105], [70, 105]],
  7: [[30, 45], [70, 45], [50, 60], [30, 75], [70, 75], [30, 105], [70, 105]],
  8: [[30, 45], [70, 45], [50, 60], [30, 75], [70, 75], [50, 90], [30, 105], [70, 105]],
  9: [[28, 42], [72, 42], [28, 64], [72, 64], [50, 75], [28, 86], [72, 86], [28, 108], [72, 108]],
  10: [[28, 42], [72, 42], [50, 53], [28, 64], [72, 64], [28, 86], [72, 86], [50, 97], [28, 108], [72, 108]],
};

const FONT = "Georgia, 'Times New Roman', serif";

// dominant-baseline=central makes the coordinates the *centre* of the glyph,
// which keeps the corner markers and pips predictable (suit glyphs are symbols
// and would otherwise hang below their baseline).
const corner = (card) => {
  const glyph = SUIT_GLYPH[card.suit];
  const ink = INK(card);
  const rankSize = card.rank === '10' ? 16 : 19;
  return `
    <g fill="${ink}" font-family="${FONT}" text-anchor="middle" dominant-baseline="central">
      <text x="11" y="14" font-size="${rankSize}" font-weight="700" letter-spacing="-0.6">${card.rank}</text>
      <text x="11" y="27" font-size="11.5">${glyph}</text>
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
      <rect x="20" y="34" width="60" height="72" rx="4" fill="none"
        stroke="${ink}" stroke-opacity="0.18" stroke-width="1"/>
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
  return `<svg viewBox="0 0 100 140" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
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
