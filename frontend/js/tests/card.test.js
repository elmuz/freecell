import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

// Read Card.js to verify CSS structure
const cardJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Card.js');
const cardJsContent = fs.readFileSync(cardJsPath, 'utf-8');

test('Card component positions rank and suit at top-left corner', () => {
    assert.ok(cardJsContent.includes('position: absolute;'), 'Corner should have position: absolute');
    assert.ok(cardJsContent.includes('top: 6px;'), 'Corner should have top: 6px');
    assert.ok(cardJsContent.includes('left: 8px;'), 'Corner should have left: 8px');
});

test('Card component uses .corner class with .rank and .suit spans', () => {
    assert.ok(cardJsContent.includes('class="corner corner-tl"'), 'Should have corner-tl wrapper');
    assert.ok(cardJsContent.includes('class="corner corner-br"'), 'Should have corner-br wrapper');
    assert.ok(cardJsContent.includes('class="rank"'), 'Should have rank span');
    assert.ok(cardJsContent.includes('class="suit"'), 'Should have suit span');
});

test('Card component has bigger corner text (26px rank, 22px suit)', () => {
    assert.ok(cardJsContent.includes('font-size: 26px;'), 'Rank should be 26px');
    assert.ok(cardJsContent.includes('font-size: 22px;'), 'Suit should be 22px');
});

test('Card component has correct text color to avoid visibility issues', () => {
    assert.ok(cardJsContent.includes("color: ${color === 'red' ? '#cc0000' : '#111'}"), 'Card should have explicit text color');
});

test('Card component is 180x252px', () => {
    assert.ok(cardJsContent.includes('width: 180px;'), 'Card width should be 180px');
    assert.ok(cardJsContent.includes('height: 252px;'), 'Card height should be 252px');
});

test('Card component uses inline-block display', () => {
    assert.ok(cardJsContent.includes('display: inline-block;'), 'Card host should be inline-block');
});

test('Card component uses 30px pip symbols', () => {
    assert.ok(cardJsContent.includes('font-size: 30px;'), 'Pip symbols should be 30px');
});

test('Card component has standard pip patterns for all ranks', () => {
    assert.ok(cardJsContent.includes("'2':  [2]"), '2 should be single column of 2');
    assert.ok(cardJsContent.includes("'3':  [3]"), '3 should be single column of 3');
    assert.ok(cardJsContent.includes("'4':  [2, 2]"), '4 should be 2+2 columns');
    assert.ok(cardJsContent.includes("'5':  [2, 1, 2]"), '5 should be 2+1+2 columns');
    assert.ok(cardJsContent.includes("'6':  [3, 3]"), '6 should be 3+3 columns');
    assert.ok(cardJsContent.includes("'7':  [3, 1, 3]"), '7 should be 3+1+3 columns');
    assert.ok(cardJsContent.includes("'8':  [3, 2, 3]"), '8 should be 3+2+3 columns');
    assert.ok(cardJsContent.includes("'9':  [4, 1, 4]"), '9 should be 4+1+4 columns');
    assert.ok(cardJsContent.includes("'10': [4, 2, 4]"), '10 should be 4+2+4 columns');
});

test('Card component renders center patterns for Ace and face cards', () => {
    assert.ok(cardJsContent.includes('ace-sym'), 'Should have ace symbol styling');
    assert.ok(cardJsContent.includes('face-letter'), 'Should have face letter styling');
});

test('Card component has face card design for J, Q, K with big letter', () => {
    assert.ok(cardJsContent.includes("case 'J'"), 'Should handle Jack');
    assert.ok(cardJsContent.includes("case 'Q'"), 'Should handle Queen');
    assert.ok(cardJsContent.includes("case 'K'"), 'Should handle King');
    assert.ok(cardJsContent.includes('font-size: 96px;'), 'Face letter should be 96px');
});

test('Card component uses pip-col-center for middle column centering', () => {
    assert.ok(cardJsContent.includes('pip-col-center'), 'Should center middle column in 3-col layouts');
});