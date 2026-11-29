/**
 * Records: pure formatting and validation helpers.
 *
 * The server is the only judge of what a result is worth; this module only
 * turns its numbers into short strings and mirrors the *name* rule so a typo
 * is caught before a round trip. No DOM, so it is unit-tested with node:test.
 */

export const NAME_MAX = 24;
export const NAME_MIN = 1;

// Same rule as records.py: letters and digits in any script, plus . ' - _ and
// spaces. Kept deliberately permissive; rejecting a real name is worse than
// accepting an odd one.
const NAME_RE = /^[\w .'-]+$/u;

/** Trim, collapse whitespace, and answer why a name is unusable (or `null`). */
export function nameProblem(raw) {
  const name = String(raw ?? '')
    .normalize('NFKC')
    .trim()
    .replace(/\s+/g, ' ');
  if (name.length < NAME_MIN) return 'Type a name to record your game.';
  if (name.length > NAME_MAX) return `A name is at most ${NAME_MAX} characters.`;
  if (!NAME_RE.test(name)) return "Use letters, digits, spaces and . ' - _";
  return null;
}

export function cleanName(raw) {
  return String(raw ?? '')
    .normalize('NFKC')
    .trim()
    .replace(/\s+/g, ' ');
}

/** `3725000` → `1:02:05`; `90000` → `1:30`. */
export function formatDuration(ms) {
  const total = Math.max(0, Math.round(Number(ms) / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  if (hours) return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
}

export function movesLabel(moves) {
  const n = Number(moves);
  return `${n} ${n === 1 ? 'move' : 'moves'}`;
}

export function rankLabel(rank) {
  const n = Number(rank);
  if (!Number.isFinite(n) || n < 1) return '';
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
  const suffix = { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${suffix}`;
}

/** True when the seed-history payload has anything worth showing. */
export function hasSeedHistory(history) {
  return Boolean(history && Number(history.plays) > 0);
}

/**
 * One short line for the status bar: `3 games · best 88 moves (Ada)`.
 * Returns '' when the deal has never been recorded, so the chip can hide.
 */
export function seedSummary(history) {
  if (!hasSeedHistory(history)) return '';
  const games = Number(history.plays);
  const best = history.best;
  const head = `${games} ${games === 1 ? 'game' : 'games'} on record`;
  if (!best) return head;
  return `${head} · best ${movesLabel(best.moves)} (${best.player})`;
}

/** The full sentence, for the chip's `title` attribute. */
export function seedDetail(history) {
  if (!hasSeedHistory(history)) return '';
  const parts = [`Deal #${history.seed}: ${seedSummary(history)}`];
  if (history.mine) {
    parts.push(`your best on this deal: ${movesLabel(history.mine.bestMoves)}`);
  }
  return parts.join(' — ');
}

/** "Your 88 moves is 2nd best on this deal." */
export function placement(result) {
  if (!result || !result.rank) return 'Recorded.';
  const best = result.seedBest;
  const mine = result.result;
  const place = rankLabel(result.rank);
  if (best && best.player !== result.player?.name) {
    return `You are ${place} overall; this deal's best is ${best.moves} moves by ${best.player}.`;
  }
  if (mine && best && best.moves === mine.moves && best.player === result.player?.name) {
    return `You are ${place} overall and hold the best score on this deal.`;
  }
  return `You are ${place} overall.`;
}

/** Human labels for the two boards the server exposes. */
export const BOARDS = [
  { id: 'moves', label: 'Fewest moves' },
  { id: 'games', label: 'Most games' },
];
