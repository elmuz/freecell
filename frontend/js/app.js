/**
 * App Entry Point
 * Initializes game by dealing a new game from backend
 * Handles toolbar buttons and keyboard shortcuts
 */
import gameState from './state/gameState.js';

function initApp() {
    console.log('initApp called - DOM ready');
    const newGameBtn = document.getElementById('new-game-btn');
    const resetBtn = document.getElementById('reset-btn');
    const undoBtn = document.getElementById('undo-btn');
    const redoBtn = document.getElementById('redo-btn');
    const solveBtn = document.getElementById('solve-btn');
    const statusMsg = document.getElementById('status-msg');

    if (newGameBtn) {
        newGameBtn.addEventListener('click', async () => {
            console.log('New Game button clicked!');
            if (statusMsg) statusMsg.textContent = 'Dealing new game...';
            newGameBtn.disabled = true;
            try {
                await gameState.deal();
                console.log('New game dealt successfully');
                if (statusMsg) statusMsg.textContent = 'Game ready!';
            } catch (err) {
                console.error('Error dealing new game:', err);
                if (statusMsg) statusMsg.textContent = 'Error dealing game!';
            } finally {
                newGameBtn.disabled = false;
            }
        });
        newGameBtn.disabled = false;
        console.log('New Game button event listener attached');
    } else {
        console.error('ERROR: New Game button not found!');
    }

    // --- Reset button ---
    if (resetBtn) {
        resetBtn.addEventListener('click', async () => {
            console.log('Reset button clicked');
            if (resetBtn.disabled) return;
            const ok = await gameState.reset();
            if (ok) {
                console.log('Reset successful');
                if (statusMsg) statusMsg.textContent = 'Game reset!';
                setTimeout(() => { if (statusMsg) statusMsg.textContent = 'Game ready!'; }, 1000);
            } else {
                console.log('Nothing to reset');
            }
        });
    }

    // --- Undo button ---
    if (undoBtn) {
        undoBtn.addEventListener('click', async () => {
            console.log('Undo button clicked');
            if (undoBtn.disabled) return;
            const ok = await gameState.undo();
            if (ok) {
                console.log('Undo successful');
                if (statusMsg) statusMsg.textContent = 'Undo';
                setTimeout(() => { if (statusMsg) statusMsg.textContent = 'Game ready!'; }, 1000);
            } else {
                console.log('Nothing to undo');
            }
        });
    }

    // --- Redo button ---
    if (redoBtn) {
        redoBtn.addEventListener('click', async () => {
            console.log('Redo button clicked');
            if (redoBtn.disabled) return;
            const ok = await gameState.redo();
            if (ok) {
                console.log('Redo successful');
                if (statusMsg) statusMsg.textContent = 'Redo';
                setTimeout(() => { if (statusMsg) statusMsg.textContent = 'Game ready!'; }, 1000);
            } else {
                console.log('Nothing to redo');
            }
        });
    }

    // --- Solve button ---
    if (solveBtn) {
        solveBtn.addEventListener('click', async () => {
            console.log('Solve button clicked');
            if (solveBtn.disabled) return;
            solveBtn.disabled = true;
            if (statusMsg) statusMsg.textContent = 'Solving...';
            const ok = await gameState.partialResolve();
            if (ok) {
                console.log('Partial-resolve successful');
                if (gameState.win) {
                    if (statusMsg) statusMsg.textContent = 'Solved!';
                } else {
                    if (statusMsg) statusMsg.textContent = 'Game ready!';
                }
            } else {
                console.log('Partial-resolve failed');
                if (statusMsg) statusMsg.textContent = 'Nothing to solve';
                setTimeout(() => { if (statusMsg) statusMsg.textContent = 'Game ready!'; }, 2000);
            }
            // Re-check button state after resolve attempt
            const canSolve = await gameState.canPartialResolve();
            solveBtn.disabled = !canSolve;
        });
    }

    // --- Update button states on every state change ---
    gameState.addEventListener('state-changed', async () => {
        if (resetBtn) resetBtn.disabled = !gameState.canUndo;
        if (undoBtn) undoBtn.disabled = !gameState.canUndo;
        if (redoBtn) redoBtn.disabled = !gameState.canRedo;
        // Check if partial auto-resolve is available
        if (solveBtn) {
            const canSolve = await gameState.canPartialResolve();
            solveBtn.disabled = !canSolve;
        }
        // Check for win
        if (gameState.win) {
            console.log('Game won!');
            if (statusMsg) statusMsg.textContent = 'You win!';
            // Disable gameplay buttons (keep New Game enabled)
            if (resetBtn) resetBtn.disabled = true;
            if (undoBtn) undoBtn.disabled = true;
            if (redoBtn) redoBtn.disabled = true;
            if (solveBtn) solveBtn.disabled = true;
            const winModal = document.querySelector('win-notification');
            if (winModal) winModal.show();
        } else {
            // Check solvability (only when not won)
            const solv = await gameState.solvabilityStatus();
            if (solv) {
                if (solv.solvable === 'likely_no' && solv.pathSearch && !solv.pathSearch.hasPath) {
                    if (statusMsg) statusMsg.textContent = '⚠️ Stuck? Try a different approach — no move sequence found';
                } else if (solv.solvable === 'likely_no') {
                    if (statusMsg) statusMsg.textContent = '⚠️ ' + solv.message;
                } else if (solv.deadlocked) {
                    if (statusMsg) statusMsg.textContent = '⚠️ ' + solv.message;
                }
            }
        }
    });

    // --- Keyboard shortcuts: Ctrl+Z = undo, Ctrl+Y / Ctrl+Shift+Z = redo ---
    // (No "S" solve shortcut — auto-move to foundations is now automatic)
    document.addEventListener('keydown', async (e) => {
        // Don't trigger shortcuts when typing in an input
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
        if (!e.ctrlKey && !e.metaKey) {
            // No 's' shortcut: foundation moves are auto-resolved
            return;
        }
        if (e.key === 'z' && !e.shiftKey) {
            e.preventDefault();
            if (undoBtn && !undoBtn.disabled) {
                undoBtn.click();
            }
        } else if (e.key === 'y' || (e.key === 'z' && e.shiftKey)) {
            e.preventDefault();
            if (redoBtn && !redoBtn.disabled) {
                redoBtn.click();
            }
        }
    });

    // --- Deal new game on startup ---
    if (statusMsg) statusMsg.textContent = 'Dealing new game...';
    gameState.deal().then(() => {
        console.log('FreeCell game initialized - dealing new game');
        if (statusMsg) statusMsg.textContent = 'Game ready!';
    }).catch(err => {
        console.error('Error on initial deal:', err);
        if (statusMsg) statusMsg.textContent = 'Error loading game!';
    });
}

// Wait for DOM to be ready
if (document.readyState === 'loading') {
    console.log('DOM still loading, waiting for DOMContentLoaded');
    document.addEventListener('DOMContentLoaded', initApp);
} else {
    console.log('DOM already ready, calling initApp immediately');
    initApp();
}
