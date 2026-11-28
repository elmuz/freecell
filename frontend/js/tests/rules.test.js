import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  FOUNDATION_OF,
  canMove,
  canPlaceOnTableau,
  isWin,
  legalTargets,
  moveCapacity,
  pileCards,
  smartTarget,
  stackLength,
  topRunLength,
} from '../core/rules.js';
import { card, emptyState, pile } from './helpers.js';

test('foundation ownership follows the backend suit order', () => {
  assert.equal(FOUNDATION_OF.hearts, 0);
  assert.equal(FOUNDATION_OF.diamonds, 1);
  assert.equal(FOUNDATION_OF.clubs, 2);
  assert.equal(FOUNDATION_OF.spades, 3);
});

test('tableau stacks must be descending and alternate colour', () => {
  const state = emptyState();
  state.tableau[0] = [card('spades', '9'), card('hearts', '8'), card('clubs', '7')];
  assert.equal(stackLength(state, 0, 0), 3);
  assert.equal(stackLength(state, 0, 1), 2);

  state.tableau[1] = [card('spades', '9'), card('clubs', '8')]; // same colour
  assert.equal(stackLength(state, 1, 0), 0);

  state.tableau[2] = [card('spades', '9'), card('hearts', '8'), card('diamonds', '5')];
  assert.equal(stackLength(state, 2, 0), 0);
  assert.equal(stackLength(state, 2, 2), 1);
});

test('a card may only land on the opposite colour, one rank higher', () => {
  assert.equal(canPlaceOnTableau(card('hearts', '7'), card('spades', '8')), true);
  assert.equal(canPlaceOnTableau(card('hearts', '7'), card('diamonds', '8')), false);
  assert.equal(canPlaceOnTableau(card('hearts', '7'), card('spades', '9')), false);
  assert.equal(canPlaceOnTableau(card('hearts', '7'), null), true);
});

test('capacity is (free cells + 1) * 2^empty columns, excluding src and dst', () => {
  const state = emptyState();
  state.tableau[0] = [card('spades', '9'), card('hearts', '8')];
  // Columns 2-7 are empty (6); the destination column 1 is excluded.
  assert.equal(moveCapacity(state, pile('tableau', 0), pile('tableau', 1)), (4 + 1) * 2 ** 6);
  state.freeCells[0] = card('clubs', '2');
  assert.equal(moveCapacity(state, pile('tableau', 0), pile('tableau', 1)), 4 * 2 ** 6);
});

test('stack moves are rejected when they exceed capacity', () => {
  const state = emptyState();
  // One empty column (the destination), two free cells used.
  state.freeCells[0] = card('clubs', '2');
  state.freeCells[1] = card('diamonds', '2');
  state.tableau[0] = [
    card('spades', '9'),
    card('hearts', '8'),
    card('clubs', '7'),
    card('diamonds', '6'),
    card('spades', '5'),
  ];
  // Fill every other column so only the destination (3) is empty.
  for (const i of [1, 2, 4, 5, 6, 7]) state.tableau[i] = [card('hearts', 'K')];
  // free=2 -> (2+1) * 2^0 = 3 cards may move.
  assert.equal(canMove(state, pile('tableau', 0), pile('tableau', 3), 5, 0), false);
  assert.equal(canMove(state, pile('tableau', 0), pile('tableau', 3), 3, 2), true);
});

test('foundations only accept their own suit, in order, starting with the ace', () => {
  const state = emptyState();
  state.tableau[0] = [card('hearts', '2')];
  assert.equal(canMove(state, pile('tableau', 0), pile('foundation', 0), 1, 0), false);
  assert.equal(canMove(state, pile('tableau', 0), pile('foundation', 1), 1, 0), false);

  state.tableau[0] = [card('hearts', 'A')];
  assert.equal(canMove(state, pile('tableau', 0), pile('foundation', 0), 1, 0), true);
  assert.equal(canMove(state, pile('tableau', 0), pile('foundation', 3), 1, 0), false);

  state.foundations[0] = [card('hearts', 'A')];
  state.tableau[1] = [card('hearts', '2')];
  assert.equal(canMove(state, pile('tableau', 1), pile('foundation', 0), 1, 0), true);
});

test('cards never leave a foundation', () => {
  const state = emptyState();
  state.foundations[0] = [card('hearts', 'A')];
  state.tableau[0] = [card('clubs', 'K')];
  assert.equal(canMove(state, pile('foundation', 0), pile('tableau', 0), 1, 0), false);
  assert.equal(canMove(state, pile('foundation', 0), pile('freecell', 0), 1, 0), false);
});

test('free cells hold exactly one card and only accept single cards', () => {
  const state = emptyState();
  state.tableau[0] = [card('spades', '9'), card('hearts', '8')];
  assert.equal(canMove(state, pile('tableau', 0), pile('freecell', 0), 1, 1), true);
  state.freeCells[0] = card('clubs', '2');
  assert.equal(canMove(state, pile('tableau', 0), pile('freecell', 0), 1, 1), false);
  assert.equal(canMove(state, pile('tableau', 0), pile('freecell', 1), 2, 0), false);
});

