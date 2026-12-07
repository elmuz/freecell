/**
 * The table: piles, cards, layout, FLIP animation and pointer drag.
 *
 * Design notes
 * - Plain DOM, no shadow roots. One board element, sixteen `.pile` boxes,
 *   one reusable element per card (52 total). Because card elements survive
 *   moves, FLIP animation is just "measure, re-position, animate the delta".
 * - Pointer Events only. Native HTML5 drag-and-drop is gone: it cannot be
 *   scripted reliably, ignores touch, and its drag image is not stylable.
 */

import { cardFace, cardLabel, pileAriaLabel, SUIT_GLYPH } from '../core/cards.js';
import { computeLayout } from '../core/layout.js';
import {
  FOUNDATION_OF,
  canMove,
  legalTargets,
  pileCards,
  samePile,
  stackLength,
  topCard,
} from '../core/rules.js';

const TYPES = ['freecell', 'foundation', 'tableau'];

const reducedMotion = () =>
  globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

export class Board {
  constructor({ host, store }) {
    this.host = host;
    this.store = store;
    this.cardEls = new Map();
    this.indexMap = new Map();
    this.pileEls = { freecell: [], foundation: [], tableau: [] };
    this.layout = null;
    this.selection = null;
    this.hint = null;
    this.drag = null;
    this.focus = null;
    this.dealToken = 0;
    // Rects captured when a drag is released: the FLIP animation must start
    // where the player let go, not where the card was picked up.
    this.dragRelease = null;
    // Last click, used to tell a deliberate double-click from two clicks.
    this.lastClick = null;
    this.dragTargets = null;
  }

  mount() {
    this.host.innerHTML = '';
    for (const type of TYPES) {
      const count = type === 'tableau' ? 8 : 4;
      for (let i = 0; i < count; i += 1) {
        const pile = document.createElement('div');
        pile.className = `pile pile-${type}`;
        pile.dataset.type = type;
        pile.dataset.index = String(i);
        pile.innerHTML = '<div class="slot"></div>';
        if (type === 'foundation') {
          pile.querySelector('.slot').textContent = SUIT_GLYPH[['hearts', 'diamonds', 'clubs', 'spades'][i]];
        }
        this.host.append(pile);
        this.pileEls[type].push(pile);
      }
    }
    this.dragLayer = document.createElement('div');
    this.dragLayer.className = 'drag-layer';
    this.host.append(this.dragLayer);

    this.host.addEventListener('pointerdown', (e) => this.onPointerDown(e));

    const onMove = (e) => this.onPointerMove(e);
    const onUp = (e) => this.onPointerUp(e);
    this.host.addEventListener('pointermove', onMove);
    this.host.addEventListener('pointerup', onUp);
    this.host.addEventListener('pointercancel', onUp);
  }

  // ---------------------------------------------------------------- rendering

  pileEl(pile) {
    return this.pileEls[pile.type]?.[pile.index] || null;
  }

  pileAt(el) {
    const pileEl = el?.closest?.('.pile');
    if (!pileEl || !this.host.contains(pileEl)) return null;
    return { type: pileEl.dataset.type, index: Number(pileEl.dataset.index) };
  }

  render(state, { animate = true, reason = 'update' } = {}) {
    if (!this.host.clientHeight) return;
    const before = animate && reason !== 'deal' && this.store.settings.animations && !reducedMotion()
      ? this.capture()
      : null;
    this.applyLayout(state);
    this.syncCards(state);
    this.paint(state);
    if (before) this.flip(before);
    if (reason === 'deal') this.dealAnimation(state);
  }

  resize() {
    if (!this.store.state) return;
    this.render(this.store.state, { animate: true, reason: 'resize' });
  }

