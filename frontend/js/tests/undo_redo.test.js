import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'fs';
import path from 'path';

const gameStateJsPath = path.join(process.cwd(), 'frontend', 'js', 'state', 'gameState.js');
const appJsPath = path.join(process.cwd(), 'frontend', 'js', 'app.js');
const indexHtmlPath = path.join(process.cwd(), 'frontend', 'index.html');
const gameStateJsContent = fs.readFileSync(gameStateJsPath, 'utf-8');
const appJsContent = fs.readFileSync(appJsPath, 'utf-8');
const indexHtmlContent = fs.readFileSync(indexHtmlPath, 'utf-8');

// -- gameState.js undo/redo --

test('gameState.js has undo() method', () => {
    assert.ok(gameStateJsContent.includes('async undo()'), 'gameState should have undo method');
});

test('gameState.js has redo() method', () => {
    assert.ok(gameStateJsContent.includes('async redo()'), 'gameState should have redo method');
});

test('gameState.js undo calls /api/undo', () => {
    assert.ok(gameStateJsContent.includes("fetch('/api/undo'"), 'undo should POST to /api/undo');
});

test('gameState.js redo calls /api/redo', () => {
    assert.ok(gameStateJsContent.includes("fetch('/api/redo'"), 'redo should POST to /api/redo');
});

test('gameState.js tracks canUndo and canRedo', () => {
    assert.ok(gameStateJsContent.includes('this.canUndo'), 'gameState should track canUndo');
    assert.ok(gameStateJsContent.includes('this.canRedo'), 'gameState should track canRedo');
});

test('gameState.js updates canUndo/canRedo from server response', () => {
    assert.ok(gameStateJsContent.includes('data.canUndo'), 'updateFromServer should read canUndo');
    assert.ok(gameStateJsContent.includes('data.canRedo'), 'updateFromServer should read canRedo');
});

test('gameState.js exposes undo/redo on window for debugging', () => {
    assert.ok(gameStateJsContent.includes('window.gameStateUndo'), 'Should expose window.gameStateUndo');
    assert.ok(gameStateJsContent.includes('window.gameStateRedo'), 'Should expose window.gameStateRedo');
});

// -- app.js undo/redo wiring --

test('app.js wires up undo button click', () => {
    assert.ok(appJsContent.includes("getElementById('undo-btn')"), 'app.js should find undo button');
    assert.ok(appJsContent.includes('gameState.undo()'), 'app.js should call gameState.undo()');
});

test('app.js wires up redo button click', () => {
    assert.ok(appJsContent.includes("getElementById('redo-btn')"), 'app.js should find redo button');
    assert.ok(appJsContent.includes('gameState.redo()'), 'app.js should call gameState.redo()');
});

test('app.js disables undo button when canUndo is false', () => {
    assert.ok(appJsContent.includes('undoBtn.disabled = !gameState.canUndo'), 'Should disable undo when no history');
});

test('app.js disables redo button when canRedo is false', () => {
    assert.ok(appJsContent.includes('redoBtn.disabled = !gameState.canRedo'), 'Should disable redo when no redo stack');
});

test('app.js listens for Ctrl+Z keyboard shortcut', () => {
    assert.ok(appJsContent.includes("e.key === 'z'"), 'Should listen for z key');
    assert.ok(appJsContent.includes('e.ctrlKey'), 'Should check ctrl key');
});

test('app.js listens for Ctrl+Y keyboard shortcut', () => {
    assert.ok(appJsContent.includes("e.key === 'y'"), 'Should listen for y key');
});

test('app.js prevents default on undo/redo shortcuts', () => {
    assert.ok(appJsContent.includes('e.preventDefault()'), 'Should prevent default browser behavior');
});

// -- index.html toolbar --

test('index.html has undo button', () => {
    assert.ok(indexHtmlContent.includes('id="undo-btn"'), 'Should have undo button');
});

test('index.html has redo button', () => {
    assert.ok(indexHtmlContent.includes('id="redo-btn"'), 'Should have redo button');
});

test('index.html has hint button instead of solve', () => {
    assert.ok(indexHtmlContent.includes('id="hint-btn"'), 'Should have hint button');
    assert.ok(indexHtmlContent.includes('Hint'), 'Should display Hint text');
    assert.ok(!indexHtmlContent.includes('id="solve-btn"'), 'Should NOT have solve button');
});

// -- partial solve tests (still used internally but not via button) --

test('gameState.js has partialResolve() method', () => {
    assert.ok(gameStateJsContent.includes('async partialResolve()'), 'gameState should have partialResolve method');
});

test('gameState.js has canPartialResolve() method', () => {
    assert.ok(gameStateJsContent.includes('async canPartialResolve()'), 'gameState should have canPartialResolve method');
});

// -- Hint button tests --

test('app.js hint button calls solvabilityStatus() instead of partialResolve', () => {
    // Hint button should call solvabilityStatus, not partialResolve
    assert.ok(appJsContent.includes('gameState.solvabilityStatus()'), 'Hint should call solvabilityStatus');
});

// -- solvability status tests --

test('gameState.js has solvabilityStatus()', () => {
    assert.ok(gameStateJsContent.includes('async solvabilityStatus()'), 'gameState should have solvabilityStatus method');
});

test('gameState.js solvabilityStatus calls /api/solvability-status', () => {
    assert.ok(gameStateJsContent.includes("fetch('/api/solvability-status'"), 'Should call /api/solvability-status');
});

test('app.js hint button checks solvability details', () => {
    assert.ok(appJsContent.includes('solv.solvable'), 'app.js should check solvable property');
});

test('app.js checks pathSearch for stuck detection', () => {
    assert.ok(appJsContent.includes('solv.pathSearch'), 'app.js should check pathSearch result');
});

test('app.js displays hint result in status message', () => {
    assert.ok(appJsContent.includes("statusMsg.textContent"), 'app.js should update status message with hint');
});

test('app.js handles pathSearch.hasPath for stuck message', () => {
    assert.ok(appJsContent.includes('pathSearch.hasPath'), 'app.js should check pathSearch.hasPath for stuck detection');
});

test('app.js does NOT listen for S key as solve shortcut (auto-resolve is automatic)', () => {
    assert.ok(
        !appJsContent.includes("e.key === 's'"),
        'Should NOT listen for s key — foundation auto-move is built into move()'
    );
});

test('app.js listens for H key as hint shortcut', () => {
    assert.ok(appJsContent.includes("e.key === 'h'"), 'Should listen for h key for hint');
});

test('app.js hint comment replaces solve comment', () => {
    // Should have a hint-related comment in the keyboard section
    assert.ok(
        appJsContent.includes('h = hint') || appJsContent.includes('Hint on'),
        'Should have comment explaining H key for hint'
    );
});