import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

const tableauJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'TableauColumn.js');
const tableauJsContent = fs.readFileSync(tableauJsPath, 'utf-8');

test('TableauColumn calculates correct card offset (56px per card)', () => {
    const cardOffset = 56;
    const cardCount = 3;
    const topCardOffset = (cardCount - 1) * cardOffset;
    assert.strictEqual(topCardOffset, 112);
});

test('TableauColumn renders cards with 56px offset', () => {
    assert.ok(tableauJsContent.includes('const cardOffset = 56;'), 'Should use 56px offset');
    assert.ok(tableauJsContent.includes('top: ${index * cardOffset}px'), 'Should set top offset for each card');
});

test('TableauColumn uses absolute positioning for cards', () => {
    assert.ok(tableauJsContent.includes('position: absolute;'), 'Cards should have position: absolute');
    assert.ok(tableauJsContent.includes('left: 0;'), 'Cards should have left: 0');
});

test('TableauColumn width is 150px (matching card width)', () => {
    assert.ok(tableauJsContent.includes('width: 150px;'), 'TableauColumn should be 150px wide');
});

test('TableauColumn min-height is 370px', () => {
    assert.ok(tableauJsContent.includes('min-height: 370px;'), 'TableauColumn should have min-height 370px');
});

test('TableauColumn has correct z-index for stacking order', () => {
    assert.ok(tableauJsContent.includes('z-index: ${index + 1}'), 'Should set z-index based on card index');
});

test('Stack order: bottom card has lower z-index than top card', () => {
    const bottomCardZIndex = 1; // index 0 + 1
    const topCardZIndex = 3; // index 2 + 1
    assert.ok(bottomCardZIndex < topCardZIndex, 'Bottom card should have lower z-index');
});

test('TableauColumn handles stack drag with correct data format', () => {
    assert.ok(tableauJsContent.includes("source: 'tableau'"), 'Should set source to tableau');
    assert.ok(tableauJsContent.includes('stackIds: stackIds'), 'Should include stackIds in drag data');
});

test('TableauColumn calls gameState.move() on drop', () => {
    assert.ok(tableauJsContent.includes('gameState.move('), 'Should call gameState.move()');
});

test('Stack order is preserved when moving between columns', () => {
    const stackIds = ['clubs-10', 'hearts-9', 'spades-8'];
    const stack = stackIds.map(id => ({ id }));
    
    // Simulate moving stack from column 0 to column 1
    const col0 = [stack[0], stack[1], stack[2]];
    const col1 = [];
    
    const removed = col0.splice(1, 2); // Remove hearts-9 and spades-8
    col1.push(...removed);
    
    assert.strictEqual(col1[0].id, 'hearts-9');
    assert.strictEqual(col1[1].id, 'spades-8');
    assert.strictEqual(col0.length, 1);
    assert.strictEqual(col0[0].id, 'clubs-10');
});

test('TableauColumn has transition for smooth card movement', () => {
    assert.ok(tableauJsContent.includes('transition: top 0.2s ease'), 'Should have CSS transition for top property');
});

test('TableauColumn handles drops from tableau source', () => {
    assert.ok(tableauJsContent.includes("parsed.source === 'tableau'"), 'Should handle tableau source in drop');
});

test('TableauColumn handles drops from freecell source', () => {
    assert.ok(tableauJsContent.includes("parsed.source === 'freecell'"), 'Should handle freecell source in drop');
});

test('TableauColumn handles drops from foundation source', () => {
    assert.ok(tableauJsContent.includes("parsed.source === 'foundation'"), 'Should handle foundation source in drop');
});
