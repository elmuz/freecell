/**
 * Application state and intent.
 *
 * Owns the server-authoritative game state, the current selection, the
 * settings/statistics and the saved session. No DOM access: the board and the
 * chrome subscribe to events, which keeps this layer unit-testable with a fake
 * API and a fake clock.
 */

import { api as realApi } from './api.js';
import {
  canMove,
  isWin,
  legalTargets,
  pileCards,
  samePile,
  smartTarget,
  stackLength,
} from './rules.js';
import {
  clearSession,
  loadPlayer,
  loadSave,
  loadSettings,
  loadStats,
  recordStart,
  recordWin,
  savePlayer,
  saveSession,
  saveSettings,
  saveStats,
} from './settings.js';

export class Store extends EventTarget {
  constructor({ api = realApi, settings = loadSettings(), stats = loadStats(), now = () => Date.now() } = {}) {
    super();
    this.api = api;
    this.settings = settings;
    this.stats = stats;
    this.now = now;
    this.state = null;
    this.selection = null;
    this.hintMove = null;
    this.busy = false;
    this.hasWon = false;
    this.startedAt = 0;
    this.stoppedAt = 0;
    this.message = '';
    this.saved = loadSave();

    // The stateless reference: which deal this is, and what was played on it.
    // Every request carries it, so the server never owns a board.
    this.seed = null;
    this.actions = [];
    this.redoStack = [];

    // Optional server-side memory. `recordsEnabled` is the server's answer,
    // cached once per page; everything below degrades to a no-op when false.
    this.recordsEnabled = false;
    this.seedHistory = null;
    this.recorded = null;
    this.player = loadPlayer();
    this.hintCount = 0;
    this.undoCount = 0;
  }

  /** `{seed, steps}` — the whole position, in the shape the API expects. */
  ref() {
    return { seed: this.seed, steps: this.actions };
  }

  // ---------------------------------------------------------------- lifecycle

  async boot() {
    const save = this.saved;
    if (save) {
      try {
        const state = await this.api.restore({ seed: save.seed, steps: save.steps });
        this.seed = state.seed;
        this.actions = state.steps || [];
        this.startedAt = this.now() - (save.elapsedMs || 0);
        this._setState(state, 'restore');
        this.emit('restored');
        return;
      } catch {
        /* stale or tampered save: fall through to a fresh deal */
        this.clearSession();
      }
    }
    await this.deal();
  }

  async deal(seed) {
    this.clearSession();
    const state = await this.api.deal(seed);
    this.seed = state.seed;
    this.actions = state.steps || [];
    this.redoStack = [];
    this.startedAt = this.now();
    this.stoppedAt = 0;
    this.hasWon = false;
    this.recorded = null;
    this.seedHistory = null;
    this.hintCount = 0;
    this.undoCount = 0;
    this.stats = recordStart(this.stats);
    this._setState(state, 'deal');
    this.emit('dealt', { seed: state.gameNumber });
    return state;
  }

  async restart() {
    const seed = this.state?.seed || this.state?.gameNumber;
    return this.deal(seed);
  }

  // ------------------------------------------------------------------- moves

  get autoPlay() {
    return this.settings.autoPlay;
  }

  async move(src, dst, numCards = 1, srcIndex = null) {
    if (this.busy || !this.state || this.hasWon) return false;
    if (!canMove(this.state, src, dst, numCards, srcIndex)) {
      this.emit('invalid', { src, dst, reason: 'Illegal move' });
      return false;
    }
    this.busy = true;
    this.emit('busy', { busy: true });
    try {
      const next = await this.api.move(
        this.ref(),
        {
          source_type: src.type,
          source_idx: src.index,
          target_type: dst.type,
          target_idx: dst.index,
          num_cards: numCards,
        },
        this.settings.autoPlay,
      );
      const steps = next.moves || [];
      this.actions = next.steps || [];
      this.redoStack = [];
      this._setState(next);
      this.emit('moved', { steps });
      return true;
    } catch (err) {
      this.emit('invalid', { src, dst, reason: err.message });
      return false;
    } finally {
      this.busy = false;
      this.emit('busy', { busy: false });
    }
  }

