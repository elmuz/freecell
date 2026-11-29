import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  cleanName,
  formatDuration,
  hasSeedHistory,
  movesLabel,
  nameProblem,
  placement,
  rankLabel,
  seedDetail,
  seedSummary,
} from '../core/records.js';
import { Store } from '../core/store.js';
import { card, emptyState } from './helpers.js';

const history = (overrides = {}) => ({
  seed: 617,
  plays: 3,
  players: 2,
  best: { player: 'Ada', moves: 88, timeMs: 200_000 },
  attempts: [],
  mine: { games: 2, bestMoves: 96, bestTimeMs: 300_000 },
  ...overrides,
});

test('names are trimmed, NFKC-normalised and case-preserving', () => {
  assert.equal(cleanName('  Ada\u00a0 Lovelace '), 'Ada Lovelace');
  assert.equal(nameProblem('Ada'), null);
  assert.equal(nameProblem('  '), 'Type a name to record your game.');
  assert.equal(nameProblem('x'.repeat(25)).startsWith('A name is at most'), true);
  assert.notEqual(nameProblem('Ada<script>'), null);
});

test('durations and move counts read like a scoreboard', () => {
  assert.equal(formatDuration(0), '0:00');
  assert.equal(formatDuration(90_000), '1:30');
  assert.equal(formatDuration(3_725_000), '1:02:05');
  assert.equal(movesLabel(1), '1 move');
  assert.equal(movesLabel(88), '88 moves');
});

test('ranks use the right ordinal suffix', () => {
  assert.equal(rankLabel(1), '1st');
  assert.equal(rankLabel(2), '2nd');
  assert.equal(rankLabel(3), '3rd');
  assert.equal(rankLabel(4), '4th');
  assert.equal(rankLabel(11), '11th');
  assert.equal(rankLabel(21), '21st');
  assert.equal(rankLabel(0), '');
});

test('the seed chip is short and hides when nothing is recorded', () => {
  assert.equal(hasSeedHistory(history()), true);
  assert.equal(seedSummary(history()), '3 games on record · best 88 moves (Ada)');
  assert.equal(seedSummary(history({ plays: 1 })), '1 game on record · best 88 moves (Ada)');
  assert.equal(seedSummary(history({ plays: 0, best: null })), '');
  assert.equal(seedSummary(null), '');
  assert.match(seedDetail(history()), /your best on this deal: 96 moves/);
});

test('placement explains rank without claiming more than the server said', () => {
  const result = {
    rank: 2,
    player: { id: 1, name: 'Bob' },
    result: { seed: 617, moves: 96 },
    seedBest: { player: 'Ada', moves: 88 },
  };
  assert.match(placement(result), /You are 2nd overall; this deal's best is 88 moves by Ada/);
  assert.equal(placement({ ...result, rank: 0 }), 'Recorded.');
});

/* ------------------------------- store wiring ------------------------------ */

function recordsApi({ enabled = true, failSubmit = false } = {}) {
  const calls = [];
  return {
    calls,
    api: {
      recordsStatus: async () => {
        calls.push(['status']);
        return { enabled };
      },
      seedHistory: async (body) => {
        calls.push(['seedHistory', body]);
        return history();
      },
      submitResult: async (body) => {
        calls.push(['submit', body]);
        if (failSubmit) throw new Error('records are unavailable');
        return {
          player: { id: 1, name: body.name },
          result: { id: 9, seed: body.seed, moves: body.steps.length, timeMs: body.elapsed_ms },
          duplicate: false,
          rank: 1,
          seedBest: { player: body.name, moves: body.steps.length, timeMs: body.elapsed_ms },
        };
      },
      leaderboard: async (board) => ({ board, rows: [] }),
      playerLookup: async (name) => ({ player: { name }, games: 1 }),
      deal: async () => ({
        ...emptyState(),
        tableau: [[card('spades', '9')]],
        seed: 617,
        gameNumber: 617,
        steps: [],
      }),
    },
  };
}

test('records are off until the server says otherwise', async () => {
  const fake = recordsApi({ enabled: false });
  const store = new Store({ api: fake.api, settings: { autoPlay: true }, stats: {}, now: () => 0 });
  await store.deal(617);
  assert.equal(await store.loadRecords(), false);
  assert.equal(await store.loadSeedHistory(), null);
  assert.equal(await store.submitResult('Ada'), null);
  assert.deepEqual(
    fake.calls.map(([name]) => name),
    ['status'],
  );
});

test('a recorded win posts the reference, the clock and the counters', async () => {
  let clock = 1_000;
  const fake = recordsApi();
  const store = new Store({
    api: fake.api,
    settings: { autoPlay: true },
    stats: {},
    now: () => clock,
  });
  await store.loadRecords();
  await store.deal(617);
  clock = 91_000;
  store.hasWon = true;
  store.actions = [{ move: { a: 1 }, auto: [] }, { move: { a: 2 }, auto: [] }];
  store.hintCount = 2;
  store.undoCount = 1;

  const result = await store.submitResult('Ada');
  assert.equal(result.rank, 1);
  const [, body] = fake.calls.find(([name]) => name === 'submit');
  assert.deepEqual(body, {
    name: 'Ada',
    seed: 617,
    steps: store.actions,
    elapsed_ms: 90_000,
    hints_used: 2,
    undos: 1,
  });
});

test('a failed submission is announced and does not throw', async () => {
  const fake = recordsApi({ failSubmit: true });
  const store = new Store({ api: fake.api, settings: { autoPlay: true }, stats: {}, now: () => 0 });
  await store.loadRecords();
  await store.deal(617);
  store.hasWon = true;
  const seen = [];
  store.addEventListener('record-failed', (e) => seen.push(e.detail.message));
  assert.equal(await store.submitResult('Ada'), null);
  assert.deepEqual(seen, ['records are unavailable']);
});

test('a new deal clears the previous seed history and counters', async () => {
  const fake = recordsApi();
  const store = new Store({ api: fake.api, settings: { autoPlay: true }, stats: {}, now: () => 0 });
  await store.loadRecords();
  await store.deal(617);
  store.hintCount = 3;
  store.undoCount = 2;
  store.recorded = { rank: 1 };
  await store.deal(618);
  assert.equal(store.hintCount, 0);
  assert.equal(store.undoCount, 0);
  assert.equal(store.recorded, null);
  assert.equal(store.seedHistory, null);
});
