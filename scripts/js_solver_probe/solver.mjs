// Compact JS FreeCell solver probe. Card = suit*13 + rank.
const RED = new Set([0, 1]);
const color = (c) => ((c / 13) | 0) < 2 ? 0 : 1;
const rank = (c) => c % 13;
const suit = (c) => (c / 13) | 0;
const now = () => performance.now() / 1000;

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function runLength(col) {
  let n = 1;
  while (n < col.length) {
    const below = col[col.length - n - 1];
    const above = col[col.length - n];
    if (color(below) === color(above) || rank(below) !== rank(above) + 1) break;
    n++;
  }
  return n;
}

function isWin(st) {
  return st.found.reduce((a, b) => a + b, 0) === 52;
}

function legalMoves(st) {
  const { tab, free, found } = st;
  const freeSlots = free.reduce((n, c) => n + (c < 0 ? 1 : 0), 0);
  const emptyCols = tab.reduce((n, c) => n + (c.length === 0 ? 1 : 0), 0);
  const firstFree = free.findIndex((c) => c < 0);
  const firstEmpty = tab.findIndex((c) => c.length === 0);
  const moves = [];

  for (let i = 0; i < 8; i++) {
    const col = tab[i];
    if (col.length && rank(col[col.length - 1]) === found[suit(col[col.length - 1])]) {
      moves.push(['tableau', i, 'foundation', suit(col[col.length - 1]), 1]);
    }
  }
  for (let i = 0; i < 4; i++) {
    const c = free[i];
    if (c >= 0 && rank(c) === found[suit(c)]) moves.push(['freecell', i, 'foundation', suit(c), 1]);
  }

  for (let si = 0; si < 8; si++) {
    const col = tab[si];
    if (!col.length) continue;
    const run = runLength(col);
    if (firstFree >= 0) moves.push(['tableau', si, 'freecell', firstFree, 1]);
    for (let ti = 0; ti < 8; ti++) {
      if (ti === si) continue;
      const target = tab[ti];
      if (target.length) {
        const top = target[target.length - 1];
        const capacity = (freeSlots + 1) * (2 ** emptyCols);
        for (let count = 1; count <= Math.min(run, col.length); count++) {
          const bottom = col[col.length - count];
          if (color(bottom) !== color(top) && rank(bottom) === rank(top) - 1) {
            if (count <= capacity) moves.push(['tableau', si, 'tableau', ti, count]);
            break;
          }
        }
      } else if (ti === firstEmpty) {
        const capacity = (freeSlots + 1) * (2 ** Math.max(0, emptyCols - 1));
        for (let count = 1; count <= Math.min(run, col.length, capacity); count++) {
          if (count === col.length) continue;
          moves.push(['tableau', si, 'tableau', ti, count]);
        }
      }
    }
  }

  for (let fi = 0; fi < 4; fi++) {
    const c = free[fi];
    if (c < 0) continue;
    for (let ti = 0; ti < 8; ti++) {
      const target = tab[ti];
      if (target.length) {
        const top = target[target.length - 1];
        if (color(c) !== color(top) && rank(c) === rank(top) - 1) moves.push(['freecell', fi, 'tableau', ti, 1]);
      } else if (ti === firstEmpty) {
        moves.push(['freecell', fi, 'tableau', ti, 1]);
      }
    }
  }
  return moves;
}

function applyMove(st, m) {
  const [sourceType, sourceIndex, targetType, targetIndex, count] = m;
  const tab = st.tab.slice();
  const free = st.free.slice();
  const found = st.found.slice();
  let cards;
  if (sourceType === 'tableau') {
    const src = tab[sourceIndex];
    cards = src.slice(src.length - count);
    tab[sourceIndex] = src.slice(0, src.length - count);
  } else {
    cards = [free[sourceIndex]];
    free[sourceIndex] = -1;
  }
  if (targetType === 'foundation') found[suit(cards[0])]++;
  else if (targetType === 'freecell') free[targetIndex] = cards[0];
  else tab[targetIndex] = tab[targetIndex].concat(cards);
  return { tab, free, found };
}

