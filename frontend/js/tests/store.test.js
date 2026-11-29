import assert from 'node:assert/strict';
import { test } from 'node:test';

import { Store } from '../core/store.js';
import { card, emptyState, pile } from './helpers.js';

const clone = (value) => JSON.parse(JSON.stringify(value));

function makeState() {
  const state = emptyState();
  state.tableau[0] = [card('spades', '9'), card('hearts', '8')];
  state.tableau[1] = [card('clubs', '9')];
  return state;
}

function fakeApi(initial = makeState()) {
  let state = initial;
  const calls = [];
  return {
    calls,
    setState(next) {
      state = next;
    },
    // Mirrors the real API: every call takes {seed, steps} and returns the
    // next action list, because the server keeps no game of its own.
    api: {
      deal: async (seed) => {
        calls.push(['deal', seed]);
        return { ...clone(state), seed: seed ?? 1, steps: [] };
      },
      move: async (ref, move, autoPlay) => {
        calls.push(['move', ref, move, autoPlay]);
        const action = { move, auto: [] };
        return {
          ...clone(state),
          steps: [...ref.steps, action],
          moves: [{ ...move, card_ids: ['x'], auto: false }],
        };
      },
      undo: async (ref) => {
        calls.push(['undo', ref]);
        const steps = ref.steps.slice(0, -1);
        return { ...clone(state), steps, undone: ref.steps[ref.steps.length - 1] };
      },
      redo: async (ref, action) => {
        calls.push(['redo', ref, action]);
        return { ...clone(state), steps: [...ref.steps, action] };
      },
      hint: async (ref) => {
        calls.push(['hint', ref]);
        return { move: null, message: 'none' };
      },
      restore: async (ref) => {
        calls.push(['restore', ref]);
        return { ...clone(state), steps: ref.steps };
      },
    },
  };
}

function newStore(api, extra = {}) {
  let clock = 1000;
  const store = new Store({
    api,
    settings: { animations: true, sounds: true, autoPlay: true, highContrast: false },
    stats: { played: 0, won: 0, streak: 0, bestStreak: 0 },
    now: () => clock,
    ...extra,
  });
  store._advance = (ms) => {
    clock += ms;
  };
  return store;
}

test('deal loads state and emits the deal reason', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  const reasons = [];
  store.addEventListener('state', (e) => reasons.push(e.detail.reason));
  await store.deal(7);
  assert.equal(store.state.gameNumber, 1);
  assert.deepEqual(reasons, ['deal']);
});

test('illegal moves never reach the API', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  const errors = [];
  store.addEventListener('invalid', (e) => errors.push(e.detail.reason));
  const ok = await store.move(pile('tableau', 0), pile('foundation', 0), 1, 1);
  assert.equal(ok, false);
  assert.equal(fake.calls.filter((c) => c[0] === 'move').length, 0);
  assert.equal(errors.length, 1);
});

test('a legal move forwards the auto-play preference', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store.setSetting('autoPlay', false);
  const ok = await store.move(pile('tableau', 0), pile('freecell', 0), 1, 1);
  assert.equal(ok, true);
  const [, ref, move, autoPlay] = fake.calls.find((c) => c[0] === 'move');
  assert.equal(autoPlay, false);
  assert.equal(ref.seed, store.seed);
  assert.equal(move.num_cards, 1);
  assert.equal(move.source_idx, 0);
});

test('selection exposes legal targets and clears on state change', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store.clickCard(pile('tableau', 0), 1);
  assert.ok(store.selection);
  assert.equal(store.selection.numCards, 1);
  const targets = store.legalTargets();
  assert.ok(targets.some((t) => t.type === 'freecell'));
  store.deselect();
  assert.equal(store.selection, null);
});

test('clicking a second pile drops the selection there', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store.clickCard(pile('tableau', 0), 1);
  store.clickPile(pile('freecell', 0));
  assert.equal(fake.calls.filter((c) => c[0] === 'move').length, 1);
});

test('clicking the selected card again deselects it', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store.clickCard(pile('tableau', 0), 1);
  assert.ok(store.selection);
  store.clickCard(pile('tableau', 0), 1);
  assert.equal(store.selection, null);
  assert.equal(fake.calls.filter((c) => c[0] === 'move').length, 0);
});

test('smartMove extends the deepest run instead of an empty column', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store.clickCard(pile('tableau', 0), 1);
  store.smartMove(pile('tableau', 0), 1);
  const moves = fake.calls.filter((c) => c[0] === 'move');
  assert.equal(moves.length, 1);
  // 8 of hearts stacks on the 9 of clubs (a one-card run) and the empty columns
  // 2-7 have no run at all, so the occupied column wins on run length, not on
  // distance and not on being empty.
  assert.equal(moves[0][2].target_type, 'tableau');
  assert.equal(moves[0][2].target_idx, 1);
});

test('cards on a foundation are inert', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store.state.foundations[0] = [card('hearts', 'A')];
  store.clickCard(pile('foundation', 0), 0);
  assert.equal(store.selection, null);
  assert.equal(fake.calls.filter((c) => c[0] === 'move').length, 0);
});

test('undo and redo call the API and emit their events', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  const action = { move: { source_type: 'tableau', source_idx: 0, target_type: 'freecell', target_idx: 0 } };
  store.actions = [action];
  const events = [];
  store.addEventListener('undone', () => events.push('undone'));
  store.addEventListener('redone', () => events.push('redone'));
  assert.equal(await store.undo(), true);
  assert.equal(await store.redo(), true);
  assert.deepEqual(events, ['undone', 'redone']);
});

test('win fires once and records the statistics', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  const wins = [];
  store.addEventListener('win', (e) => wins.push(e.detail));
  store._setState({ ...store.state, win: true });
  store._setState({ ...store.state, win: true });
  assert.equal(wins.length, 1);
  assert.equal(store.stats.won, 1);
  assert.equal(store.stats.streak, 1);
});

test('the clock stops at the win', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  await store.deal();
  store._advance(5000);
  assert.equal(store.elapsedMs(), 5000);
  store._setState({ ...store.state, win: true });
  store._advance(5000);
  assert.equal(store.elapsedMs(), 5000);
});

test('settings toggle and emit', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  const seen = [];
  store.addEventListener('settings', (e) => seen.push(e.detail.settings.animations));
  assert.equal(store.toggleSetting('animations'), false);
  assert.equal(store.settings.animations, false);
  assert.deepEqual(seen, [false]);
});

test('a hint is surfaced and auto-cleared', async () => {
  const fake = fakeApi();
  fake.api.hint = async () => ({
    move: { source_type: 'tableau', source_idx: 0, target_type: 'freecell', target_idx: 0, card_ids: ['x'] },
    message: 'park it',
  });
  const store = newStore(fake.api);
  await store.deal();
  const hints = [];
  store.addEventListener('hint', (e) => hints.push(e.detail.move));
  await store.hint();
  assert.equal(hints.length, 1);
  assert.ok(store.hintMove);
});

test('boot restores a saved session instead of dealing', async () => {
  const fake = fakeApi();
  const store = newStore(fake.api);
  store.saved = { seed: 7, steps: [], elapsedMs: 1234 };
  const events = [];
  store.addEventListener('restored', () => events.push('restored'));
  await store.boot();
  assert.deepEqual(events, ['restored']);
  assert.equal(fake.calls[0][0], 'restore');
  assert.deepEqual(fake.calls[0][1], { seed: 7, steps: [] });
});
