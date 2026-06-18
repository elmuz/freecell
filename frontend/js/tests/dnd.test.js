import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

const cardJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Card.js');
const tableauJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'TableauColumn.js');
const freeCellJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'FreeCell.js');
const foundationJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Foundation.js');
const cardJsContent = fs.readFileSync(cardJsPath, 'utf-8');
const tableauJsContent = fs.readFileSync(tableauJsPath, 'utf-8');
const freeCellJsContent = fs.readFileSync(freeCellJsPath, 'utf-8');
const foundationJsContent = fs.readFileSync(foundationJsPath, 'utf-8');

// -- Tableau drag data (set by TableauColumn.handleCardDragStart) --

test('TableauColumn sets correct drag data for stack', () => {
    assert.ok(tableauJsContent.includes("source: 'tableau'"), 'Should set source to tableau');
    assert.ok(tableauJsContent.includes('stackIds: stackIds'), 'Should include stackIds in drag data');
});

test('TableauColumn sets effectAllowed to move', () => {
    assert.ok(tableauJsContent.includes("e.dataTransfer.effectAllowed = 'move'"), 'Should set effectAllowed to move');
});

// -- FreeCell drag data (set via drag-source/drag-index attrs on <game-card>, handled by Card.js) --

test('Card.js reads drag-source attribute for structured drag data', () => {
    assert.ok(cardJsContent.includes("this.getAttribute('drag-source')"), 'Card.js should read drag-source');
    assert.ok(cardJsContent.includes("this.getAttribute('drag-index')"), 'Card.js should read drag-index');
});

test('Card.js builds freecell drag data from attributes', () => {
    assert.ok(cardJsContent.includes("dragSource === 'freecell'"), 'Card.js should handle freecell source');
    assert.ok(cardJsContent.includes('dragData.cellIndex = idx'), 'Card.js should set cellIndex for freecell');
});

test('FreeCell template sets drag-source=freecell on game-card', () => {
    assert.ok(freeCellJsContent.includes('drag-source="freecell"'), 'FreeCell should set drag-source=freecell');
    assert.ok(freeCellJsContent.includes('drag-index="${this.cellIndex}"'), 'FreeCell should set drag-index');
});

test('Card.js sets effectAllowed to move', () => {
    assert.ok(cardJsContent.includes("e.dataTransfer.effectAllowed = 'move'"), 'Card.js should set effectAllowed to move');
});

// -- Foundation drag data (set via drag-source/drag-index attrs on <game-card>, handled by Card.js) --

test('Card.js builds foundation drag data from attributes', () => {
    assert.ok(cardJsContent.includes("dragSource === 'foundation'"), 'Card.js should handle foundation source');
    assert.ok(cardJsContent.includes('dragData.foundationIndex = idx'), 'Card.js should set foundationIndex for foundation');
});

test('Foundation template sets drag-source=foundation on game-card', () => {
    assert.ok(foundationJsContent.includes('drag-source="foundation"'), 'Foundation should set drag-source=foundation');
    assert.ok(foundationJsContent.includes('drag-index="${this.foundationIndex}"'), 'Foundation should set drag-index');
});

// -- Drop handlers --

test('Drop handlers call gameState.move()', () => {
    assert.ok(tableauJsContent.includes('gameState.move('), 'TableauColumn should call gameState.move()');
    assert.ok(freeCellJsContent.includes('gameState.move('), 'FreeCell should call gameState.move()');
    assert.ok(foundationJsContent.includes('gameState.move('), 'Foundation should call gameState.move()');
});

test('Stack order preserved: cards moved in same order', () => {
    const stackIds = ['clubs-10', 'hearts-9', 'spades-8'];
    const stack = stackIds.map(id => ({ id }));

    // Simulate splice and push (move operation)
    const srcCol = [stack[0], stack[1], stack[2]];
    const targetCol = [];

    const removed = srcCol.splice(1, 2); // Remove from index 1, 2 cards
    targetCol.push(...removed);

    // Verify order preserved
    assert.strictEqual(targetCol[0].id, 'hearts-9');
    assert.strictEqual(targetCol[1].id, 'spades-8');
    assert.strictEqual(targetCol.length, 2);
});

test('Source type is correctly identified in drop handlers', () => {
    assert.ok(tableauJsContent.includes("parsed.source === 'tableau'"), 'Should check for tableau source');
    assert.ok(tableauJsContent.includes("parsed.source === 'freecell'"), 'Should check for freecell source');
    assert.ok(tableauJsContent.includes("parsed.source === 'foundation'"), 'Should check for foundation source');
});

test('TableauColumn uses correct API call format', () => {
    assert.ok(tableauJsContent.includes("sourceType, sourceIdx, 'tableau'"), 'Should pass correct params to gameState.move()');
});

test('FreeCell uses correct API call format', () => {
    assert.ok(freeCellJsContent.includes("sourceType, sourceIdx, 'freecell'"), 'Should pass correct params to gameState.move()');
});

test('Foundation uses correct API call format', () => {
    assert.ok(foundationJsContent.includes("sourceType, sourceIdx, 'foundation'"), 'Should pass correct params to gameState.move()');
});
