/**
 * Window chrome: menu bar, toolbar, status bar and dialogs.
 *
 * Modelled on Windows FreeCell: a small menu bar, a row of action buttons,
 * and a status bar that always shows the game number, the move count and the
 * elapsed time.
 */

import {
  BOARDS,
  cleanName,
  formatDuration,
  movesLabel,
  nameProblem,
  placement,
  seedDetail,
  seedSummary,
} from '../core/records.js';

const TIME_ZERO = '0:00';

function formatTime(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = String(text);
  return node;
}

/** A plain table built from text nodes: names are user data, never markup. */
function table(head, rows, className = 'records') {
  const node = el('table', className);
  const headRow = document.createElement('tr');
  for (const cell of head) headRow.append(el('th', null, cell));
  const thead = document.createElement('thead');
  thead.append(headRow);
  const tbody = document.createElement('tbody');
  for (const row of rows) {
    const tr = document.createElement('tr');
    for (const cell of row) tr.append(el('td', null, cell));
    tbody.append(tr);
  }
  node.append(thead, tbody);
  return node;
}

function debounce(fn, wait) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

export class Chrome {
  constructor({ store, board, sound }) {
    this.store = store;
    this.board = board;
    this.sound = sound;
    this.menus = [];
    this.checkRefreshers = [];
    this.messageTimer = null;
    this.recordBoard = 'moves';
  }

  mount() {
    this.gameChip = document.getElementById('chip-game');
    this.movesChip = document.getElementById('chip-moves');
    this.timeChip = document.getElementById('chip-time');
    this.statusMsg = document.getElementById('status-msg');
    this.toolbar = document.getElementById('toolbar');
    this.menubar = document.getElementById('menubar');
    this.seedChip = document.getElementById('chip-seed');
    this.recordPanel = document.getElementById('win-record');
    this.recordName = document.getElementById('record-name');
    this.recordSave = document.getElementById('record-save');
    this.recordSkip = document.getElementById('record-skip');
    this.recordStatus = document.getElementById('record-status');
    this.recordsTabs = [...document.querySelectorAll('#records-tabs [data-board]')];

    this.buildMenus();
    this.buildToolbar();
    this.bindDialogs();

    document.addEventListener('click', (e) => {
      if (!e.target.closest?.('.menu')) this.closeMenus();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') this.closeMenus();
    });

    this.timer = setInterval(() => this.renderTime(), 500);
    this.renderTime();
    this.setMessage('Dealing a new game…');
  }

  // ------------------------------------------------------------------- menus

  menu(label, items) {
    const wrap = document.createElement('div');
    wrap.className = 'menu';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'menu-button';
    button.textContent = label;
    button.setAttribute('aria-haspopup', 'true');
    button.setAttribute('aria-expanded', 'false');
    const list = document.createElement('div');
    list.className = 'menu-list';
    list.setAttribute('role', 'menu');

    const close = () => {
      wrap.classList.remove('open');
      button.setAttribute('aria-expanded', 'false');
    };
    this.menus.push({ wrap, close });

    for (const item of items) {
      if (item.separator) {
        const sep = document.createElement('div');
        sep.className = 'menu-sep';
        list.append(sep);
        continue;
      }
      const entry = document.createElement('button');
      entry.type = 'button';
      entry.className = 'menu-item';
      entry.setAttribute('role', 'menuitem');
      entry.innerHTML = `<span class="check">${item.checked ? '\u2713' : ''}</span><span class="label">${item.label}</span>${item.hint ? `<span class="hint">${item.hint}</span>` : ''}`;
      if (item.key) this.checkRefreshers.push({ key: item.key, check: entry.querySelector('.check') });
      entry.addEventListener('click', () => {
        if (item.keepOpen) {
          item.action();
          // Re-read the checkmarks in place: rebuilding the menu here would
          // close it under the pointer, which is exactly what a toggle menu
          // must not do.
          this.syncChecks();
          return;
        }
        close();
        item.action();
      });
      list.append(entry);
    }

    button.addEventListener('click', (e) => {
      e.stopPropagation();
      const open = wrap.classList.contains('open');
      this.closeMenus();
      if (!open) {
        wrap.classList.add('open');
        button.setAttribute('aria-expanded', 'true');
      }
    });

    wrap.append(button, list);
    this.menubar.append(wrap);
    return wrap;
  }

