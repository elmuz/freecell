import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

// ----------------------
// Frontend Integration Tests
// ----------------------

const gameStatePath = path.join(process.cwd(), 'frontend', 'js', 'state', 'gameState.js');
const gameStateContent = fs.readFileSync(gameStatePath, 'utf-8');

test('gameState.js has deal() method that calls /api/deal', () => {
    assert.ok(gameStateContent.includes('async deal()'), 'Should have async deal() method');
    assert.ok(gameStateContent.includes("/api/deal'"), 'Should call /api/deal endpoint');
    assert.ok(gameStateContent.includes("method: 'POST'"), 'Should use POST method');
});

test('gameState.js has move() method that calls /api/move', () => {
    assert.ok(gameStateContent.includes('async move(sourceType'), 'Should have async move() method');
    assert.ok(gameStateContent.includes("/api/move'"), 'Should call /api/move endpoint');
    assert.ok(gameStateContent.includes("'Content-Type': 'application/json'"), 'Should set content type to JSON');
});

test('gameState.js has updateFromServer() method', () => {
    assert.ok(gameStateContent.includes('updateFromServer(data)'), 'Should have updateFromServer method');
    assert.ok(gameStateContent.includes("this.dispatchEvent(new Event('state-changed'))"), 'Should dispatch state-changed event');
});

test('Card.js sends correct drag data for tableau cards', () => {
    const cardJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Card.js');
    const cardContent = fs.readFileSync(cardJsPath, 'utf-8');
    assert.ok(cardContent.includes('draggable="true"'), 'Card should be draggable');
});

test('TableauColumn.js handles drops from different sources', () => {
    const tableauPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'TableauColumn.js');
    const tableauContent = fs.readFileSync(tableauPath, 'utf-8');
    
    assert.ok(tableauContent.includes("parsed.source === 'tableau'"), 'Should handle tableau source');
    assert.ok(tableauContent.includes("parsed.source === 'freecell'"), 'Should handle freecell source');
    assert.ok(tableauContent.includes("parsed.source === 'foundation'"), 'Should handle foundation source');
    assert.ok(tableauContent.includes('gameState.move('), 'Should call gameState.move()');
});

test('FreeCell.js handles drops from different sources', () => {
    const freeCellPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'FreeCell.js');
    const freeCellContent = fs.readFileSync(freeCellPath, 'utf-8');
    
    assert.ok(freeCellContent.includes("parsed.source === 'tableau'"), 'Should handle tableau source');
    assert.ok(freeCellContent.includes("parsed.source === 'freecell'"), 'Should handle freecell source');
    assert.ok(freeCellContent.includes("parsed.source === 'foundation'"), 'Should handle foundation source');
    assert.ok(freeCellContent.includes('gameState.move('), 'Should call gameState.move()');
});

test('Foundation.js handles drops from different sources', () => {
    const foundationPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Foundation.js');
    const foundationContent = fs.readFileSync(foundationPath, 'utf-8');
    
    assert.ok(foundationContent.includes("parsed.source === 'tableau'"), 'Should handle tableau source');
    assert.ok(foundationContent.includes("parsed.source === 'freecell'"), 'Should handle freecell source');
    assert.ok(foundationContent.includes("parsed.source === 'foundation'"), 'Should handle foundation source');
    assert.ok(foundationContent.includes('gameState.move('), 'Should call gameState.move()');
});

test('All components render rank + suit at top-left', () => {
    const components = ['Card.js', 'TableauColumn.js', 'FreeCell.js', 'Foundation.js'];
    components.forEach(comp => {
        const compPath = path.join(process.cwd(), 'frontend', 'js', 'components', comp);
        const content = fs.readFileSync(compPath, 'utf-8');
        assert.ok(content.includes('rank-suit') || (content.includes('rank') && content.includes('suit')),
            `${comp} should render rank and suit`);
    });
});

test('TableauColumn uses 56px offset for stacking', () => {
    const tableauPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'TableauColumn.js');
    const tableauContent = fs.readFileSync(tableauPath, 'utf-8');
    assert.ok(tableauContent.includes('const cardOffset = 56;'), 'Should use 56px card offset');
});

test('Components call gameState.move() for moves', () => {
    // Verify TableauColumn, FreeCell, Foundation all call gameState.move()
    const components = ['TableauColumn.js', 'FreeCell.js', 'Foundation.js'];
    components.forEach(comp => {
        const compPath = path.join(process.cwd(), 'frontend', 'js', 'components', comp);
        const content = fs.readFileSync(compPath, 'utf-8');
        assert.ok(content.includes('gameState.move('), `${comp} should call gameState.move()`);
    });
});

// -- Partial resolve tests --

test('gameState.js has partialResolve() method', () => {
    assert.ok(gameStateContent.includes('async partialResolve()'), 'gameState should have partialResolve method');
});

test('gameState.js has canPartialResolve() method', () => {
    assert.ok(gameStateContent.includes('async canPartialResolve()'), 'gameState should have canPartialResolve method');
});

test('gameState.js partialResolve calls /api/partial-resolve', () => {
    assert.ok(gameStateContent.includes("fetch('/api/partial-resolve'"), 'partialResolve should POST to /api/partial-resolve');
});

test('gameState.js canPartialResolve calls /api/can-partial-resolve', () => {
    assert.ok(gameStateContent.includes("fetch('/api/can-partial-resolve'"), 'canPartialResolve should GET /api/can-partial-resolve');
});

// -- Solvability tests --

test('gameState.js has solvabilityStatus() method', () => {
    assert.ok(gameStateContent.includes('async solvabilityStatus()'), 'gameState should have solvabilityStatus method');
});

test('gameState.js solvabilityStatus calls /api/solvability-status', () => {
    assert.ok(gameStateContent.includes("fetch('/api/solvability-status'"), 'solvabilityStatus should GET /api/solvability-status');
});

test('gameState.js has solvabilityPath() method', () => {
    assert.ok(gameStateContent.includes('async solvabilityPath(depth'), 'gameState should have solvabilityPath method');
});

test('gameState.js solvabilityPath calls /api/solvability-path', () => {
    assert.ok(gameStateContent.includes('/api/solvability-path'), 'solvabilityPath should fetch /api/solvability-path');
});

test('gameState.js solvabilityPath passes depth and maxNodes params', () => {
    assert.ok(gameStateContent.includes('depth='), 'solvabilityPath should pass depth query param');
    assert.ok(gameStateContent.includes('max_nodes='), 'solvabilityPath should pass max_nodes query param');
});