function isSafe(card, found) {
  const r = rank(card);
  if (r === 0) return true;
  for (let other = 0; other < 4; other++) {
    if (((other < 2) ? 0 : 1) === ((suit(card) < 2) ? 0 : 1)) continue;
    if (found[other] < r) return false;
  }
  return true;
}

function autoPlaySafe(st) {
  let state = st;
  const moves = [];
  while (true) {
    const { free, found, tab } = state;
    let played = false;
    for (let i = 0; i < 4; i++) {
      const c = free[i];
      if (c >= 0 && rank(c) === found[suit(c)] && isSafe(c, found)) {
        const mv = ['freecell', i, 'foundation', suit(c), 1];
        moves.push(mv); state = applyMove(state, mv); played = true; break;
      }
    }
    if (played) continue;
    for (let i = 0; i < 8; i++) {
      const col = tab[i];
      if (!col.length) continue;
      const c = col[col.length - 1];
      if (rank(c) === found[suit(c)] && isSafe(c, found)) {
        const mv = ['tableau', i, 'foundation', suit(c), 1];
        moves.push(mv); state = applyMove(state, mv); played = true; break;
      }
    }
    if (!played) return { state, moves };
  }
}

function dummyPlay(st) {
  let state = st;
  const moves = [];
  while (true) {
    const { free, found, tab } = state;
    let played = false;
    for (let i = 0; i < 4; i++) {
      const c = free[i];
      if (c >= 0 && rank(c) === found[suit(c)]) {
        const mv = ['freecell', i, 'foundation', suit(c), 1];
        moves.push(mv); state = applyMove(state, mv); played = true; break;
      }
    }
    if (played) continue;
    for (let i = 0; i < 8; i++) {
      const col = tab[i];
      if (!col.length) continue;
      const c = col[col.length - 1];
      if (rank(c) === found[suit(c)]) {
        const mv = ['tableau', i, 'foundation', suit(c), 1];
        moves.push(mv); state = applyMove(state, mv); played = true; break;
      }
    }
    if (!played) return { state, moves };
  }
}

function autoPlayAppCascade(st) {
  const safe = autoPlaySafe(st);
  const dummy = dummyPlay(safe.state);
  if (isWin(dummy.state)) return { state: dummy.state, moves: safe.moves.concat(dummy.moves) };
  return safe;
}

function heuristic(st) {
  const { tab, free, found } = st;
  let score = found.reduce((a, b) => a + b, 0) * 120;
  score += tab.reduce((n, c) => n + (c.length === 0 ? 1 : 0), 0) * 18;
  score += free.reduce((n, c) => n + (c < 0 ? 1 : 0), 0) * 7;
  for (const col of tab) {
    if (!col.length) continue;
    const c = col[col.length - 1];
    if (rank(c) === found[suit(c)] && isSafe(c, found)) score += 25;
    if (rank(c) <= 3) score += (4 - rank(c)) * 4;
    let best = 1, run = 1;
    for (let i = col.length - 1; i > 0; i--) {
      const below = col[i - 1], above = col[i];
      if (color(below) !== color(above) && rank(below) === rank(above) + 1) { run++; best = Math.max(best, run); }
      else run = 1;
    }
    score += best * 3;
  }
  for (const c of free) {
    if (c >= 0 && rank(c) === found[suit(c)] && isSafe(c, found)) score += 25;
  }
  for (const col of tab) {
    const highest = new Map();
    for (const c of col) {
      const s = suit(c), r = rank(c);
      const h = highest.has(s) ? highest.get(s) : -1;
      if (h < r) score -= (r - h) * 1.5;
      highest.set(s, Math.max(h, r));
    }
  }
  return score;
}

function canonKey(st) {
  const cols = st.tab.map((c) => c.join('.')).sort();
  const free = st.free.slice().sort((a, b) => a - b);
  return cols.join('|') + '#' + free.join(',') + '#' + st.found.join(',');
}

