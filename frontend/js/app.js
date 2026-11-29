/**
 * App bootstrap: wire the store, the board and the chrome together.
 *
 * Nothing here touches game rules; it only translates events into rendering,
 * sound, status messages and screen-reader announcements.
 */

import { cardLabel } from './core/cards.js';
import { Store } from './core/store.js';
import { Board } from './ui/board.js';
import { Chrome } from './ui/chrome.js';
import { bindKeyboard } from './ui/input.js';
import { Sound } from './ui/sound.js';

const store = new Store();
const sound = new Sound(() => store.settings);
const board = new Board({ host: document.getElementById('table'), store });
const chrome = new Chrome({ store, board, sound });
const live = document.getElementById('live');

function announce(text) {
  if (!live) return;
  live.textContent = '';
  requestAnimationFrame(() => {
    live.textContent = text;
  });
}

function describeStep(step) {
  const card = step.card_ids?.[0];
  const label = card ? cardLabel({ suit: card.split('-')[0], rank: card.split('-')[1], color: 'black' }) : 'Card';
  const where = step.target_type === 'foundation'
    ? 'foundation'
    : step.target_type === 'freecell'
      ? `free cell ${step.target_idx + 1}`
      : `column ${step.target_idx + 1}`;
  return `${label} to ${where}`;
}

board.mount();
chrome.mount();
bindKeyboard({ store, board, chrome });

store.addEventListener('state', (e) => {
  board.render(e.detail.state, { reason: e.detail.reason || 'update' });
  chrome.update(e.detail.state);
  board.syncSelection(store.selection);
});

store.addEventListener('selection', (e) => board.syncSelection(e.detail.selection));

store.addEventListener('hint', (e) => {
  board.syncHint({ move: e.detail.move });
  if (e.detail.move) {
    chrome.setMessage(`Hint: ${describeStep(e.detail.move)}`, 'hint', 4000);
  } else {
    chrome.flash(e.detail.message || 'No move available.', 'warn');
  }
});

store.addEventListener('moved', (e) => {
  const steps = e.detail.steps || [];
  const userStep = steps[0];
  if (userStep) {
    const target = userStep.target_type;
    sound.play(target === 'foundation' ? 'foundation' : 'place');
    const extra = steps.length > 1 ? ` (+${steps.length - 1} auto)` : '';
    chrome.setMessage(`${describeStep(userStep)}${extra}`);
    announce(`${describeStep(userStep)}${extra}`);
  }
  if (store.state?.win) return;
});

store.addEventListener('dealt', (e) => {
  sound.play('deal');
  chrome.setMessage('New game dealt — good luck!');
  announce(`New game, number ${e.detail.seed}`);
  chrome.updateSeedHistory(null);
  store.loadSeedHistory();
});

store.addEventListener('restored', () => {
  chrome.setMessage('Resumed your saved game.');
  announce('Resumed your saved game');
  store.loadSeedHistory();
});

// Records are optional server-side: ask once, then let the menu and the status
// bar adapt. A server without records answers `{enabled: false}` and nothing
// below ever runs.
store.addEventListener('records', (e) => {
  if (!e.detail.enabled) return;
  chrome.refreshMenus();
  store.loadSeedHistory();
});

store.addEventListener('seed-history', (e) => chrome.updateSeedHistory(e.detail));

store.addEventListener('recorded', (e) => chrome.showRecorded(e.detail));
store.addEventListener('record-failed', (e) => chrome.showRecordError(e.detail.message));

store.addEventListener('invalid', (e) => {
  const reason = e.detail?.reason || 'Invalid move';
  chrome.flash(reason, 'error');
  chrome.shake();
  sound.play('invalid');
  announce(reason);
});

store.addEventListener('busy', (e) => {
  document.body.classList.toggle('busy', Boolean(e.detail.busy));
});

store.addEventListener('settings', () => {
  chrome.syncSettings();
  chrome.refreshMenus();
});

store.addEventListener('win', (e) => {
  chrome.showWin(e.detail);
  sound.play('win');
  announce('You win!');
});

store.addEventListener('drag-start', () => {
  chrome.setMessage('Drop the card on a highlighted pile.');
});

let resizeTimer = null;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => board.resize(), 90);
});

// Prevent the browser's native context menu on the table; a right-click sends
// a card to the foundation or a free cell, as in Windows FreeCell.
document.getElementById('table')?.addEventListener('contextmenu', (e) => {
  e.preventDefault();
  const cardEl = e.target.closest?.('.card');
  if (!cardEl || !store.state) return;
  const info = board.indexMap.get(cardEl.dataset.id);
  if (!info || info.pile.type === 'foundation') return;
  store.smartMove(info.pile, info.cardIndex);
});

store.boot().then(() => store.loadRecords()).catch((err) => {
  chrome.setMessage(`Cannot start the game: ${err.message}`, 'error');
});

// Expose a tiny debug handle for the visual harness and the console.
globalThis.freecell = { store, board, chrome };