  closeMenus() {
    for (const menu of this.menus) menu.close();
  }

  buildMenus() {
    const s = this.store.settings;
    this.menu('Game', [
      { label: 'New game', hint: 'F2', action: () => this.store.deal() },
      { label: 'Restart this deal', hint: 'F3', action: () => this.store.restart() },
      { label: 'Select game…', action: () => this.openDialog('dlg-select') },
      { separator: true },
      { label: 'Undo', hint: 'Ctrl+Z', action: () => this.store.undo() },
      { label: 'Redo', hint: 'Ctrl+Y', action: () => this.store.redo() },
      { separator: true },
      { label: 'Statistics…', action: () => this.openStats() },
      ...(this.store.recordsEnabled
        ? [{ label: 'Records…', action: () => this.openRecords() }]
        : []),
    ]);
    this.menu('Options', [
      {
        label: 'Auto-play safe cards',
        checked: s.autoPlay,
        keepOpen: true,
        action: () => this.store.toggleSetting('autoPlay'),
        key: 'autoPlay',
      },
      {
        label: 'Animations',
        checked: s.animations,
        keepOpen: true,
        action: () => this.store.toggleSetting('animations'),
        key: 'animations',
      },
      {
        label: 'Sounds',
        checked: s.sounds,
        keepOpen: true,
        action: () => this.playTestSound(),
        key: 'sounds',
      },
      {
        label: 'High contrast',
        checked: s.highContrast,
        keepOpen: true,
        action: () => this.store.toggleSetting('highContrast'),
        key: 'highContrast',
      },
      ...(this.store.recordsEnabled
        ? [
            {
              label: 'Ask before recording a result',
              checked: s.askToRecord !== false,
              keepOpen: true,
              action: () => this.store.toggleSetting('askToRecord'),
              key: 'askToRecord',
            },
          ]
        : []),
    ]);
    this.menu('Help', [
      { label: 'How to play', action: () => this.openDialog('dlg-help') },
      { label: 'Keyboard shortcuts', hint: '?', action: () => this.openHelp('keys') },
      { label: 'About FreeCell', action: () => this.openHelp('about') },
    ]);
  }

  refreshMenus() {
    for (const menu of this.menus) menu.close();
    this.menubar.innerHTML = '';
    this.menus = [];
    this.checkRefreshers = [];
    this.buildMenus();
  }

  syncChecks() {
    for (const { key, check } of this.checkRefreshers) {
      check.textContent = this.store.settings[key] ? '\u2713' : '';
    }
  }

  playTestSound() {
    const enabled = this.store.toggleSetting('sounds');
    if (enabled) this.sound?.play('place');
  }

  // ----------------------------------------------------------------- toolbar

