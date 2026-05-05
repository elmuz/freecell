/**
 * App Entry Point
 * Initializes game by dealing a new game from backend
 */
import gameState from './state/gameState.js';

// Deal new game on startup
gameState.deal();
console.log('FreeCell game initialized - dealing new game');
