/**
 * Game State Management (Singleton)
 * Manages FreeCell game state in memory
 * Syncs with backend API
 */
class GameState extends EventTarget {
    constructor() {
        super();
        this.freeCells = [null, null, null, null];
        this.foundations = [[], [], [], []];
        this.tableau = [[], [], [], [], [], [], [], []];
        this.canUndo = false;
        this.canRedo = false;
    }

    /**
     * Update state from server response
     */
    updateFromServer(data) {
        this.freeCells = data.freeCells;
        this.foundations = data.foundations;
        this.tableau = data.tableau;
        this.canUndo = data.canUndo || false;
        this.canRedo = data.canRedo || false;
        this.win = data.win || false;
        this.dispatchEvent(new Event('state-changed'));
    }

    /**
     * Deal new game via API
     */
    async deal() {
        try {
            const response = await fetch('/api/deal', { method: 'POST' });
            if (!response.ok) throw new Error('Failed to deal');
            const data = await response.json();
            this.updateFromServer(data);
        } catch (err) {
            console.error('Error dealing game:', err);
        }
    }

    /**
     * Make a move via API.
     * Automatically resolves safe foundation moves after each successful move.
     */
    async move(sourceType, sourceIdx, targetType, targetIdx, numCards = 1) {
        console.log('gameState.move called:', { sourceType, sourceIdx, targetType, targetIdx, numCards });
        try {
            const payload = {
                source_type: sourceType,
                source_idx: sourceIdx,
                target_type: targetType,
                target_idx: targetIdx,
                num_cards: numCards,
            };
            console.log('Sending payload:', JSON.stringify(payload));
            const response = await fetch('/api/move', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });

            if (!response.ok) {
                const error = await response.text();
                console.error('Invalid move:', error);
                return false;
            }

            const data = await response.json();
            this.updateFromServer(data);

            // After a successful move, automatically resolve safe foundation moves
            // (no need to press "s" -- cards that can be safely moved to foundations
            //  are moved automatically)
            try {
                const canResolve = await this.canPartialResolve();
                if (canResolve) {
                    console.log('Auto-resolving safe cards to foundations...');
                    await this.partialResolve();
                }
            } catch (autoErr) {
                // Partial resolve is best-effort; don't fail the original move
                console.warn('Auto-resolve failed (non-critical):', autoErr);
            }

            return true;
        } catch (err) {
            console.error('Error making move:', err);
            return false;
        }
    }

    /**
     * Undo the last move via API
     */
    async undo() {
        console.log('gameState.undo called');
        try {
            const response = await fetch('/api/undo', { method: 'POST' });
            if (!response.ok) {
                const error = await response.text();
                console.error('Undo failed:', error);
                return false;
            }
            const data = await response.json();
            this.updateFromServer(data);
            return true;
        } catch (err) {
            console.error('Error undoing:', err);
            return false;
        }
    }

    /**
     * Redo the last undone move via API
     */
    async redo() {
        console.log('gameState.redo called');
        try {
            const response = await fetch('/api/redo', { method: 'POST' });
            if (!response.ok) {
                const error = await response.text();
                console.error('Redo failed:', error);
                return false;
            }
            const data = await response.json();
            this.updateFromServer(data);
            return true;
        } catch (err) {
            console.error('Error redoing:', err);
            return false;
        }
    }

    /**
     * Reset to the initial dealt state via API
     */
    async reset() {
        console.log('gameState.reset called');
        try {
            const response = await fetch('/api/reset', { method: 'POST' });
            if (!response.ok) {
                const error = await response.text();
                console.error('Reset failed:', error);
                return false;
            }
            const data = await response.json();
            this.updateFromServer(data);
            return true;
        } catch (err) {
            console.error('Error resetting:', err);
            return false;
        }
    }

    /**
     * Check if the remaining game can be auto-resolved (dummy resolution)
     */
    async canAutoResolve() {
        try {
            const response = await fetch('/api/can-auto-resolve');
            if (!response.ok) return false;
            const data = await response.json();
            return data.canAutoResolve;
        } catch (err) {
            console.error('Error checking auto-resolve:', err);
            return false;
        }
    }

    /**
     * Perform auto-resolution: move all cards to foundations
     */
    async autoResolve() {
        console.log('gameState.autoResolve called');
        try {
            const response = await fetch('/api/auto-resolve', { method: 'POST' });
            if (!response.ok) {
                const error = await response.text();
                console.error('Auto-resolve failed:', error);
                return false;
            }
            const data = await response.json();
            this.updateFromServer(data);
            return true;
        } catch (err) {
            console.error('Error auto-resolving:', err);
            return false;
        }
    }

    /**
     * Check win condition via API
     */
    async checkWin() {
        try {
            const response = await fetch('/api/check-win');
            const data = await response.json();
            return data.win;
        } catch (err) {
            console.error('Error checking win:', err);
            return false;
        }
    }

    /**
     * Get the solvability status of the current position.
     */
    async solvabilityStatus() {
        try {
            const response = await fetch('/api/solvability-status');
            if (!response.ok) return null;
            return await response.json();
        } catch (err) {
            console.error('Error checking solvability:', err);
            return null;
        }
    }

    /**
     * Run the DFS horizon search to check if a sequence of N legal moves exists.
     * @param {number} depth - How many moves to look ahead (default 4).
     * @param {number} maxNodes - Node budget (default 5000).
     * @returns {Promise<object|null>} { hasPath, depth, nodesExplored } or null on error.
     */
    async solvabilityPath(depth = 4, maxNodes = 5000) {
        try {
            const url = `/api/solvability-path?depth=${depth}&max_nodes=${maxNodes}`;
            const response = await fetch(url);
            if (!response.ok) return null;
            return await response.json();
        } catch (err) {
            console.error('Error checking solvability path:', err);
            return null;
        }
    }

    /**
     * Check if partial auto-resolve is available.
     * Partial solve can always be attempted, but this checks if at least
     * one card can currently be safely moved.
     */
    async canPartialResolve() {
        try {
            const response = await fetch('/api/can-partial-resolve');
            if (!response.ok) return false;
            const data = await response.json();
            return data.canPartialResolve;
        } catch (err) {
            console.error('Error checking partial-resolve:', err);
            return false;
        }
    }

    /**
     * Perform partial auto-solve: safely move cards to foundations.
     */
    async partialResolve() {
        console.log('gameState.partialResolve called');
        try {
            const response = await fetch('/api/partial-resolve', { method: 'POST' });
            if (!response.ok) {
                const error = await response.text();
                console.error('Partial-resolve failed:', error);
                return false;
            }
            const data = await response.json();
            this.updateFromServer(data);
            return true;
        } catch (err) {
            console.error('Error partial-resolving:', err);
            return false;
        }
    }
}

// Export singleton instance
const gameStateInstance = new GameState();
export default gameStateInstance;

// Expose to window for debugging (inline scripts)
if (typeof window !== 'undefined') {
    window.gameState = gameStateInstance;
    window.gameStateDeal = () => gameStateInstance.deal();
    window.gameStateUndo = () => gameStateInstance.undo();
    window.gameStateRedo = () => gameStateInstance.redo();
    window.gameStateReset = () => gameStateInstance.reset();
    console.log('gameState exposed to window.gameState');
}
