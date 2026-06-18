import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

// Read Card.js to verify CSS structure
const cardJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Card.js');
const cardJsContent = fs.readFileSync(cardJsPath, 'utf-8');

test('Card component positions rank-suit at top-left', () => {
    // Verify the CSS has position: absolute for rank-suit
    assert.ok(cardJsContent.includes('position: absolute;'), 'rank-suit should have position: absolute');
    assert.ok(cardJsContent.includes('top: 4px;'), 'rank-suit should have top: 4px');
    assert.ok(cardJsContent.includes('left: 6px;'), 'rank-suit should have left: 6px');
});

test('Card component uses rank-suit class (not separate rank/suit)', () => {
    assert.ok(cardJsContent.includes('class="rank-suit"'), 'Should use rank-suit wrapper class');
    assert.ok(cardJsContent.includes('class="rank"'), 'Should have rank span');
    assert.ok(cardJsContent.includes('class="suit"'), 'Should have suit span');
});

test('Card component has correct text color to avoid visibility issues', () => {
    assert.ok(cardJsContent.includes('color: ${color === \'red\' ? \'#e00\' : \'#000\'}'), 'Card should have explicit text color');
});

test('Card component is 150x210px', () => {
    assert.ok(cardJsContent.includes('width: 150px;'), 'Card width should be 150px');
    assert.ok(cardJsContent.includes('height: 210px;'), 'Card height should be 210px');
});

test('Card component uses inline-block display', () => {
    // :host should have display: inline-block
    assert.ok(cardJsContent.includes('display: inline-block;'), 'Card host should be inline-block');
});
