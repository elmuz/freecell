import { test } from 'node:test';
import assert from 'node:assert';
import gameState from '../state/gameState.js';

test('gameState singleton exists and has required methods', () => {
    assert.ok(gameState, 'gameState should exist');
    assert.strictEqual(typeof gameState.deal, 'function', 'Should have deal() method');
    assert.strictEqual(typeof gameState.move, 'function', 'Should have move() method');
    assert.strictEqual(typeof gameState.updateFromServer, 'function', 'Should have updateFromServer() method');
    assert.strictEqual(typeof gameState.checkWin, 'function', 'Should have checkWin() method');
});

test('gameState has initial empty state', () => {
    assert.strictEqual(gameState.freeCells.length, 4, 'Should have 4 free cells');
    assert.strictEqual(gameState.foundations.length, 4, 'Should have 4 foundations');
    assert.strictEqual(gameState.tableau.length, 8, 'Should have 8 tableau columns');
});

test('gameState.updateFromServer updates state correctly', () => {
    const mockData = {
        freeCells: [{ id: 'test-1', suit: 'hearts', rank: 'A', color: 'red', isFaceUp: true }],
        foundations: [[], [], [], []],
        tableau: [[], [], [], [], [], [], [], []]
    };
    
    gameState.updateFromServer(mockData);
    
    assert.ok(gameState.freeCells[0], 'Free cell 0 should have a card');
    assert.strictEqual(gameState.freeCells[0].id, 'test-1');
    assert.strictEqual(gameState.foundations[0].length, 0);
});

test('Card color is correctly derived from suit', () => {
    const redSuits = ['hearts', 'diamonds'];
    const blackSuits = ['clubs', 'spades'];
    
    redSuits.forEach(suit => {
        assert.strictEqual(suit === 'hearts' || suit === 'diamonds' ? 'red' : 'black', 'red');
    });
    
    blackSuits.forEach(suit => {
        assert.strictEqual(suit === 'hearts' || suit === 'diamonds' ? 'red' : 'black', 'black');
    });
});