  applyLayout(state) {
    const columnLengths = state.tableau.map((c) => c.length);
    // #table is the canvas, and it can grow taller than the visible board when
    // a fan runs out of compressible space. Measure the scroll viewport, not
    // the canvas, or the layout would feed its own previous height back in.
    const viewport = this.host.parentElement || this.host;
    const layout = computeLayout({
      vw: viewport.clientWidth,
      vh: viewport.clientHeight,
      columnLengths,
    });
    this.layout = layout;
    this.host.style.setProperty('--card-w', `${layout.cardW}px`);
    this.host.style.setProperty('--card-h', `${layout.cardH}px`);
    this.host.style.setProperty('--strip', `${layout.strip}px`);
    this.host.style.height = `${layout.boardH}px`;

    for (const type of TYPES) {
      this.pileEls[type].forEach((el, i) => {
        const pos = layout.piles[type][i];
        const count = type === 'tableau' ? columnLengths[i] : 1;
        const bottom = type === 'tableau' && layout.offsets[i]?.length
          ? layout.offsets[i][count - 1]
          : 0;
        const height = type === 'tableau' ? layout.cardH + bottom : layout.cardH;
        Object.assign(el.style, {
          left: `${pos.x}px`,
          top: `${pos.y}px`,
          width: `${layout.cardW}px`,
          height: `${height}px`,
        });
      });
    }
  }

  ensureCard(card) {
    let el = this.cardEls.get(card.id);
    if (el) return el;
    el = document.createElement('div');
    el.className = 'card';
    el.dataset.id = card.id;
    el.dataset.suit = card.suit;
    el.dataset.rank = card.rank;
    el.setAttribute('role', 'img');
    el.setAttribute('aria-label', cardLabel(card));
    el.innerHTML = cardFace(card);
    this.cardEls.set(card.id, el);
    return el;
  }

  syncCards(state) {
    const seen = new Set();
    for (const type of TYPES) {
      const piles = type === 'tableau' ? state.tableau : type === 'foundation' ? state.foundations : state.freeCells;
      piles.forEach((pile, index) => {
        const cards = type === 'freecell' ? (pile ? [pile] : []) : pile;
        const pileEl = this.pileEls[type][index];
        cards.forEach((card, cardIndex) => {
          const el = this.ensureCard(card);
          seen.add(card.id);
          this.indexMap.set(card.id, { pile: { type, index }, cardIndex });
          // Keep DOM order equal to stack order: cards are reused across deals
          // and moves, so appending only when the parent changes can leave a
          // pile's children out of order (wrong reading order, wrong :last-child).
          const wanted = pileEl.children[cardIndex + 1]; // slot is child 0
          if (wanted !== el) pileEl.insertBefore(el, wanted || null);
          // Only tableau columns fan out; a foundation and a free cell show a
          // single card face, with the rest of the pile tucked underneath.
          const offset = type === 'tableau'
            ? (this.layout.offsets[index]?.[cardIndex] ?? cardIndex * this.layout.strip)
            : 0;
          el.style.top = `${offset}px`;
          el.style.zIndex = String(cardIndex + 1);
          el.classList.remove('lifting');
        });
      });
    }
    for (const [id, el] of this.cardEls) {
      if (!seen.has(id)) el.remove();
    }
  }

  paint(state) {
    for (const type of TYPES) {
      const piles = type === 'tableau' ? state.tableau : type === 'foundation' ? state.foundations : state.freeCells;
      piles.forEach((pile, index) => {
        const cards = type === 'freecell' ? (pile ? [pile] : []) : pile;
        const el = this.pileEls[type][index];
        const top = cards.length ? cards[cards.length - 1] : null;
        el.classList.toggle('empty', cards.length === 0);
        el.setAttribute('role', 'group');
        el.setAttribute('aria-label', pileAriaLabel({ type, index }, cards.length, top));
        el.classList.remove('legal', 'hint-target', 'focused', 'drag-over');
      });
    }

    for (const el of this.cardEls.values()) {
      el.classList.remove('selected', 'hinted', 'focused', 'legal-target');
    }

    // Selection highlight (the picked-up stack stays gold).
    const legal = [];
    if (this.selection) {
      const { pile, cardIndex, numCards } = this.selection;
      const cards = pileCards(state, pile);
      const start = pile.type === 'tableau' ? cardIndex : 0;
      cards.slice(start, start + numCards).forEach((card) => {
        this.cardEls.get(card.id)?.classList.add('selected');
      });
      this.pileEl(pile)?.classList.add('focused');
      legal.push(...legalTargets(state, pile, numCards, cardIndex));
    }
    // While dragging, every legal landing stays lit, not just the hovered one.
    if (this.dragTargets) legal.push(...this.dragTargets);
    for (const target of legal) {
      this.pileEl(target)?.classList.add('legal');
      // An occupied pile hides its slot, so mark the card the selection would
      // land on: that is the glow the player actually needs to see.
      const top = topCard(state, target);
      if (top) this.cardEls.get(top.id)?.classList.add('legal-target');
    }

    if (this.hint?.move) {
      const src = { type: this.hint.move.source_type, index: this.hint.move.source_idx };
      const dst = { type: this.hint.move.target_type, index: this.hint.move.target_idx };
      (this.hint.move.card_ids || []).forEach((id) => this.cardEls.get(id)?.classList.add('hinted'));
      this.pileEl(dst)?.classList.add('hint-target');
      this.pileEl(src)?.classList.add('focused');
    }

    if (this.focus) {
      this.pileEl(this.focus.pile)?.classList.add('focused');
      const card = this.focus.pile.type === 'tableau'
        ? pileCards(state, this.focus.pile)[this.focus.cardIndex ?? -1]
        : topCard(state, this.focus.pile);
      if (card) this.cardEls.get(card.id)?.classList.add('focused');
    }
  }

