/**
 * Board geometry, computed from one source of truth.
 *
 * The old board hardcoded a 180x252 card and a 70px stack offset, so it could
 * not fit any real screen. Here every dimension derives from the viewport and
 * the tallest column, and the result is applied through CSS variables.
 *
 * Pure function: safe to unit-test without a DOM.
 */

import { CORNER_INDEX_H } from './cards.js';

export const MIN_CARD_W = 36;
export const MAX_CARD_W = 170;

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
  const maxN = Math.max(1, ...columnLengths);

  const gapFor = (cardW) => Math.min(MAX_GAP, Math.max(MIN_GAP, Math.round(cardW * GAP_RATIO)));
  const fitsWidth = (cardW) => 8 * cardW + 7 * gapFor(cardW) <= availW;

  let cardW = Math.floor(vw / 9.2);
  cardW = Math.min(maxCardW, cardW);
  while (cardW > MIN_CARD_W && !fitsWidth(cardW)) cardW -= 2;

  let best = null;
  for (; cardW >= MIN_CARD_W; cardW -= 2) {
    if (!fitsWidth(cardW)) continue;
    const cardH = Math.round(cardW * 1.4);
    const gapY = Math.max(8, Math.round(cardH * ROW_GAP_RATIO));
    const tableauY = cardH + gapY;
    const tableH = availH - tableauY;
    // The fan must expose the whole corner index, or covered cards show a
    // clipped rank and no suit at all. Shrink the card until it does.
    const stripMin = Math.max(9, Math.round(cardH * CORNER_INDEX_H));
    if (tableH < cardH) continue;
    const strip = Math.min(
      Math.round(cardH * MAX_STRIP_RATIO),
      Math.floor((tableH - cardH) / Math.max(1, maxN - 1)),
    );
    if (strip < stripMin) continue;
    best = { cardW, cardH, tableauY, strip, gapY, gap: gapFor(cardW) };
    break;
  }

  if (!best) {
    // Extremely short viewport: fit anyway, compress the stack as far as
    // physically possible rather than letting cards run off-screen.
    const cardW2 = MIN_CARD_W;
    const cardH2 = Math.round(cardW2 * 1.4);
    const gapY2 = Math.max(6, Math.round(cardH2 * ROW_GAP_RATIO));
    const tableauY2 = cardH2 + gapY2;
    const tableH2 = Math.max(cardH2, availH - tableauY2);
    best = {
      cardW: cardW2,
      cardH: cardH2,
      tableauY: tableauY2,
      gapY: gapY2,
      gap: gapFor(cardW2),
      strip: Math.max(5, Math.floor((tableH2 - cardH2) / Math.max(1, maxN - 1))),
    };
  }

  const { cardW: w, cardH: h, tableauY, strip, gapY, gap } = best;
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

  const tallest = Math.max(...columnLengths, 1);

  return {
    cardW: w,
    cardH: h,
    pad,
    gap,
    gapIn,
    groupGap,
    gapY,
    strip,
    colStride: stride,
    boardW,
    boardX,
    boardH: pad * 2 + tableauY + h + (tallest - 1) * strip,
    topRowH: h,
    tableauY: pad + tableauY,
    piles,
    offsets: columnLengths.map(() => strip),
  };
}
