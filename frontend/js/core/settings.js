/**
 * Settings, statistics and session persistence. There is no server-side user
 * state; the browser is the only place a game is remembered.
 *
 * Settings and statistics live in `localStorage` (they belong to the person).
 * The live session lives in `sessionStorage` (it belongs to the tab): two tabs
 * of the same browser are two different games, and localStorage is per origin,
 * so a shared key would make them overwrite each other. A reload keeps the tab
 * and therefore its session.
 *
 * All reads are defensive: storage can be disabled or hold data from an older
 * version.
 */

const SETTINGS_KEY = 'freecell.settings.v1';
const STATS_KEY = 'freecell.stats.v1';
const SESSION_KEY = 'freecell.session.v2';
const PLAYER_KEY = 'freecell.player.v1';

export const DEFAULT_SETTINGS = {
  animations: true,
  sounds: true,
  autoPlay: true,
  highContrast: false,
  askToRecord: true,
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

/** The display name this browser records games under; empty until typed once. */
export function loadPlayer() {
  try {
    const raw = globalThis.localStorage?.getItem(PLAYER_KEY);
    return typeof raw === 'string' ? raw : '';
  } catch {
    return '';
  }
}

export function savePlayer(name) {
  try {
    globalThis.localStorage?.setItem(PLAYER_KEY, String(name));
  } catch {
    /* private mode: the name is asked again next time */
  }
}

export function loadSave() {
  try {
    const raw = globalThis.sessionStorage?.getItem(SESSION_KEY);
    if (!raw) return null;
    const data = JSON.parse(raw);
    // v2 sessions are a deal plus an action list; anything else is stale.
    if (!Number.isInteger(data?.seed) || !Array.isArray(data?.steps)) return null;
    return data;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  try {
    globalThis.sessionStorage?.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    /* private mode / quota: the game still works, it just will not persist */
  }
}

export function clearSession() {
  try {
    globalThis.sessionStorage?.removeItem(SESSION_KEY);
  } catch {
    /* ignore */
  }
}