  buildToolbar() {
    this.toolbar.innerHTML = '';
    const make = (label, key, action, className = 'btn') => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = className;
      b.dataset.action = action;
      b.innerHTML = `${label}${key ? `<kbd>${key}</kbd>` : ''}`;
      b.addEventListener('click', () => this.runAction(action));
      this.toolbar.append(b);
      return b;
    };
    this.buttons = {
      deal: make('New game', 'F2', 'deal'),
      restart: make('Restart', 'F3', 'restart'),
      undo: make('Undo', 'Ctrl+Z', 'undo'),
      redo: make('Redo', 'Ctrl+Y', 'redo'),
      hint: make('Hint', 'H', 'hint'),
    };
    const auto = document.createElement('button');
    auto.type = 'button';
    auto.className = 'btn toggle';
    auto.dataset.action = 'autoplay';
    auto.setAttribute('aria-pressed', String(this.store.settings.autoPlay));
    auto.innerHTML = `<span class="dot"></span>Auto-play`;
    auto.addEventListener('click', () => {
      this.store.toggleSetting('autoPlay');
      this.syncSettings();
    });
    this.toolbar.append(auto);
    this.autoButton = auto;
    this.syncSettings();
  }

  syncSettings() {
    const s = this.store.settings;
    document.body.classList.toggle('high-contrast', s.highContrast);
    if (this.autoButton) this.autoButton.setAttribute('aria-pressed', String(s.autoPlay));
  }

  runAction(action) {
    if (action === 'hint') return this.store.hint();
    return this.store[action]?.();
  }

  // ------------------------------------------------------------------ status

  update(state) {
    if (!state) return;
    this.gameChip.textContent = `Game #${state.gameNumber || '—'}`;
    document.title = state.gameNumber ? `FreeCell — Game #${state.gameNumber}` : 'FreeCell';
    this.movesChip.textContent = `Moves ${state.moveCount ?? 0}`;
    if (this.buttons) {
      this.buttons.undo.disabled = !state.canUndo;
      this.buttons.redo.disabled = !state.canRedo;
      this.buttons.hint.disabled = Boolean(state.win);
    }
  }

  renderTime() {
    if (!this.timeChip) return;
    this.timeChip.textContent = formatTime(this.store.elapsedMs());
  }

  setMessage(text, kind = 'info', timeout = 0) {
    if (!this.statusMsg) return;
    clearTimeout(this.messageTimer);
    this.statusMsg.textContent = text;
    this.statusMsg.dataset.kind = kind;
    if (timeout) {
      this.messageTimer = setTimeout(() => {
        this.statusMsg.textContent = 'Ready';
        this.statusMsg.dataset.kind = 'info';
      }, timeout);
    }
  }

  flash(text, kind = 'info') {
    this.setMessage(text, kind, 2400);
  }

  shake() {
    const boardHost = document.getElementById('board-host');
    boardHost.classList.remove('shake');
    void boardHost.offsetWidth;
    boardHost.classList.add('shake');
    setTimeout(() => boardHost.classList.remove('shake'), 420);
  }

  // ----------------------------------------------------------------- dialogs

  bindDialogs() {
    this.dlgWin = document.getElementById('dlg-win');
    this.dlgSelect = document.getElementById('dlg-select');
    this.dlgStats = document.getElementById('dlg-stats');
    this.dlgHelp = document.getElementById('dlg-help');
    this.dlgRecords = document.getElementById('dlg-records');
    this.recordsBody = document.getElementById('records-body');

    document.getElementById('win-new')?.addEventListener('click', () => {
      this.dlgWin.close();
      this.store.deal();
    });
    document.getElementById('win-close')?.addEventListener('click', () => this.dlgWin.close());

    document.getElementById('select-play')?.addEventListener('click', () => {
      const raw = document.getElementById('select-input').value.trim();
      const number = Number.parseInt(raw, 10);
      this.dlgSelect.close();
      if (Number.isFinite(number) && number > 0) this.store.deal(number);
    });
    document.getElementById('select-random')?.addEventListener('click', () => {
      this.dlgSelect.close();
      this.store.deal();
    });
    this.dlgSelect?.addEventListener('show', () => {
      document.getElementById('select-input').value = String(this.store.state?.gameNumber || '');
    });
    this.recordSave?.addEventListener('click', () => this.submitRecord());
    this.recordName?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        this.submitRecord();
      }
    });
    this.recordSkip?.addEventListener('click', () => {
      if (this.recordPanel) this.recordPanel.hidden = true;
    });
    for (const button of this.recordsTabs || []) {
      button.addEventListener('click', () => this.showBoard(button.dataset.board));
    }
    for (const dialog of [this.dlgWin, this.dlgSelect, this.dlgStats, this.dlgHelp, this.dlgRecords]) {
      dialog?.addEventListener('click', (e) => {
        if (e.target === dialog) dialog.close();
      });
    }
    document.querySelectorAll('[data-close]').forEach((button) => {
      button.addEventListener('click', () => button.closest('dialog')?.close());
    });
  }

  openDialog(id) {
    const dialog = document.getElementById(id);
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
    if (dialog === this.dlgSelect) {
      const input = document.getElementById('select-input');
      input.value = String(this.store.state?.gameNumber || '');
      input.select();
    }
  }

  // ----------------------------------------------------------------- records

  /** Status-bar chip: what the server remembers about the deal on the table. */
  updateSeedHistory(history) {
    if (!this.seedChip) return;
    const summary = seedSummary(history);
    this.seedChip.hidden = !summary;
    this.seedChip.textContent = summary;
    this.seedChip.title = seedDetail(history);
  }

  /** The win dialog offers to record; when records are off, say nothing. */
  prepareRecord() {
    if (!this.recordPanel) return;
    if (!this.store.recordsEnabled) {
      this.recordPanel.hidden = true;
      return;
    }
    const known = this.store.player || '';
    if (this.recordName) {
      this.recordName.value = known;
      this.recordName.disabled = false;
    }
    if (this.recordSkip) this.recordSkip.hidden = false;
    if (this.recordStatus) this.recordStatus.textContent = '';
    if (this.recordSave) this.recordSave.disabled = false;
    this.recordPanel.hidden = false;
    // Known name + "don't ask" means silent submission; a first-time player is
    // always asked, because a name is the one thing the browser cannot guess.
    if (known && this.store.settings.askToRecord === false) {
      this.recordPanel.hidden = true;
      this.submitRecord(known);
      return;
    }
    if (this.recordName) this.recordName.focus();
  }

  async submitRecord(raw = this.recordName?.value) {
    const name = cleanName(raw);
    const problem = nameProblem(name);
    if (problem) {
      if (this.recordStatus) this.recordStatus.textContent = problem;
      return;
    }
    if (this.recordSave) this.recordSave.disabled = true;
    if (this.recordStatus) this.recordStatus.textContent = 'Recording…';
    const result = await this.store.submitResult(name);
    if (result) return; // the `recorded` event paints the outcome
    if (this.recordStatus) this.recordStatus.textContent = 'Could not record: records are unavailable.';
    if (this.recordSave) this.recordSave.disabled = false;
  }

  showRecorded(result) {
    if (this.recordStatus) this.recordStatus.textContent = placement(result);
    if (this.recordSave) this.recordSave.disabled = true;
    if (this.recordName) this.recordName.disabled = true;
    if (this.recordSkip) this.recordSkip.hidden = true;
    if (this.seedChip && result.seedBest) {
      this.seedChip.hidden = false;
      this.seedChip.textContent = `best ${movesLabel(result.seedBest.moves)} (${result.seedBest.player})`;
      this.seedChip.title = `Deal #${result.result.seed}: best ${movesLabel(result.seedBest.moves)} by ${result.seedBest.player}`;
    }
    this.flash(`Recorded ${movesLabel(result.result.moves)}.`, 'info');
  }

  showRecordError(message) {
    if (this.recordStatus) this.recordStatus.textContent = message;
    if (this.recordSave) this.recordSave.disabled = false;
  }

  async openRecords() {
    if (!this.store.recordsEnabled) return;
    if (this.recordName) this.recordName.disabled = false;
    if (this.recordSkip) this.recordSkip.hidden = false;
    this.openDialog('dlg-records');
    await this.showBoard(this.recordBoard || 'moves');
  }

  async showBoard(board = 'moves') {
    this.recordBoard = board;
    for (const button of this.recordsTabs || []) {
      button.setAttribute('aria-pressed', String(button.dataset.board === board));
    }
    if (!this.recordsBody) return;
    this.recordsBody.replaceChildren(el('p', 'muted', 'Loading…'));
    if (board === 'me') {
      const summary = await this.store.loadPlayerRecord();
      this.recordsBody.replaceChildren(...this.renderPlayer(summary));
      return;
    }
    const data = await this.store.loadLeaderboard(board);
    if (!data) {
      this.recordsBody.replaceChildren(el('p', 'muted', 'Records are unavailable right now.'));
      return;
    }
    this.recordsBody.replaceChildren(...this.renderBoard(data));
  }

  renderBoard(data) {
    if (!data.rows?.length) {
      return [el('p', 'muted', 'No games recorded yet. Win one and sign it.')];
    }
    const rows = data.rows.map((row) =>
      data.board === 'games'
        ? [`#${row.rank}`, row.player, `${row.games}`, movesLabel(row.bestMoves)]
        : [`#${row.rank}`, row.player, movesLabel(row.moves), `Deal #${row.seed}`, formatDuration(row.timeMs)],
    );
    const head =
      data.board === 'games'
        ? ['Rank', 'Player', 'Games', 'Best']
        : ['Rank', 'Player', 'Moves', 'Deal', 'Time'];
    return [table(head, rows, 'records')];
  }

  renderPlayer(summary) {
    if (!summary) {
      const known = this.store.player;
      return [
        el(
          'p',
          'muted',
          known ? `No recorded games under “${known}” yet.` : 'Type your name when you win a game to start your record.',
        ),
      ];
    }
    const rows = summary.recent.map((game) => [
      `Deal #${game.seed}`,
      movesLabel(game.moves),
      formatDuration(game.timeMs),
      new Date(game.createdAt * 1000).toLocaleDateString(),
    ]);
    return [
      el('p', 'records-summary', `${summary.player.name}: ${summary.games} games, best ${movesLabel(summary.bestMoves)}`),
      table(['Deal', 'Moves', 'Time', 'When'], rows, 'records'),
    ];
  }

  openStats() {
    const s = this.store.stats;
    const rate = s.played ? Math.round((s.won / s.played) * 100) : 0;
    const body = document.getElementById('stats-body');
    if (body) {
      body.innerHTML = `
        <dl class="stats">
          <div><dt>Games played</dt><dd>${s.played}</dd></div>
          <div><dt>Games won</dt><dd>${s.won}</dd></div>
          <div><dt>Win rate</dt><dd>${rate}%</dd></div>
          <div><dt>Current streak</dt><dd>${s.streak}</dd></div>
          <div><dt>Best streak</dt><dd>${s.bestStreak}</dd></div>
        </dl>
        <p class="muted">Statistics are stored locally in this browser.</p>`;
    }
    this.openDialog('dlg-stats');
  }

  openHelp(section = 'keys') {
    const body = document.getElementById('help-body');
    if (!body) return this.openDialog('dlg-help');
    if (section === 'about') {
      body.innerHTML = `
        <p><strong>FreeCell</strong> — the classic 52-card patience game, in the browser.</p>
        <p class="muted">FastAPI rules engine, vanilla JavaScript table, no build step and no
        external assets. Every deal is reproducible from its game number.</p>`;
    } else {
      body.innerHTML = `
        <table class="shortcuts">
          <tr><th>F2</th><td>New game</td></tr>
          <tr><th>F3</th><td>Restart this deal</td></tr>
          <tr><th>Ctrl+Z</th><td>Undo (one full action, auto-play included)</td></tr>
          <tr><th>Ctrl+Y / Ctrl+Shift+Z</th><td>Redo</td></tr>
          <tr><th>H</th><td>Hint: highlight a recommended move</td></tr>
          <tr><th>Arrows</th><td>Move the focus cursor</td></tr>
          <tr><th>Enter</th><td>Pick up, or drop on the focused pile</td></tr>
          <tr><th>Space</th><td>Send the selected card home (foundation, then pile, then free cell)</td></tr>
          <tr><th>1–8</th><td>Focus a tableau column</td></tr>
          <tr><th>A–D</th><td>Focus a free cell</td></tr>
          <tr><th>Esc</th><td>Cancel the current selection</td></tr>
          <tr><th>?</th><td>This help</td></tr>
        </table>
        <p class="muted">Mouse: click a card (legal landings light up), click a destination to
        move, click the card or the table again to cancel. Double-click to send it home, drag a
        stack, or right-click to send a card to a free cell or foundation.</p>`;
    }
    this.openDialog('dlg-help');
  }

  showWin({ stats, elapsedMs }) {
    const body = document.getElementById('win-stats');
    if (body) {
      const minutes = Math.max(1, Math.round(elapsedMs / 60000));
      const moves = this.store.state?.moveCount ?? 0;
      body.innerHTML = `Game <strong>#${this.store.state?.gameNumber ?? '—'}</strong> solved in
        <strong>${moves} move${moves === 1 ? '' : 's'}</strong> and about
        <strong>${minutes} minute${minutes === 1 ? '' : 's'}</strong>.<br>
        <span class="muted">Won ${stats.won} of ${stats.played} games.</span>`;
    }
    this.openDialog('dlg-win');
    this.prepareRecord();
    this.setMessage('You win!', 'win');
  }
}

export { formatTime, debounce };