  async undo() {
    if (this.busy || !this.actions.length) return false;
    this.busy = true;
    try {
      const next = await this.api.undo(this.ref());
      this.actions = next.steps || [];
      this.undoCount += 1;
      if (next.undone) this.redoStack.push(next.undone);
      this._setState(next);
      this.emit('undone');
      return true;
    } catch (err) {
      this.emit('invalid', { reason: err.message });
      return false;
    } finally {
      this.busy = false;
    }
  }

  async redo() {
    if (this.busy || !this.redoStack.length) return false;
    const action = this.redoStack[this.redoStack.length - 1];
    this.busy = true;
    try {
      const next = await this.api.redo(this.ref(), action);
      this.redoStack.pop();
      this.actions = next.steps || [];
      this._setState(next);
      this.emit('redone');
      return true;
    } catch (err) {
      this.emit('invalid', { reason: err.message });
      return false;
    } finally {
      this.busy = false;
    }
  }

  async hint() {
    if (this.busy || !this.state) return null;
    try {
      const { move, message } = await this.api.hint(this.ref());
      this.hintMove = move || null;
      if (move) this.hintCount += 1;
      this.message = message || '';
      this.emit('hint', { move: this.hintMove, message: this.message });
      clearTimeout(this._hintTimer);
      this._hintTimer = setTimeout(() => {
        this.hintMove = null;
        this.emit('hint', { move: null, message: '' });
      }, 4000);
      return move;
    } catch (err) {
      this.emit('invalid', { reason: err.message });
      return null;
    }
  }

  // --------------------------------------------------------------- selection

  setSelection(selection) {
    this.selection = selection;
    this.emit('selection', { selection });
  }

  deselect() {
    if (!this.selection) return;
    this.selection = null;
    this.emit('selection', { selection: null });
  }

  isSelected(pile, cardIndex = null) {
    const sel = this.selection;
    if (!sel || !samePile(sel.pile, pile)) return false;
    if (cardIndex === null) return true;
    if (sel.pile.type !== 'tableau') return true;
    return cardIndex >= sel.cardIndex;
  }

  legalTargets() {
    const sel = this.selection;
    if (!sel || !this.state) return [];
    return legalTargets(this.state, sel.pile, sel.numCards, sel.cardIndex);
  }

  canDrop(pile) {
    return this.legalTargets().some((t) => samePile(t, pile));
  }

  /** A click on a card: complete a pending move, select, or smart-move. */
  clickCard(pile, cardIndex) {
    if (this.busy || !this.state) return;
    if (pile.type === 'foundation') {
      // Foundations are a destination only; clicking one does nothing.
      if (this.selection && canMove(this.state, this.selection.pile, pile, this.selection.numCards, this.selection.cardIndex)) {
        this.move(this.selection.pile, pile, this.selection.numCards, this.selection.cardIndex);
      }
      return;
    }
    const sel = this.selection;
    if (sel && !samePile(sel.pile, pile) && canMove(this.state, sel.pile, pile, sel.numCards, sel.cardIndex)) {
      this.move(sel.pile, pile, sel.numCards, sel.cardIndex);
      return;
    }
    // Clicking the card that is already selected deselects it, exactly like
    // Escape. Sending a card home is a deliberate gesture (double-click, or
    // Space), not the side effect of a second click.
    if (sel && samePile(sel.pile, pile) && sel.cardIndex === cardIndex) {
      this.deselect();
      return;
    }
    const cards = pileCards(this.state, pile);
    if (!cards.length) {
      this.clickPile(pile);
      return;
    }
    const numCards = pile.type === 'tableau' ? Math.max(1, stackLength(this.state, pile.index, cardIndex)) : 1;
    this.setSelection({ pile, cardIndex, numCards });
  }

  /** A click on empty space inside a pile. */
  clickPile(pile) {
    if (this.busy || !this.state) return;
    const sel = this.selection;
    if (sel && canMove(this.state, sel.pile, pile, sel.numCards, sel.cardIndex)) {
      this.move(sel.pile, pile, sel.numCards, sel.cardIndex);
      return;
    }
    this.deselect();
  }

  /** Double-click / second click: foundation, free cell, then best column. */
  smartMove(pile, cardIndex) {
    if (this.busy || !this.state) return;
    const cards = pileCards(this.state, pile);
    if (!cards.length) return;
    const numCards = pile.type === 'tableau' ? Math.max(1, stackLength(this.state, pile.index, cardIndex)) : 1;
    const dst = smartTarget(this.state, pile, numCards, cardIndex);
    if (!dst) {
      this.emit('invalid', { src: pile, reason: 'No move available for that card' });
      return;
    }
    this.move(pile, dst, numCards, cardIndex);
  }

