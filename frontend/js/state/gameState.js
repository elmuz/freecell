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
    }

    /**
     * Update state from server response
     */
    updateFromServer(data) {
        this.freeCells = data.freeCells;
        this.foundations = data.foundations;
        this.tableau = data.tableau;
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
     * Make a move via API
     */
    async move(sourceType, sourceIdx, targetType, targetIdx, numCards = 1) {
        try {
            const response = await fetch('/api/move', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    source_type: sourceType,
                    source_idx: sourceIdx,
                    target_type: targetType,
                    target_idx: targetIdx,
                    num_cards: numCards
                })
            });
            
            if (!response.ok) {
                const error = await response.text();
                console.error('Invalid move:', error);
                return false;
            }
            
            const data = await response.json();
            this.updateFromServer(data);
            return true;
        } catch (err) {
            console.error('Error making move:', err);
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
}

// Export singleton instance
export default new GameState();
