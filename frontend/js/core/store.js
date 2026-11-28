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
  loadSave,
  loadSettings,
  loadStats,
  recordStart,
  recordWin,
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
  }

  // ---------------------------------------------------------------- lifecycle

  async boot() {
    const save = this.saved;
    if (save?.state && !save.state.win) {
      try {
        const state = await this.api.restore({
          freeCells: save.state.freeCells,
          foundations: save.state.foundations,
          tableau: save.state.tableau,
          gameNumber: save.state.gameNumber || 0,
          seed: save.state.seed || 0,
        });
        this.startedAt = this.now() - (save.elapsedMs || 0);
        this._setState({ ...state, moveCount: 0 }, 'restore');
        this.emit('restored');
        return;
      } catch {
        /* stale save: fall through to a fresh deal */
      }
    }
    await this.deal();
  }

  async deal(seed) {
    this.clearSession();
    const state = await this.api.deal(seed);
    this.startedAt = this.now();
    this.stoppedAt = 0;
    this.hasWon = false;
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
      const next = await this.api.move({
        source_type: src.type,
        source_idx: src.index,
        target_type: dst.type,
        target_idx: dst.index,
        num_cards: numCards,
        auto_play: this.settings.autoPlay,
      });
      const steps = next.moves || [];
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
    if (this.busy || !this.state?.canUndo) return false;
    this.busy = true;
    try {
      this._setState(await this.api.undo());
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
    if (this.busy || !this.state?.canRedo) return false;
    this.busy = true;
    try {
      this._setState(await this.api.redo());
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
      const { move, message } = await this.api.hint();
      this.hintMove = move || null;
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
    this.state = state;
    this.selection = null;
    this.hasWon = Boolean(state.win) || isWin(state);
    if (this.hasWon && !wasWin) {
      this.stoppedAt = this.now();
      this.stats = recordWin(this.stats);
      clearSession();
    }
    if (!this.hasWon) {
      saveSession({ state, elapsedMs: this.elapsedMs(), savedAt: this.now() });
    }
    this.emit('state', { state, reason });
    if (this.hasWon && !wasWin) this.emit('win', { state, stats: this.stats, elapsedMs: this.elapsedMs() });
  }
}

export { saveStats };