  // ------------------------------------------------------------------- FLIP

  capture() {
    const rects = new Map();
    for (const [id, el] of this.cardEls) {
      if (!el.isConnected || el.classList.contains('lifting')) continue;
      const r = el.getBoundingClientRect();
      rects.set(id, { x: r.left, y: r.top });
    }
    return rects;
  }

  flip(before) {
    const release = this.dragRelease;
    this.dragRelease = null;
    if (!this.store.settings.animations || reducedMotion()) return;
    for (const [id, el] of this.cardEls) {
      // A dropped card starts from the release point; everything else starts
      // from wherever it was before this render.
      const prev = release?.get(id) || before.get(id);
      if (!prev || !el.isConnected) continue;
      const now = el.getBoundingClientRect();
      const dx = prev.x - now.left;
      const dy = prev.y - now.top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue;
      const duration = Math.min(420, 170 + Math.hypot(dx, dy) * 0.22);
      el.getAnimations().forEach((a) => a.cancel());
      el.animate(
        [
          { transform: `translate(${dx}px, ${dy}px)` },
          { transform: 'translate(0, 0)' },
        ],
        { duration, easing: 'cubic-bezier(.22,.68,.24,1)' },
      );
    }
  }

  dealAnimation(state) {
    if (!this.store.settings.animations || reducedMotion()) return;
    const token = ++this.dealToken;
    // Cards are mid-flight for a moment; block clicks so nobody grabs a card
    // at a position it no longer occupies.
    this.host.classList.add('animating');
    const animations = [];
    const release = () => this.host.classList.remove('animating');
    // Never trust a hand-computed duration: release on the last real animation
    // end, with a timer as the fallback if the animations were cancelled.
    clearTimeout(this._dealTimer);
    this._dealTimer = setTimeout(release, 1200);
    const hostRect = this.host.getBoundingClientRect();
    const deckX = hostRect.width / 2;
    const deckY = hostRect.height * 0.08;
    state.tableau.forEach((col, colIndex) => {
      col.forEach((card, rowIndex) => {
        const el = this.cardEls.get(card.id);
        if (!el || token !== this.dealToken) return;
        const r = el.getBoundingClientRect();
        const dx = deckX - (r.left - hostRect.left + r.width / 2);
        const dy = deckY - (r.top - hostRect.top + r.height / 2);
        animations.push(el.animate(
          [
            { transform: `translate(${dx}px, ${dy}px) rotate(${colIndex % 2 ? 4 : -4}deg)`, opacity: 0.4 },
            { transform: 'translate(0, 0) rotate(0deg)', opacity: 1 },
          ],
          // fill: 'backwards' keeps the first frame during the stagger delay,
          // but lets the animation detach once it ends. 'both' would leave 52
          // finished animations attached to the cards after every deal.
          { duration: 380, delay: rowIndex * 55 + colIndex * 12, easing: 'cubic-bezier(.2,.8,.25,1)', fill: 'backwards' },
        ));
      });
    });
    Promise.allSettled(animations.map((a) => a.finished)).then(release);
  }

  // ------------------------------------------------------------------- drag

  cardFromEvent(e) {
    const el = document.elementFromPoint(e.clientX, e.clientY);
    const cardEl = el?.closest?.('.card');
    if (!cardEl || !this.host.contains(cardEl)) return null;
    const info = this.indexMap.get(cardEl.dataset.id);
    if (!info) return null;
    return { el: cardEl, ...info };
  }

