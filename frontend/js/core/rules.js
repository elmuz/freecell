/**
 * FreeCell rules — a client-side mirror of the Python engine.
 *
 * The server is still the authority (every move is validated there), but the
 * UI needs to answer "can this card go there?" *instantly* to highlight legal
 * targets and to snap invalid drops back before a round trip.
 *
 * This module is pure: no DOM, no globals, no imports. It is unit-tested with
 * node:test against the same rule set as tests/test_game_logic.py.
 */

export const SUITS = ['hearts', 'diamonds', 'clubs', 'spades'];
export const RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];

/** Backend assigns one foundation per suit, in this order. */
export const FOUNDATION_OF = Object.fromEntries(SUITS.map((suit, i) => [suit, i]));

export const rankIndex = (rank) => RANKS.indexOf(rank);

export function pileCards(state, pile) {
  if (pile.type === 'freecell') {
    const card = state.freeCells[pile.index];
    return card ? [card] : [];
  }
  if (pile.type === 'foundation') return state.foundations[pile.index] || [];
  return state.tableau[pile.index] || [];
}

export function topCard(state, pile) {
  const cards = pileCards(state, pile);
  return cards.length ? cards[cards.length - 1] : null;
}

export function samePile(a, b) {
  return a.type === b.type && a.index === b.index;
}

export function pileLabel(pile) {
  if (pile.type === 'freecell') return `free cell ${pile.index + 1}`;
  if (pile.type === 'foundation') return `foundation ${pile.index + 1}`;
  return `column ${pile.index + 1}`;
}

/**
 * Number of cards that can be lifted from `startIndex` to the top of a column.
 * Returns 0 when the cards do not form a descending, alternating-colour run.
 */
export function stackLength(state, columnIndex, startIndex) {
  const col = state.tableau[columnIndex] || [];
  if (startIndex < 0 || startIndex >= col.length) return 0;
  for (let i = startIndex; i < col.length - 1; i += 1) {
    const upper = col[i];
    const lower = col[i + 1];
    if (upper.color === lower.color) return 0;
    if (rankIndex(lower.rank) !== rankIndex(upper.rank) - 1) return 0;
  }
  return col.length - startIndex;
}

/**
 * Length of the valid run that ends at the top of a column: how deep a pile a
 * card landing there would join. An empty column is 0, a lone card is 1.
 */
export function topRunLength(state, columnIndex) {
  const col = state.tableau[columnIndex] || [];
  if (!col.length) return 0;
  let start = col.length - 1;
  while (start > 0 && canPlaceOnTableau(col[start], col[start - 1])) start -= 1;
  return col.length - start;
}

export function emptyFreeCells(state) {
  return state.freeCells.filter((c) => !c).length;
}

export function emptyColumns(state) {
  return state.tableau.filter((col) => col.length === 0).length;
}

/** Classic FreeCell capacity: (free cells + 1) * 2^empty columns. */
export function moveCapacity(state, src, dst) {
  const free = emptyFreeCells(state);
  let empty = 0;
  state.tableau.forEach((col, i) => {
    if (col.length !== 0) return;
    if (src.type === 'tableau' && src.index === i) return;
    if (dst.type === 'tableau' && dst.index === i) return;
    empty += 1;
  });
  return (free + 1) * 2 ** empty;
}

export function canPlaceOnTableau(card, targetTop) {
  if (!targetTop) return true;
  if (card.color === targetTop.color) return false;
  return rankIndex(card.rank) === rankIndex(targetTop.rank) - 1;
}

/**
 * Full legality check for a move from `src` to `dst`.
 * `srcIndex` is the index in the source column of the first card to move.
 */
export function canMove(state, src, dst, numCards = 1, srcIndex = null) {
  if (samePile(src, dst)) return false;
  // Core FreeCell rule, mirrored from the backend: cards never leave a foundation.
  if (src.type === 'foundation') return false;

  const srcCards = pileCards(state, src);
  if (!srcCards.length) return false;

  let moving;
  if (src.type === 'tableau') {
    const start = srcIndex !== null ? srcIndex : srcCards.length - numCards;
    if (start < 0 || srcCards.length - start !== numCards) return false;
    if (stackLength(state, src.index, start) !== numCards) return false;
    moving = srcCards.slice(start);
  } else {
    if (numCards !== 1) return false;
    moving = [srcCards[0]];
  }
  const card = moving[0];

  if (dst.type === 'freecell') {
    if (numCards !== 1) return false;
    return !state.freeCells[dst.index];
  }

  if (dst.type === 'foundation') {
    if (numCards !== 1) return false;
    if (dst.index !== FOUNDATION_OF[card.suit]) return false;
    const found = state.foundations[dst.index];
    if (!found.length) return card.rank === 'A';
    return rankIndex(card.rank) === rankIndex(found[found.length - 1].rank) + 1;
  }

  if (dst.type === 'tableau') {
    if (src.type === 'foundation') return false;
    if (!canPlaceOnTableau(card, topCard(state, dst))) return false;
    return numCards <= moveCapacity(state, src, dst);
  }
  return false;
}

/** Every pile a selection can legally be dropped on. */
export function legalTargets(state, src, numCards, srcIndex = null) {
  const targets = [];
  const piles = [
    ...Array.from({ length: 4 }, (_, i) => ({ type: 'freecell', index: i })),
    ...Array.from({ length: 4 }, (_, i) => ({ type: 'foundation', index: i })),
    ...Array.from({ length: 8 }, (_, i) => ({ type: 'tableau', index: i })),
  ];
  for (const dst of piles) {
    if (canMove(state, src, dst, numCards, srcIndex)) targets.push(dst);
  }
  return targets;
}

/**
 * Pick the destination for a double-click (or a second click on the same card).
 *
 * Precedence, as a player expects it:
 *   1. its foundation, when the card is next for that suit;
 *   2. the tableau column that already holds the longest valid run the cards
 *      would extend: a two-card run beats a lone card, a lone card beats an
 *      empty column. Ties go to the column nearest the source;
 *   3. a free cell, which is the last resort (usually the only option).
 *
 * Free cells are deliberately last: parking a card there costs a resource,
 * while putting it on a pile is always preferable. Depth beats distance on
 * purpose: dropping onto an empty column just to be close splits nothing but
 * creates a new pile, while extending a run keeps the board compact.
 */
export function smartTarget(state, src, numCards = 1, srcIndex = null) {
  for (let i = 0; i < 4; i += 1) {
    const dst = { type: 'foundation', index: i };
    if (canMove(state, src, dst, numCards, srcIndex)) return dst;
  }

  // A free cell sits above the column with the same index, so its index is a
  // good proxy for "where the player sees the card".
  const origin = src.index;
  let best = null;
  let bestRun = -1;
  let bestDistance = Infinity;
  for (let i = 0; i < 8; i += 1) {
    const dst = { type: 'tableau', index: i };
    if (!canMove(state, src, dst, numCards, srcIndex)) continue;
    const run = topRunLength(state, i);
    const distance = Math.abs(i - origin);
    if (run > bestRun || (run === bestRun && distance < bestDistance)) {
      best = dst;
      bestRun = run;
      bestDistance = distance;
    }
  }
  if (best) return best;

  for (let i = 0; i < 4; i += 1) {
    const dst = { type: 'freecell', index: i };
    if (canMove(state, src, dst, numCards, srcIndex)) return dst;
  }
  return null;
}

/** Cards are won when every foundation is complete. */
export function isWin(state) {
  return state.foundations.every((col) => col.length === 13);
}
