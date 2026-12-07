/**
 * Board geometry, computed from one source of truth.
 *
 * The old board hardcoded a 180x252 card and a 70px stack offset, so it could
 * not fit any real screen. Here every dimension derives from the viewport and
 * the result is applied through CSS variables.
 *
 * Card size is a property of the viewport, not of the position on the table.
 * A freshly dealt column (seven cards) is the height budget: when a column
 * grows past it, the fan compresses from the buried end first. Past the
 * minimum readable pitch the board simply grows taller and the table scrolls,
 * so cards never shrink while the player is moving them.
 *
 * Pure function: safe to unit-test without a DOM.
 */

import { CORNER_INDEX_H } from './cards.js';

export const MIN_CARD_W = 36;
export const MAX_CARD_W = 170;

// The layout reserves the fan of a fresh deal. More cards compress the gaps
// above the visible bottom card; the card size itself stays fixed.
export const BASELINE_COLUMN = 7;

const GAP_RATIO = 0.16;
const MIN_GAP = 6;
const MAX_GAP = 28;
// Space between the face-up row and the tableau, as a fraction of the card
// height. It was 2 x 13 %, which spent card height that the fan needs more.
const ROW_GAP_RATIO = 0.14;
// A wider fan than this only wastes height: the corner index needs ~22 %.
const MAX_STRIP_RATIO = 0.3;
// The face-up row is two groups of four (free cells | foundations). Cards inside
// a group sit closer than the tableau columns, and the space saved goes into the
// single gap between the groups, which is what makes the two read as groups.
const TOP_GROUP_GAP_RATIO = 0.6;
const MIN_TOP_GAP = 4;

/**
 * Fan offsets for one column: the y of every card relative to the top card.
 *
 * Gaps start at the full pitch. When the column is too tall for the board,
 * the *earliest* gaps shrink first, so the cards the player just placed at the
 * bottom keep their full spacing. Once every gap is at the minimum the offsets
 * keep growing, which makes the board taller than its viewport and scrollable.
 *
 * @param {number} length cards in the column
 * @param {number} strip full fan pitch
 * @param {number} stripMin smallest pitch that still shows the corner index
 * @param {number} span vertical space available for the fan
 * @returns {number[]}
 */
export function fanOffsets(length, strip, stripMin, span) {
  if (length <= 1) return [0];
  const gaps = new Array(length - 1).fill(strip);
  let excess = strip * (length - 1) - Math.max(0, span);
  const perGap = Math.max(0, strip - stripMin);
  for (let i = 0; i < gaps.length && excess > 0 && perGap > 0; i += 1) {
    const take = Math.min(perGap, excess);
    gaps[i] -= take;
    excess -= take;
  }
  const offsets = [0];
  let y = 0;
  for (const gap of gaps) {
    y += gap;
    offsets.push(y);
  }
  return offsets;
}

/**
 * @param {object} opts
 * @param {number} opts.vw viewport width
 * @param {number} opts.vh viewport height available to the board
 * @param {number[]} opts.columnLengths cards per tableau column
 * @param {number} [opts.maxCardW]
 * @returns {object} layout
 */
export function computeLayout({ vw, vh, columnLengths, maxCardW = MAX_CARD_W }) {
  const pad = Math.max(8, Math.min(28, Math.round(vw * 0.012)));
  const availW = Math.max(300, vw - pad * 2);
  const availH = Math.max(260, vh - pad * 2);

  const gapFor = (cardW) => Math.min(MAX_GAP, Math.max(MIN_GAP, Math.round(cardW * GAP_RATIO)));
  const fitsWidth = (cardW) => 8 * cardW + 7 * gapFor(cardW) <= availW;

  const geometry = (cardW) => {
    const cardH = Math.round(cardW * 1.4);
    const gapY = Math.max(8, Math.round(cardH * ROW_GAP_RATIO));
    const tableauY = cardH + gapY;
    const tableH = Math.max(cardH, availH - tableauY);
    const stripMin = Math.max(9, Math.round(cardH * CORNER_INDEX_H));
    const strip = Math.max(stripMin, Math.round(cardH * MAX_STRIP_RATIO));
    return { cardW, cardH, gapY, tableauY, tableH, stripMin, strip };
  };

  let cardW = Math.min(maxCardW, Math.floor(vw / 9.2));
  while (cardW > MIN_CARD_W && !fitsWidth(cardW)) cardW -= 1;

  let best = null;
  for (; cardW >= MIN_CARD_W; cardW -= 1) {
    if (!fitsWidth(cardW)) continue;
    const candidate = geometry(cardW);
    if (candidate.tableH < candidate.cardH) continue;
    // A fresh column must fit at full spacing. If it does not, the card is
    // too large for this viewport; a longer column later changes only the fan.
    if (candidate.cardH + (BASELINE_COLUMN - 1) * candidate.strip > candidate.tableH) continue;
    best = candidate;
    break;
  }

  if (!best) {
    // Extremely short viewport: fit the cards by width, then let the board
    // scroll rather than hiding the fan entirely.
    best = geometry(MIN_CARD_W);
  }

  const { cardW: w, cardH: h, tableauY, strip, stripMin, tableH } = best;
  const fanSpan = Math.max(0, tableH - h);
  const offsets = columnLengths.map((length) => fanOffsets(length, strip, stripMin, fanSpan));
  const tallestOffset = Math.max(0, ...offsets.map((column) => column[column.length - 1] || 0));

  const gap = gapFor(w);
  const boardW = 8 * w + 7 * gap;
  const boardX = Math.round(pad + (availW - boardW) / 2);
  const stride = w + gap;
  const x = (i) => Math.round(boardX + i * stride);

  // Eight even slots would align the top row with the tableau columns, but then
  // nothing distinguishes the four free cells from the four foundations. Tighten
  // each group and spend the difference on the gap between them; the outer edges
  // still line up with the first and last tableau columns.
  const gapIn = Math.max(MIN_TOP_GAP, Math.round(gap * TOP_GROUP_GAP_RATIO));
  const groupGap = Math.max(gapIn + 8, 7 * gap - 6 * gapIn);
  const topX = (group, i) => Math.round(boardX + group * (4 * w + 3 * gapIn + groupGap) + i * (w + gapIn));

  const piles = {
    freecell: [0, 1, 2, 3].map((i) => ({ x: topX(0, i), y: pad })),
    foundation: [0, 1, 2, 3].map((i) => ({ x: topX(1, i), y: pad })),
    tableau: [0, 1, 2, 3, 4, 5, 6, 7].map((i) => ({ x: x(i), y: pad + tableauY })),
  };

  return {
    cardW: w,
    cardH: h,
    pad,
    gap,
    gapIn,
    groupGap,
    gapY: best.gapY,
    strip,
    stripMin,
    colStride: stride,
    boardW,
    boardX,
    boardH: pad * 2 + tableauY + h + tallestOffset,
    topRowH: h,
    tableauY: pad + tableauY,
    piles,
    offsets,
  };
}