  onPointerDown(e) {
    if (e.button !== 0 || this.store.busy || this.host.classList.contains('animating')) return;
    const pointPile = this.targetPileAt(e);
    if (!pointPile) return;
    const found = this.cardFromEvent(e);
    if (!found) {
      // Empty pile (or the gap below a short column): a click here is a drop
      // target for the current selection, so track it like any other click.
      this.drag = {
        pointerId: e.pointerId,
        startX: e.clientX,
        startY: e.clientY,
        pile: pointPile,
        cardIndex: null,
        numCards: 0,
        active: false,
        clickOnly: true,
        targets: [],
      };
      this.host.setPointerCapture?.(e.pointerId);
      e.preventDefault();
      return;
    }
    const { pile, cardIndex, el } = found;
    const numCards = pile.type === 'tableau'
      ? stackLength(this.store.state, pile.index, cardIndex)
      : 1;
    if (pile.type === 'tableau' && numCards === 0) return; // invalid run: click only
    const rect = el.getBoundingClientRect();
    this.drag = {
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      pile,
      cardIndex,
      numCards,
      el,
      offsetX: e.clientX - rect.left,
      offsetY: e.clientY - rect.top,
      active: false,
      targets: [],
    };
    this.host.setPointerCapture?.(e.pointerId);
    e.preventDefault();
  }

