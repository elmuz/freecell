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
    const hintBtn = document.getElementById('hint-btn');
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

    // --- Hint button ---
    if (hintBtn) {
        hintBtn.addEventListener('click', async () => {
            console.log('Hint button clicked');
            hintBtn.disabled = true;
            if (statusMsg) statusMsg.textContent = 'Checking solvability...';

            try {
                const solv = await gameState.solvabilityStatus();
                if (!solv) {
                    if (statusMsg) statusMsg.textContent = 'Unable to check solvability.';
                } else if (gameState.win) {
                    if (statusMsg) statusMsg.textContent = '🎉 You already won!';
                } else if (solv.deadlocked) {
                    if (statusMsg) statusMsg.textContent = '💀 No legal moves — game is deadlocked!';
                } else if (solv.solvable === 'no') {
                    if (statusMsg) statusMsg.textContent = '⚠️ ' + solv.message;
                } else if (solv.solvable === 'likely_no') {
                    if (solv.pathSearch && !solv.pathSearch.hasPath) {
                        if (statusMsg) statusMsg.textContent = '⚠️ Stuck? Try a different approach — no move sequence found';
                    } else {
                        if (statusMsg) statusMsg.textContent = '⚠️ ' + solv.message;
                    }
                } else if (solv.solvable === 'likely_yes') {
                    if (statusMsg) statusMsg.textContent = '✅ ' + solv.message;
                } else {
                    if (statusMsg) statusMsg.textContent = solv.message || 'Game is playable.';
                }

                // Show extra details in a brief flash
                if (solv) {
                    const details = [];
                    if (solv.freeCellsAvailable !== undefined) details.push(`${solv.freeCellsAvailable} free cells`);
                    if (solv.emptyColumns !== undefined) details.push(`${solv.emptyColumns} empty columns`);
                    if (solv.blockedCount !== undefined && solv.blockedCount > 0) details.push(`${solv.blockedCount} blocked`);
                    if (details.length > 0) {
                        console.log('Hint details:', details.join(', '));
                    }
                }
            } catch (err) {
                console.error('Error getting hint:', err);
                if (statusMsg) statusMsg.textContent = 'Error getting hint.';
            } finally {
                hintBtn.disabled = false;
            }
        });
    }

    // --- Update button states on every state change ---
    gameState.addEventListener('state-changed', async () => {
        if (resetBtn) resetBtn.disabled = !gameState.canUndo;
        if (undoBtn) undoBtn.disabled = !gameState.canUndo;
        if (redoBtn) redoBtn.disabled = !gameState.canRedo;
        // Hint is always available when game is not won
        if (hintBtn) hintBtn.disabled = gameState.win;

        // Check for win
        if (gameState.win) {
            console.log('Game won!');
            if (statusMsg) statusMsg.textContent = '🎉 You win!';
            // Disable gameplay buttons (keep New Game enabled)
            if (resetBtn) resetBtn.disabled = true;
            if (undoBtn) undoBtn.disabled = true;
            if (redoBtn) redoBtn.disabled = true;
            if (hintBtn) hintBtn.disabled = true;
            const winModal = document.querySelector('win-notification');
            if (winModal) winModal.show();
        }
    });

    // --- Keyboard shortcuts ---
    // Ctrl+Z = undo, Ctrl+Y / Ctrl+Shift+Z = redo
    // h = hint (no modifier)
    document.addEventListener('keydown', async (e) => {
        // Don't trigger shortcuts when typing in an input
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

        // Hint on 'h' (no modifier needed)
        if (e.key === 'h' && !e.ctrlKey && !e.metaKey && !e.altKey) {
            e.preventDefault();
            if (hintBtn && !hintBtn.disabled) {
                hintBtn.click();
            }
            return;
        }

        if (!e.ctrlKey && !e.metaKey) {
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
