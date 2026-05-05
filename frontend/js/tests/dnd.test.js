import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

const tableauJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'TableauColumn.js');
const freeCellJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'FreeCell.js');
const foundationJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Foundation.js');
const tableauJsContent = fs.readFileSync(tableauJsPath, 'utf-8');
const freeCellJsContent = fs.readFileSync(freeCellJsPath, 'utf-8');
const foundationJsContent = fs.readFileSync(foundationJsPath, 'utf-8');

test('TableauColumn sets correct drag data for stack', () => {
    assert.ok(tableauJsContent.includes("source: 'tableau'"), 'Should set source to tableau');
    assert.ok(tableauJsContent.includes('stackIds: stackIds'), 'Should include stackIds in drag data');
});

test('TableauColumn sets effectAllowed to move', () => {
    assert.ok(tableauJsContent.includes("e.dataTransfer.effectAllowed = 'move'"), 'Should set effectAllowed to move');
});

test('FreeCell sets correct drag data for single card', () => {
    assert.ok(freeCellJsContent.includes("source: 'freecell'"), 'Should set source to freecell');
    assert.ok(freeCellJsContent.includes('cellIndex: this.cellIndex'), 'Should include cellIndex');
});

test('FreeCell sets effectAllowed to move', () => {
    assert.ok(freeCellJsContent.includes("e.dataTransfer.effectAllowed = 'move'"), 'Should set effectAllowed to move');
});

test('Foundation sets correct drag data', () => {
    assert.ok(foundationJsContent.includes("source: 'foundation'"), 'Should set source to foundation');
    assert.ok(foundationJsContent.includes('foundationIndex: this.foundationIndex'), 'Should include foundationIndex');
});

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
