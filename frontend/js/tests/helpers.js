import { RANKS, SUITS } from '../core/rules.js';

export function card(suit, rank) {
  return {
    id: `${suit}-${rank}`,
    suit,
    rank,
    color: suit === 'hearts' || suit === 'diamonds' ? 'red' : 'black',
    isFaceUp: true,
  };
}

export function emptyState() {
  return {
    freeCells: [null, null, null, null],
    foundations: [[], [], [], []],
    tableau: [[], [], [], [], [], [], [], []],
    canUndo: false,
    canRedo: false,
    win: false,
    gameNumber: 1,
    seed: 1,
    moveCount: 0,
  };
}

export function fullDeck() {
  const deck = [];
  for (const suit of SUITS) for (const rank of RANKS) deck.push(card(suit, rank));
  return deck;
}

export const pile = (type, index) => ({ type, index });
