/**
 * Board geometry, computed from one source of truth.
 *
 * The old board hardcoded a 180x252 card and a 70px stack offset, so it could
 * not fit any real screen. Here every dimension derives from the viewport and
 * the tallest column, and the result is applied through CSS variables.
 *
 * Pure function: safe to unit-test without a DOM.
 */

export const MIN_CARD_W = 36;
export const MAX_CARD_W = 170;

const GAP_RATIO = 0.16;
const MIN_GAP = 6;
const MAX_GAP = 28;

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
    const gapY = Math.max(9, Math.round(cardH * 0.13));
    const tableauY = cardH + gapY * 2;
    const tableH = availH - tableauY;
    const stripMin = Math.max(9, Math.round(cardH * 0.1));
    if (tableH < cardH) continue;
    const strip = Math.min(Math.round(cardH * 0.3), Math.floor((tableH - cardH) / Math.max(1, maxN - 1)));
    if (strip < stripMin) continue;
    best = { cardW, cardH, tableauY, strip, gapY, gap: gapFor(cardW) };
    break;
  }

  if (!best) {
    // Extremely short viewport: fit anyway, compress the stack as far as
    // physically possible rather than letting cards run off-screen.
    const cardW2 = MIN_CARD_W;
    const cardH2 = Math.round(cardW2 * 1.4);
    const gapY2 = 9;
    const tableauY2 = cardH2 + gapY2 * 2;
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

  const piles = {
    freecell: [0, 1, 2, 3].map((i) => ({ x: x(i), y: pad })),
    foundation: [0, 1, 2, 3].map((i) => ({ x: x(4 + i), y: pad })),
    tableau: [0, 1, 2, 3, 4, 5, 6, 7].map((i) => ({ x: x(i), y: pad + tableauY })),
  };

  const tallest = Math.max(...columnLengths, 1);

  return {
    cardW: w,
    cardH: h,
    pad,
    gap,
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
