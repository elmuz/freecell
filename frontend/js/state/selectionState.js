/**
 * Selection State Management (Singleton)
 * Manages card/stack selection for the game
 * Only one selection at a time is allowed
 */
class SelectionState extends EventTarget {
    constructor() {
        super();
        this.reset();
    }

    reset() {
        this.sourceType = null;     // 'freecell', 'tableau', 'foundation'
        this.sourceIdx = null;
        this.cardIndex = null;       // For tableau: index of clicked card in column
        this.numCards = 0;
        this.cardIds = [];
        this.isValid = false;
    }

    /**
     * Select a single card
     */
    selectCard(sourceType, sourceIdx, cardId, cardIndex = null) {
        // Deselect previous selection
        this.deselect();

        this.sourceType = sourceType;
        this.sourceIdx = sourceIdx;
        this.cardIndex = cardIndex;
        this.numCards = 1;
        this.cardIds = [cardId];
        this.isValid = true;

        this.dispatchEvent(new Event('selection-changed'));
        console.log('Selected card:', { sourceType, sourceIdx, cardId, cardIndex });
    }

    /**
     * Select a stack of cards (for tableau)
     */
    selectStack(sourceType, sourceIdx, cardIds, cardIndex) {
        // Deselect previous selection
        this.deselect();

        this.sourceType = sourceType;
        this.sourceIdx = sourceIdx;
        this.cardIndex = cardIndex;
        this.numCards = cardIds.length;
        this.cardIds = cardIds;
        this.isValid = true;

        this.dispatchEvent(new Event('selection-changed'));
        console.log('Selected stack:', { sourceType, sourceIdx, cardIds, cardIndex });
    }

    /**
     * Deselect current selection
     */
    deselect() {
        if (this.isValid) {
            const oldSelection = this.getSelection();
            this.reset();
            this.dispatchEvent(new Event('selection-changed'));
            console.log('Deselected:', oldSelection);
        }
    }

    /**
     * Check if a card is currently selected
     */
    isSelected(sourceType, sourceIdx, cardId = null) {
        if (!this.isValid || this.sourceType !== sourceType || this.sourceIdx !== sourceIdx) {
            return false;
        }
        if (cardId) {
            return this.cardIds.includes(cardId);
        }
        return this.numCards > 0;
    }

    /**
     * Check if a stack (by card IDs) is selected
     */
    isStackSelected(sourceType, sourceIdx, cardIds) {
        if (!this.isValid || this.sourceType !== sourceType || this.sourceIdx !== sourceIdx) {
            return false;
        }
        return JSON.stringify(this.cardIds) === JSON.stringify(cardIds);
    }

    /**
     * Get current selection
     */
    getSelection() {
        if (!this.isValid) return null;
        return {
            sourceType: this.sourceType,
            sourceIdx: this.sourceIdx,
            cardIndex: this.cardIndex,
            numCards: this.numCards,
            cardIds: this.cardIds,
        };
    }

    /**
     * Validate if cards from cardIndex to top form a valid stack
     * (alternating colors, descending ranks)
     */
    isValidStack(cards, startIndex) {
        if (startIndex >= cards.length - 1) {
            // It's the top card, not a stack
            return false;
        }

        const rankOrder = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];

        for (let i = startIndex; i < cards.length - 1; i++) {
            const current = cards[i];
            const next = cards[i + 1];

            // Check color alternation
            if (current.color === next.color) {
                console.log(`Invalid stack: same color at index ${i}: ${current.id} and ${next.id}`);
                return false;
            }

            // Check rank descending (next card should be one less than current)
            const currentRankIdx = rankOrder.indexOf(current.rank);
            const nextRankIdx = rankOrder.indexOf(next.rank);
            if (nextRankIdx !== currentRankIdx - 1) {
                console.log(`Invalid stack: rank mismatch at index ${i}: ${current.rank} and ${next.rank}`);
                return false;
            }
        }

        return true;
    }

    /**
     * Get card IDs from startIndex to top of column
     */
    getStackCardIds(cards, startIndex) {
        return cards.slice(startIndex).map(card => card.id);
    }
}

// Export singleton instance
const selectionStateInstance = new SelectionState();
export default selectionStateInstance;

// Expose to window for debugging
if (typeof window !== 'undefined') {
    window.selectionState = selectionStateInstance;
}
