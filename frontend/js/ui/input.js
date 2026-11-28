/**
 * Keyboard bindings: Windows FreeCell shortcuts plus cursor navigation.
 */

const isTyping = (el) => {
  if (!el) return false;
  const tag = el.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable;
};

export function bindKeyboard({ store, board, chrome }) {
  document.addEventListener('keydown', (e) => {
    if (isTyping(e.target)) return;
    if (document.querySelector('dialog[open]')) return;
    const ctrl = e.ctrlKey || e.metaKey;

    if (ctrl && !e.altKey) {
      const key = e.key.toLowerCase();
      if (key === 'z' && !e.shiftKey) {
        e.preventDefault();
        store.undo();
      } else if (key === 'y' || (key === 'z' && e.shiftKey)) {
        e.preventDefault();
        store.redo();
      }
      return;
    }
    if (ctrl || e.altKey) return;

    switch (e.key) {
      case 'F2':
        e.preventDefault();
        store.deal();
        return;
      case 'F3':
        e.preventDefault();
        store.restart();
        return;
      case 'h':
      case 'H':
        e.preventDefault();
        store.hint();
        return;
      case '?':
        e.preventDefault();
        chrome.openHelp('keys');
        return;
      case 'Escape':
        e.preventDefault();
        store.deselect();
        return;
      case 'ArrowLeft':
        e.preventDefault();
        board.moveFocus(-1, 0);
        return;
      case 'ArrowRight':
        e.preventDefault();
        board.moveFocus(1, 0);
        return;
      case 'ArrowUp':
        e.preventDefault();
        board.moveFocus(0, -1);
        return;
      case 'ArrowDown':
        e.preventDefault();
        board.moveFocus(0, 1);
        return;
      case 'Enter':
        e.preventDefault();
        if (!board.activateFocus()) store.deselect();
        return;
      case ' ':
        // Send the selected card home / to the nearest pile or free cell.
        e.preventDefault();
        if (!board.activateFocus('smart')) store.deselect();
        return;
      default:
        break;
    }

    // 1-8 focus a column, a-d focus a free cell.
    if (/^[1-8]$/.test(e.key)) {
      e.preventDefault();
      board.setFocus({ type: 'tableau', index: Number(e.key) - 1 }, null);
      return;
    }
    const letter = e.key.toLowerCase();
    if (['a', 'b', 'c', 'd'].includes(letter)) {
      e.preventDefault();
      board.setFocus({ type: 'freecell', index: letter.charCodeAt(0) - 97 }, null);
    }
  });

  // The board is the focusable surface; grab focus when the user clicks it.
  document.getElementById('table')?.addEventListener('pointerdown', () => {
    document.getElementById('table')?.focus({ preventScroll: true });
  });
}