  // ----------------------------------------------------------------- records

  /** Ask the server once per page whether it keeps records at all. */
  async loadRecords() {
    try {
      const status = await this.api.recordsStatus();
      this.recordsEnabled = Boolean(status?.enabled);
    } catch {
      this.recordsEnabled = false;
    }
    this.emit('records', { enabled: this.recordsEnabled });
    return this.recordsEnabled;
  }

  /** What the server remembers about the deal on the table (best effort). */
  async loadSeedHistory() {
    if (!this.recordsEnabled || !this.seed) {
      this.seedHistory = null;
      return null;
    }
    const seed = this.seed;
    try {
      const history = await this.api.seedHistory({ seed, name: this.player || null });
      // A slow answer for the previous deal must not label the new table.
      if (this.seed !== seed) return null;
      this.seedHistory = history;
      this.emit('seed-history', history);
      return history;
    } catch {
      // Records are a garnish: a failure must not touch the game or the status
      // bar, so there is nothing to do but forget the previous answer.
      this.seedHistory = null;
      return null;
    }
  }

  /** Offer the finished game to the server; the server decides if it counts. */
  async submitResult(name) {
    if (!this.recordsEnabled || !this.hasWon || this.busy) return null;
    this.busy = true;
    this.emit('busy', { busy: true });
    try {
      const result = await this.api.submitResult({
        name,
        seed: this.seed,
        steps: this.actions,
        elapsed_ms: this.elapsedMs(),
        hints_used: this.hintCount,
        undos: this.undoCount,
      });
      this.recorded = result;
      this.player = result?.player?.name || name;
      savePlayer(this.player);
      this.emit('player', { name: this.player });
      this.emit('recorded', result);
      return result;
    } catch (err) {
      this.emit('record-failed', { message: err.message });
      return null;
    } finally {
      this.busy = false;
      this.emit('busy', { busy: false });
    }
  }

  async loadLeaderboard(board = 'moves') {
    if (!this.recordsEnabled) return null;
    try {
      return await this.api.leaderboard(board);
    } catch {
      return null;
    }
  }

  async loadPlayerRecord(name = this.player) {
    if (!this.recordsEnabled || !name) return null;
    try {
      return await this.api.playerLookup(name);
    } catch {
      return null; // 404 for a name with no games is not an error worth showing
    }
  }

  setPlayer(name) {
    this.player = name;
    savePlayer(name);
    this.emit('player', { name });
  }

  // ---------------------------------------------------------------- settings

  toggleSetting(key) {
    this.settings = { ...this.settings, [key]: !this.settings[key] };
    saveSettings(this.settings);
    this.emit('settings', { settings: this.settings });
    return this.settings[key];
  }

  setSetting(key, value) {
    this.settings = { ...this.settings, [key]: value };
    saveSettings(this.settings);
    this.emit('settings', { settings: this.settings });
  }

  // ------------------------------------------------------------- time / misc

  elapsedMs() {
    if (!this.startedAt) return 0;
    return (this.stoppedAt || this.now()) - this.startedAt;
  }

  clearSession() {
    clearSession();
  }

  emit(type, detail = {}) {
    this.dispatchEvent(new CustomEvent(type, { detail }));
  }

  _setState(state, reason = 'update') {
    const wasWin = this.hasWon;
    // The undo flag is the server's (it owns the action list); redo is only
    // known here, because the undone action lives in the browser.
    state.canRedo = this.redoStack.length > 0;
    this.state = state;
    this.selection = null;
    this.hasWon = Boolean(state.win) || isWin(state);
    if (this.hasWon && !wasWin) {
      this.stoppedAt = this.now();
      this.stats = recordWin(this.stats);
      clearSession();
    }
    if (!this.hasWon) {
      saveSession({
        seed: this.seed,
        steps: this.actions,
        elapsedMs: this.elapsedMs(),
        savedAt: this.now(),
      });
    }
    this.emit('state', { state, reason });
    if (this.hasWon && !wasWin) this.emit('win', { state, stats: this.stats, elapsedMs: this.elapsedMs() });
  }
}

export { saveStats };
