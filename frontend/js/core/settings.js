/**
 * Settings, statistics and session persistence.
 *
 * Everything lives in localStorage; there is no server-side user state. All
 * reads are defensive because localStorage can be disabled or hold stale data
 * from an older version.
 */

const SETTINGS_KEY = 'freecell.settings.v1';
const STATS_KEY = 'freecell.stats.v1';
const SAVE_KEY = 'freecell.save.v1';

export const DEFAULT_SETTINGS = {
  animations: true,
  sounds: true,
  autoPlay: true,
  highContrast: false,
};

export const DEFAULT_STATS = {
  played: 0,
  won: 0,
  streak: 0,
  bestStreak: 0,
};

function read(key, fallback) {
  try {
    const raw = globalThis.localStorage?.getItem(key);
    if (!raw) return { ...fallback };
    return { ...fallback, ...JSON.parse(raw) };
  } catch {
    return { ...fallback };
  }
}

function write(key, value) {
  try {
    globalThis.localStorage?.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode / quota: the game still works, it just will not persist */
  }
}

export const loadSettings = () => read(SETTINGS_KEY, DEFAULT_SETTINGS);
export const saveSettings = (settings) => write(SETTINGS_KEY, settings);
export const loadStats = () => read(STATS_KEY, DEFAULT_STATS);
export const saveStats = (stats) => write(STATS_KEY, stats);

export function recordWin(stats) {
  const next = { ...stats, won: stats.won + 1, streak: stats.streak + 1 };
  next.bestStreak = Math.max(next.bestStreak, next.streak);
  saveStats(next);
  return next;
}

export function recordLoss(stats) {
  const next = { ...stats, played: stats.played + 1, streak: 0 };
  saveStats(next);
  return next;
}

export function recordStart(stats) {
  const next = { ...stats, played: stats.played + 1 };
  saveStats(next);
  return next;
}

export function loadSave() {
  try {
    const raw = globalThis.localStorage?.getItem(SAVE_KEY);
    if (!raw) return null;
    const data = JSON.parse(raw);
    if (!data?.state?.tableau || data.state.tableau.length !== 8) return null;
    if (!data.state.freeCells || data.state.freeCells.length !== 4) return null;
    return data;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  write(SAVE_KEY, session);
}

export function clearSession() {
  try {
    globalThis.localStorage?.removeItem(SAVE_KEY);
  } catch {
    /* ignore */
  }
}