  onPointerMove(e) {
    const drag = this.drag;
    if (!drag || e.pointerId !== drag.pointerId || drag.clickOnly) return;
    const dist = Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY);
    if (!drag.active && dist > 5) this.beginDrag(drag, e);
    if (!drag.active) return;
    this.positionLayer(e);
    this.updateDropTarget(e);
  }

  beginDrag(drag, e) {
    drag.active = true;
    this.lastClick = null;
    const state = this.store.state;
    drag.targets = legalTargets(state, drag.pile, drag.numCards, drag.cardIndex);
    const cards = pileCards(state, drag.pile).slice(
      drag.pile.type === 'tableau' ? drag.cardIndex : 0,
    );
    drag.stack = cards;
    for (const card of cards) this.cardEls.get(card.id)?.classList.add('lifting');

    this.dragLayer.innerHTML = '';
    const fallback = Math.max(6, Math.round(this.layout.cardH * 0.14));
    const offsets = drag.pile.type === 'tableau' ? (this.layout.offsets[drag.pile.index] || []) : [];
    const base = drag.pile.type === 'tableau'
      ? (offsets[drag.cardIndex] ?? drag.cardIndex * fallback)
      : 0;
    let lastTop = 0;
    cards.forEach((card, i) => {
      const cardIndex = drag.pile.type === 'tableau' ? drag.cardIndex + i : i;
      const top = drag.pile.type === 'tableau'
        ? (offsets[cardIndex] ?? cardIndex * fallback) - base
        : i * fallback;
      lastTop = top;
      const clone = this.cardEls.get(card.id).cloneNode(true);
      clone.classList.remove('lifting', 'selected', 'focused', 'hinted');
      clone.style.top = `${top}px`;
      clone.style.zIndex = String(i + 1);
      clone.style.left = '0px';
      this.dragLayer.append(clone);
    });
    this.dragLayer.style.width = `${this.layout.cardW}px`;
    this.dragLayer.style.height = `${this.layout.cardH + lastTop}px`;
    this.dragLayer.classList.add('visible');
    this.host.classList.add('dragging');
    this.positionLayer(e);
    // Set before deselect(): the resulting repaint must still show the targets.
    this.dragTargets = drag.targets;
    this.store.deselect();
    this.store.emit('drag-start', { pile: drag.pile, numCards: drag.numCards });
  }

  positionLayer(e) {
    const drag = this.drag;
    if (!drag?.active) return;
    const hostRect = this.host.getBoundingClientRect();
    drag.tx = e.clientX - drag.offsetX - hostRect.left;
    drag.ty = e.clientY - drag.offsetY - hostRect.top;
    // A gentle tilt makes the pickup read as "held", without hurting aim.
    this.dragLayer.style.transform = `translate(${drag.tx}px, ${drag.ty}px) rotate(1.2deg)`;
  }

  targetPileAt(e) {
    const el = document.elementFromPoint(e.clientX, e.clientY);
    const pileEl = el?.closest?.('.pile');
    if (!pileEl || !this.host.contains(pileEl)) return null;
    return { type: pileEl.dataset.type, index: Number(pileEl.dataset.index) };
  }

  updateDropTarget(e) {
    const target = this.targetPileAt(e);
    const drag = this.drag;
    for (const type of TYPES) this.pileEls[type].forEach((el) => el.classList.remove('drag-over', 'drag-bad'));
    if (!target) return;
    const ok = drag.targets.some((t) => samePile(t, target));
    const el = this.pileEl(target);
    if (!el) return;
    el.classList.add(ok ? 'drag-over' : 'drag-bad');
  }

  onPointerUp(e) {
    const drag = this.drag;
    if (!drag || e.pointerId !== drag.pointerId) return;
    this.drag = null;
    this.host.releasePointerCapture?.(e.pointerId);

    if (!drag.active) {
      if (drag.clickOnly) {
        this.setFocus(drag.pile, null);
        this.store.clickPile(drag.pile);
        return;
      }
      // Click, not a drag. Resolve the target under the pointer so a click on
      // a card's visible strip (not its centre) still hits the right card.
      const found = this.cardFromEvent(e);
      this.setFocusFromPoint(e);
      if (found) {
        const now = performance.now();
        const last = this.lastClick;
        const isDouble = Boolean(
          last &&
            now - last.time < 350 &&
            samePile(last.pile, found.pile) &&
            last.cardIndex === found.cardIndex,
        );
        this.lastClick = isDouble
          ? null
          : { pile: found.pile, cardIndex: found.cardIndex, time: now };
        if (isDouble) this.store.smartMove(found.pile, found.cardIndex);
        else this.store.clickCard(found.pile, found.cardIndex);
      } else {
        const pile = this.targetPileAt(e);
        if (pile) this.store.clickPile(pile);
        else this.store.deselect();
      }
      return;
    }

    const target = this.targetPileAt(e);
    if (target && samePile(target, drag.pile)) {
      this.finishDrag(false);
      return;
    }
    const ok = target && drag.targets.some((t) => samePile(t, target));
    if (ok) {
      this.dragRelease = this.releaseRects(drag);
      this.finishDrag(false, { keepLifted: true });
      this.store
        .move(drag.pile, target, drag.numCards, drag.cardIndex)
        .then((moved) => {
          // The server disagreed (should not happen, the rules are mirrored):
          // put the cards back rather than leaving them invisible.
          if (!moved) this.cancelRelease();
        });
    } else if (target) {
      this.snapBack(drag);
    } else {
      this.finishDrag(false);
    }
  }

  /** Card rects at the moment of release, in viewport coordinates. */
  releaseRects(drag) {
    const rects = new Map();
    if (!drag?.stack) return rects;
    // Drop the pickup tilt so the first animation frame lines up with the grid.
    this.dragLayer.style.transform = `translate(${drag.tx || 0}px, ${drag.ty || 0}px)`;
    const clones = [...this.dragLayer.children];
    drag.stack.forEach((card, i) => {
      const el = clones[i];
      if (!el) return;
      const r = el.getBoundingClientRect();
      rects.set(card.id, { x: r.left, y: r.top });
    });
    return rects;
  }

  cancelRelease() {
    this.dragRelease = null;
    for (const el of this.cardEls.values()) el.classList.remove('lifting');
  }

  snapBack(drag) {
    const first = drag.stack?.[0] ? this.cardEls.get(drag.stack[0].id) : null;
    const layer = this.dragLayer;
    const tx = drag.tx || 0;
    const ty = drag.ty || 0;
    if (first && this.store.settings.animations && !reducedMotion()) {
      const targetRect = first.getBoundingClientRect();
      const layerRect = layer.getBoundingClientRect();
      const nx = tx + (targetRect.left - layerRect.left);
      const ny = ty + (targetRect.top - layerRect.top);
      const anim = layer.animate(
        [
          { transform: `translate(${tx}px, ${ty}px) rotate(1.2deg)` },
          { transform: `translate(${nx}px, ${ny}px) rotate(0deg)` },
        ],
        { duration: 190, easing: 'cubic-bezier(.4,0,.6,1)' },
      );
      anim.onfinish = () => this.finishDrag(true);
    } else {
      this.finishDrag(true);
    }
  }

  finishDrag(shaking, { keepLifted = false } = {}) {
    this.dragTargets = null;
    this.host.classList.remove('dragging');
    this.dragLayer.classList.remove('visible');
    this.dragLayer.innerHTML = '';
    if (!keepLifted) {
      for (const el of this.cardEls.values()) el.classList.remove('lifting');
      this.dragRelease = null;
    }
    for (const type of TYPES) this.pileEls[type].forEach((el) => el.classList.remove('drag-over', 'drag-bad'));
    if (this.store.state) this.paint(this.store.state);
    if (shaking) {
      this.store.emit('invalid', {
        src: null,
        dst: null,
        reason: 'There is no legal place for that card there',
      });
    }
  }

  // ------------------------------------------------------------ focus / a11y

  setFocus(pile, cardIndex = null) {
    this.focus = { pile, cardIndex };
    if (this.store.state) this.paint(this.store.state);
  }

  setFocusFromPoint(e) {
    const found = this.cardFromEvent(e);
    if (found) this.focus = { pile: found.pile, cardIndex: found.cardIndex };
    else {
      const pile = this.targetPileAt(e);
      if (pile) this.focus = { pile, cardIndex: null };
    }
  }

  /** Arrow-key navigation across piles and card strips. */
  moveFocus(dx, dy) {
    const state = this.store.state;
    if (!state) return;
    const all = [];
    for (const type of TYPES) {
      const piles = type === 'tableau' ? state.tableau : type === 'foundation' ? state.foundations : state.freeCells;
      piles.forEach((pile, index) => {
        const cards = type === 'freecell' ? (pile ? [pile] : []) : pile;
        if (type === 'tableau') {
          cards.forEach((_, cardIndex) => all.push({ pile: { type, index }, cardIndex }));
        } else {
          all.push({ pile: { type, index }, cardIndex: cards.length ? 0 : null });
        }
      });
    }
    const nearest = (x, y) => all.reduce((best, cand) => {
      const el = this.pileEl(cand.pile);
      if (!el) return best;
      const r = el.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const cy = r.top + r.height / 2;
      const score = (cx - x) ** 2 + (cy - y) ** 2;
      return score < best.score ? { ...cand, score, cx, cy } : best;
    }, { score: Infinity });

    const anchor = this.focus
      ? this.pileEl(this.focus.pile)?.getBoundingClientRect()
      : null;
    const baseX = anchor ? anchor.left + anchor.width / 2 : 0;
    const baseY = anchor ? anchor.top + anchor.height / 2 : 0;
    const stepX = this.layout ? this.layout.colStride : 100;
    const stepY = this.layout ? this.layout.cardH * 0.5 : 70;
    const goalX = baseX + dx * stepX;
    const goalY = baseY + dy * stepY;

    const cand = nearest(goalX, goalY);
    if (cand.pile) this.setFocus(cand.pile, cand.cardIndex);
  }

  activateFocus(kind = 'select') {
    if (!this.focus) return false;
    const { pile, cardIndex } = this.focus;
    if (kind === 'smart') {
      const selected = this.store.selection;
      if (selected) this.store.smartMove(selected.pile, selected.cardIndex);
      else {
        const cards = pileCards(this.store.state, pile);
        if (cards.length) this.store.smartMove(pile, cards.length - 1);
      }
      return true;
    }
    if (cardIndex !== null) {
      this.store.clickCard(pile, cardIndex);
      return true;
    }
    // Enter on a focused pile picks up its top card; with a selection already
    // active it drops the selection there (clickCard handles both cases).
    const cards = pileCards(this.store.state, pile);
    if (cards.length) this.store.clickCard(pile, cards.length - 1);
    else this.store.clickPile(pile);
    return true;
  }

  syncSelection(selection) {
    this.selection = selection;
    if (this.store.state) this.paint(this.store.state);
  }

  syncHint(hint) {
    this.hint = hint;
    if (this.store.state) this.paint(this.store.state);
  }

  /** Foundation suit for an index, used by the chrome labels. */
  foundationSuit(index) {
    return Object.keys(FOUNDATION_OF).find((suit) => FOUNDATION_OF[suit] === index);
  }
}
