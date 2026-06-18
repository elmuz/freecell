import { test } from 'node:test';
import assert from 'assert';
import fs from 'fs';
import path from 'path';

const cardJsPath = path.join(process.cwd(), 'frontend', 'js', 'components', 'Card.js');
const cardJsContent = fs.readFileSync(cardJsPath, 'utf-8');

// ---------------------------------------------------------------------------
// Test: gameState import is present
// ---------------------------------------------------------------------------
test('Card.js imports gameState', () => {
    assert.ok(
        cardJsContent.includes("import gameState from '../state/gameState.js'"),
        'Should import gameState from gameState.js'
    );
});

// ---------------------------------------------------------------------------
// Test: double-click priority comments (single card section)
// ---------------------------------------------------------------------------
test('Card.js double-click has foundation-first priority comment', () => {
    assert.ok(
        cardJsContent.includes('Priority 1: Try to move to foundation'),
        'Should document foundation as priority 1'
    );
});

test('Card.js double-click has tableau-second priority comment', () => {
    assert.ok(
        cardJsContent.includes('Priority 2: Try to move to the closest valid tableau column'),
        'Should document tableau column as priority 2'
    );
});

test('Card.js double-click has free-cell-third priority comment', () => {
    assert.ok(
        cardJsContent.includes('Priority 3: Try to move to a free cell'),
        'Should document free cell as priority 3'
    );
});

test('Card.js double-click has no-move fallback comment', () => {
    assert.ok(
        cardJsContent.includes('Priority 4: No valid move'),
        'Should document no-move fallback as priority 4'
    );
});

// ---------------------------------------------------------------------------
// Test: source detection
// ---------------------------------------------------------------------------
test('Card.js double-click finds card source location', () => {
    assert.ok(
        cardJsContent.includes('let sourceType = null'),
        'Should track source type'
    );
    assert.ok(
        cardJsContent.includes('let sourceIdx = null'),
        'Should track source index'
    );
});

test('Card.js double-click checks free cells for source', () => {
    assert.ok(
        cardJsContent.includes("sourceType = 'freecell'"),
        'Should detect freecell source'
    );
    assert.ok(
        cardJsContent.includes("sourceType = 'tableau'"),
        'Should detect tableau source'
    );
});

// ---------------------------------------------------------------------------
// Test: foundation move checks
// ---------------------------------------------------------------------------
test('Card.js double-click checks empty foundation for Ace', () => {
    assert.ok(
        cardJsContent.includes("!topCard && rank === 'A'"),
        'Should allow Ace to empty foundation'
    );
});

test('Card.js double-click checks same suit next rank for foundation', () => {
    assert.ok(
        cardJsContent.includes('topCard.suit === suit'),
        'Should check suit matches foundation'
    );
    assert.ok(
        cardJsContent.includes('cardRankIdx === topRankIdx + 1'),
        'Should check rank is next in sequence'
    );
});

// ---------------------------------------------------------------------------
// Test: canPlaceOnTableau helper
// ---------------------------------------------------------------------------
test('Card.js double-click checks canPlaceOnTableau helper', () => {
    assert.ok(
        cardJsContent.includes('canPlaceOnTableau'),
        'Should have canPlaceOnTableau helper function'
    );
});

// ---------------------------------------------------------------------------
// Test: group detection
// ---------------------------------------------------------------------------
test('Card.js double-click detects groups via data-card-index', () => {
    assert.ok(
        cardJsContent.includes('data-card-index'),
        'Should check data-card-index attribute for card position'
    );
});

test('Card.js double-click has getValidStackSize helper', () => {
    assert.ok(
        cardJsContent.includes('getValidStackSize'),
        'Should have getValidStackSize helper function'
    );
});

test('Card.js double-click uses isGroup flag for stack detection', () => {
    assert.ok(
        cardJsContent.includes('let isGroup = false'),
        'Should track if card is part of a group'
    );
    assert.ok(
        cardJsContent.includes('let numCardsInStack = 1'),
        ' Should track stack size'
    );
});