class MinHeap {
  constructor() { this.a = []; }
  get size() { return this.a.length; }
  less(x, y) { return x.score < y.score || (x.score === y.score && x.id < y.id); }
  push(x) {
    const a = this.a; a.push(x); let i = a.length - 1;
    while (i > 0) { const p = (i - 1) >> 1; if (!this.less(a[i], a[p])) break; [a[i], a[p]] = [a[p], a[i]]; i = p; }
  }
  pop() {
    const a = this.a; const top = a[0]; const last = a.pop();
    if (a.length && last) {
      a[0] = last; let i = 0;
      for (;;) {
        const l = i * 2 + 1, r = l + 1; let m = i;
        if (l < a.length && this.less(a[l], a[m])) m = l;
        if (r < a.length && this.less(a[r], a[m])) m = r;
        if (m === i) break;
        [a[i], a[m]] = [a[m], a[i]]; i = m;
      }
    }
    return top;
  }
}

function reconstruct(parent, id) {
  const parts = [];
  let cur = id;
  while (cur !== 0) { const e = parent.get(cur); parts.push(e.moves); cur = e.p; }
  parts.reverse();
  let line = parent.get(0).moves.slice();
  for (const part of parts) line = line.concat(part);
  return line;
}

function result(status, line, nodes, elapsed, reason = '') {
  return { status, line, nodes, elapsed, reason };
}

function solveBestFirst(start, cfg) {
  const t0 = now();
  const prepared = cfg.autoplay === false ? { state: start, moves: [] } : autoPlayAppCascade(start);
  let state = prepared.state;
  const prefix = prepared.moves;
  if (isWin(state)) return result('solved', prefix, 0, now() - t0);
  if (legalMoves(state).length === 0) return result('lost', [], 0, now() - t0, 'no legal moves');

  const heap = new MinHeap();
  const parent = new Map(); parent.set(0, { p: -1, moves: prefix });
  const seen = new Set([canonKey(state)]);
  const rng = mulberry32(cfg.seed || 42);
  heap.push({ score: -heuristic(state), id: 0, st: state });
  let nodes = 0, generated = 0;

  while (heap.size) {
    const node = heap.pop();
    nodes++;
    if ((nodes & 255) === 0 && now() - t0 > cfg.timeLimit) return result('unknown', [], nodes, now() - t0, 'time limit');
    for (const mv of legalMoves(node.st)) {
      const child0 = applyMove(node.st, mv);
      const prep = cfg.autoplay === false ? { state: child0, moves: [] } : autoPlayAppCascade(child0);
      const child = prep.state;
      const edge = [mv].concat(prep.moves);
      if (isWin(child)) return result('solved', reconstruct(parent, node.id).concat(edge), nodes, now() - t0);
      const key = canonKey(child);
      if (seen.has(key)) continue;
      seen.add(key); generated++;
      parent.set(generated, { p: node.id, moves: edge });
      let score = heuristic(child);
      if (cfg.noise) score += (rng() * 2 - 1) * cfg.noise;
      heap.push({ score: -score, id: generated, st: child });
    }
    if (nodes >= cfg.maxNodes || seen.size > cfg.maxStates) return result('unknown', [], nodes, now() - t0, 'budget');
  }
  return result('lost', [], nodes, now() - t0, 'state space exhausted');
}

const PLAN = [[0, 42], [100, 42001], [20, 42001], [20, 7], [50, 13], [20, 3], [20, 42], [100, 7]];

function solveRestarts(start, cfg) {
  const t0 = now();
  let used = 0, last = null;
  for (let attempt = 0; attempt < 64; attempt++) {
    const elapsed = now() - t0;
    const remaining = cfg.timeLimit - elapsed;
    if (remaining <= 0 || used >= cfg.maxNodes) break;
    const [noise, seed] = PLAN[attempt % PLAN.length];
    const first = Math.min(0.5, cfg.timeLimit * 0.5);
    const slice = Math.min(attempt === 0 ? first : 0.25, remaining);
    const nodes = Math.max(1, Math.min(cfg.maxNodes - used, Math.floor(cfg.maxNodes / PLAN.length)));
    const r = solveBestFirst(start, { ...cfg, timeLimit: slice, maxNodes: nodes, noise, seed });
    used += r.nodes; last = r;
    if (r.status !== 'unknown') { r.nodes = used; r.elapsed = now() - t0; return r; }
  }
  return { ...(last || result('unknown', [], used, now() - t0)), status: 'unknown', nodes: used, elapsed: now() - t0 };
}

export { solveBestFirst, solveRestarts, legalMoves, applyMove, isWin, autoPlayAppCascade, canonKey, heuristic, PLAN };