test('legalTargets lists every valid destination', () => {
  const state = emptyState();
  state.tableau[0] = [card('hearts', 'A')];
  const targets = legalTargets(state, pile('tableau', 0), 1, 0);
  assert.ok(targets.some((t) => t.type === 'foundation' && t.index === 0));
  assert.equal(targets.filter((t) => t.type === 'freecell').length, 4);
  assert.equal(targets.filter((t) => t.type === 'tableau').length, 7);
});

test('smartTarget goes to the foundation first', () => {
  const state = emptyState();
  state.tableau[0] = [card('hearts', 'A')];
  assert.deepEqual(smartTarget(state, pile('tableau', 0), 1, 0), pile('foundation', 0));
});

test('smartTarget prefers a column over a free cell', () => {
  const state = emptyState();
  state.foundations[0] = [card('hearts', 'A')];
  state.tableau[0] = [card('spades', 'K')];
  state.tableau[2] = [card('diamonds', 'A')];
  const target = smartTarget(state, pile('tableau', 0), 1, 0);
  assert.equal(target.type, 'tableau');
});

test('topRunLength measures the valid run that ends at the top of a column', () => {
  const state = emptyState();
  state.tableau[0] = [card('spades', '9'), card('hearts', '8'), card('clubs', '7')];
  assert.equal(topRunLength(state, 0), 3);
  state.tableau[1] = [card('spades', '9'), card('clubs', '8')]; // same colour
  assert.equal(topRunLength(state, 1), 1);
  state.tableau[2] = [];
  assert.equal(topRunLength(state, 2), 0);
});

test('smartTarget prefers a column over an empty one, even a farther column', () => {
  const state = emptyState();
  state.tableau[4] = [card('hearts', '7')];
  state.tableau[3] = []; // empty, distance 1
  state.tableau[6] = [card('spades', '8')]; // accepts the 7, distance 2, run 1
  for (const i of [0, 1, 2, 5, 7]) state.tableau[i] = [card('diamonds', '9')]; // illegal
  assert.deepEqual(smartTarget(state, pile('tableau', 4), 1, 0), pile('tableau', 6));
});

test('smartTarget prefers the longest run, not the nearest accepting column', () => {
  const state = emptyState();
  state.tableau[3] = [card('hearts', '7')];
  state.tableau[4] = [card('clubs', '8')]; // legal, run 1, distance 1
  state.tableau[7] = [card('spades', '10'), card('diamonds', '9'), card('clubs', '8')];
  for (const i of [0, 1, 2, 5, 6]) state.tableau[i] = [card('diamonds', '9')]; // illegal
  assert.equal(topRunLength(state, 7), 3);
  assert.deepEqual(smartTarget(state, pile('tableau', 3), 1, 0), pile('tableau', 7));
});

test('smartTarget uses distance only between equally long runs', () => {
  const state = emptyState();
  state.tableau[3] = [card('hearts', '7')];
  state.tableau[0] = [card('spades', '8')]; // legal, run 1, distance 3
  state.tableau[4] = [card('clubs', '8')]; // legal, run 1, distance 1
  for (const i of [1, 2, 5, 6, 7]) state.tableau[i] = [card('diamonds', '9')]; // illegal
  assert.deepEqual(smartTarget(state, pile('tableau', 3), 1, 0), pile('tableau', 4));
});

test('smartTarget breaks an equal run and distance tie deterministically', () => {
  const state = emptyState();
  state.tableau[3] = [card('hearts', '7')];
  state.tableau[1] = [card('spades', '8')]; // distance 2
  state.tableau[5] = [card('clubs', '8')]; // distance 2
  for (const i of [0, 2, 4, 6, 7]) state.tableau[i] = [card('diamonds', '9')];
  assert.deepEqual(smartTarget(state, pile('tableau', 3), 1, 0), pile('tableau', 1));
});

test('smartTarget uses a free cell only when nothing else accepts the card', () => {
  const state = emptyState();
  state.foundations[0] = [card('hearts', 'A')];
  state.tableau[0] = [card('spades', 'K')];
  // Every other column is occupied by a card the king cannot land on
  // (same rank or same colour).
  for (const i of [1, 2, 3]) state.tableau[i] = [card('clubs', 'K')];
  for (const i of [4, 5, 6, 7]) state.tableau[i] = [card('hearts', 'K')];
  assert.deepEqual(smartTarget(state, pile('tableau', 0), 1, 0), pile('freecell', 0));
});

test('a stack cannot be dropped on a column that is the same pile', () => {
  const state = emptyState();
  state.tableau[0] = [card('spades', '9')];
  assert.equal(canMove(state, pile('tableau', 0), pile('tableau', 0), 1, 0), false);
});

test('isWin is true only with four complete foundations', () => {
  const state = emptyState();
  state.foundations = [[], [], [], []];
  assert.equal(isWin(state), false);
  state.foundations = [
    Array.from({ length: 13 }, () => card('hearts', 'A')),
    Array.from({ length: 13 }, () => card('diamonds', 'A')),
    Array.from({ length: 13 }, () => card('clubs', 'A')),
    Array.from({ length: 13 }, () => card('spades', 'A')),
  ];
  assert.equal(isWin(state), true);
});

test('pileCards normalises free cells to an array', () => {
  const state = emptyState();
  assert.deepEqual(pileCards(state, pile('freecell', 0)), []);
  state.freeCells[0] = card('spades', '9');
  assert.deepEqual(pileCards(state, pile('freecell', 0)).map((c) => c.id), ['spades-9']);
});