// ---------------------------------------------------------------------------
// Test: group-only moves (no foundation, no free cell)
// ---------------------------------------------------------------------------
test('Card.js double-click skips foundation and free cell for groups', () => {
    assert.ok(
        cardJsContent.includes('Group: only move to the closest valid tableau column'),
        'Should document that groups only go to tableau'
    );
    assert.ok(
        cardJsContent.includes('No valid tableau column for group move'),
        'Should handle no valid target for group'
    );
});

test('Card.js double-click calls move with numCards for groups', () => {
    assert.ok(
        cardJsContent.includes('numCardsInStack'),
        'Should track number of cards in stack'
    );
    assert.ok(
        cardJsContent.includes("gameState.move(sourceType, sourceIdx, 'tableau', bestColIdx, numCardsInStack)"),
        'Should call move with numCards for groups'
    );
});

// ---------------------------------------------------------------------------
// Test: source detection order
// ---------------------------------------------------------------------------
test('Card.js double-click determines source before checking moves', () => {
    const lines = cardJsContent.split('\n');
    let sourceDetectionLine = -1;
    let groupCheckLine = -1;
    let singleCardLine = -1;
    let foundationCheckLine = -1;
    let tableauCheckLine = -1;
    let freeCellCheckLine = -1;

    for (let i = 0; i < lines.length; i++) {
        if (lines[i].includes('let sourceType = null') && lines[i].includes('//') === false) {
            sourceDetectionLine = i;
        }
        if (lines[i].includes('--- Group detection: check if this card is part of a valid stack ---')) {
            groupCheckLine = i;
        }
        if (lines[i].includes('--- Single card: use existing priority logic ---')) {
            singleCardLine = i;
        }
        if (lines[i].includes('Priority 1: Try to move to foundation')) {
            foundationCheckLine = i;
        }
        if (lines[i].includes('Priority 2: Try to move to the closest valid tableau column')) {
            tableauCheckLine = i;
        }
        if (lines[i].includes('Priority 3: Try to move to a free cell')) {
            freeCellCheckLine = i;
        }
    }

    assert.ok(sourceDetectionLine >= 0, 'Should have source detection');
    assert.ok(groupCheckLine >= 0, 'Should have group detection');
    assert.ok(singleCardLine >= 0, 'Should have single card section');
    assert.ok(foundationCheckLine >= 0, 'Should have foundation check');
    assert.ok(tableauCheckLine >= 0, 'Should have tableau check');
    assert.ok(freeCellCheckLine >= 0, 'Should have free cell check');

    assert.ok(sourceDetectionLine < groupCheckLine,
        'Source detection should come before group check');
    assert.ok(groupCheckLine < singleCardLine,
        'Group check should come before single card logic');
});

// ---------------------------------------------------------------------------
// Test: distance calculation for closest column
// ---------------------------------------------------------------------------
test('Card.js double-click finds closest valid tableau column by distance', () => {
    assert.ok(
        cardJsContent.includes('Math.abs(colIdx - sourceColPos)'),
        'Should compute column index distance'
    );
    assert.ok(
        cardJsContent.includes('bestDistance'),
        'Should track best (closest) column'
    );
});

test('Card.js double-click cannot move to same column', () => {
    assert.ok(
        cardJsContent.includes('colIdx === sourceIdx'),
        'Should skip source column for tableau moves'
    );
});

test('Card.js double-click maps free cell source to position -1 for distance', () => {
    assert.ok(
        cardJsContent.includes("sourceColPos = sourceType === 'tableau' ? sourceIdx : -1"),
        'Should map freecell source to position -1'
    );
});

// ---------------------------------------------------------------------------
// Test: no-move fallback
// ---------------------------------------------------------------------------
test('Card.js double-click does nothing when card not in playable position', () => {
    assert.ok(
        cardJsContent.includes('sourceType === null'),
        'Should check if source was found'
    );
    assert.ok(
        cardJsContent.includes('not in a playable position'),
        'Should log when card is not playable'
    );
});