/**
 * App Entry Point
 * Initializes game by dealing a new game from backend
 */
import gameState from './state/gameState.js';

function initApp() {
    console.log('initApp called - DOM ready');
    const newGameBtn = document.getElementById('new-game-btn');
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

    // Deal new game on startup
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
