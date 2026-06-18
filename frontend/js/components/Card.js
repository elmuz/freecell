/**
 * Custom Element: <game-card>
 * Renders a single playing card with rank, suit, and color
 * Draggable by default for DnD
 *
 * Double-click support:
 *   - Single card (top of column or free cell): auto-move to
 *     foundation (safe), then tableau, then free cell
 *   - Group of cards (valid stack in tableau): move whole stack
 *     to the closest valid tableau column only
 */
import gameState from '../state/gameState.js';

class GameCard extends HTMLElement {
    static get observedAttributes() {
        return ['card-id', 'suit', 'rank', 'color', 'face-up', 'drag-source', 'drag-index'];
    }

    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
    }

    attributeChangedCallback() {
        this.render();
    }

    connectedCallback() {
        this.render();
        this.setupDrag();
        this.setupDoubleClick();
    }

    /**
     * Render card content with explicit text color (avoid visibility issues)
     */
    render() {
        const suit = this.getAttribute('suit') || 'hearts';
        const rank = this.getAttribute('rank') || 'A';
        const color = this.getAttribute('color') || 'red';
        const faceUp = this.getAttribute('face-up') !== 'false';
        const cardId = this.getAttribute('card-id') || '';

        // Suit symbols
        const suitSymbols = {
            'hearts': '♥',
            'diamonds': '♦',
            'clubs': '♣',
            'spades': '♠'
        };

        this.shadowRoot.innerHTML = `
            <style>
                :host {
                    display: inline-block;
                    width: 150px;
                    height: 210px;
                    margin: 0;
                }
                .card {
                    width: 100%;
                    height: 100%;
                    background: white;
                    border: 1px solid #333;
                    border-radius: 8px;
                    position: relative;
                    padding: 0;
                    box-sizing: border-box;
                    cursor: grab;
                    user-select: none;
                    color: ${color === 'red' ? '#e00' : '#000'};
                    font-family: Arial, sans-serif;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.2);
                }
                .card.dragging {
                    opacity: 0.5;
                }
                .rank-suit {
                    position: absolute;
                    top: 4px;
                    left: 6px;
                    display: flex;
                    gap: 2px;
                    font-size: 30px;
                    font-weight: bold;
                    line-height: 1;
                }
                .face-down {
                    background: #1a7b1a;
                    color: white;
                }
            </style>
            <div class="card ${faceUp ? '' : 'face-down'}" draggable="true">
                ${faceUp ? `
                    <div class="rank-suit">
                        <span class="rank">${rank}</span>
                        <span class="suit">${suitSymbols[suit]}</span>
                    </div>
                ` : ''}
            </div>
        `;
    }

    /**
     * Setup double-click to auto-move card (or group of cards).
     *
     * For a single card (top of column or in a free cell):
     *   Priority 1: Foundation (if valid)
     *   Priority 2: Closest valid tableau column
     *   Priority 3: Free cell (if available)
     *   Priority 4: No valid move
     *
     * For a group of cards (valid stack in a tableau column):
     *   Only move the whole stack to the closest valid tableau column.
     *   No foundation or free cell moves for groups.
     */
    setupDoubleClick() {
        const cardEl = this.shadowRoot.querySelector('.card');
        const suit = this.getAttribute('suit');
        const rank = this.getAttribute('rank');
        const color = this.getAttribute('color');
        const cardId = this.getAttribute('card-id');
        // data-card-index is set by the parent component (TableauColumn, etc.)
        const cardIndex = this.hasAttribute('data-card-index')
            ? parseInt(this.getAttribute('data-card-index'), 10)
            : null;

        const suitToFoundationIdx = {
            'hearts': 0,
            'diamonds': 1,
            'clubs': 2,
            'spades': 3,
        };
        const foundationIdx = suitToFoundationIdx[suit];
        const rankOrder = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];

        /**
         * Check if this card can legally be placed on top of a tableau column.
         * A card can go on an empty column, or on a card of opposite color with
         * rank one higher.
         */
        function canPlaceOnTableau(column) {
            if (!column || column.length === 0) {
                return true;
            }
            const topCard = column[column.length - 1];
            if (topCard.color === color) {
                return false;
            }
            const topRankIdx = rankOrder.indexOf(topCard.rank);
            const cardRankIdx = rankOrder.indexOf(rank);
            return cardRankIdx === topRankIdx - 1;
        }

        /**
         * Check if the cards from a given position in a tableau column
         * form a valid stack (alternating colors, descending ranks).
         * Returns the number of cards in the valid stack, or 1 if only
         * the top card is valid (single card, not a group).
         */
        function getValidStackSize(column, startIndex) {
            const col = gameState.tableau[column];
            if (!col || col.length === 0) return 0;
            if (startIndex >= col.length) return 0;
            // Stack from startIndex to top
            const cards = col.slice(startIndex);
            if (cards.length <= 1) return cards.length;
            for (let i = 0; i < cards.length - 1; i++) {
                const current = cards[i];
                const next = cards[i + 1];
                if (current.id === next.id) continue;
                if (current.color === next.color) return 1;
                const currentRankIdx = rankOrder.indexOf(current.rank);
                const nextRankIdx = rankOrder.indexOf(next.rank);
                if (nextRankIdx !== currentRankIdx - 1) return 1;
            }
            return cards.length;
        }

        cardEl.addEventListener('dblclick', async (e) => {
            e.preventDefault();
            e.stopPropagation();
            console.log(`Double-clicked: ${cardId}, suit=${suit}, rank=${rank}`);

            // Determine where this card currently is and what source index to use
            let sourceType = null;
            let sourceIdx = null;

            // Check if it's in a free cell
            for (let i = 0; i < gameState.freeCells.length; i++) {
                if (gameState.freeCells[i] && gameState.freeCells[i].id === cardId) {
                    sourceType = 'freecell';
                    sourceIdx = i;
                    break;
                }
            }

            // Check if it's in a tableau column (any position, not just top)
            if (sourceType === null) {
                for (let colIdx = 0; colIdx < gameState.tableau.length; colIdx++) {
                    const col = gameState.tableau[colIdx];
                    if (col && col.length > 0) {
                        // Check all cards in the column (not just the top)
                        for (let i = 0; i < col.length; i++) {
                            if (col[i].id === cardId) {
                                sourceType = 'tableau';
                                sourceIdx = colIdx;
                                break;
                            }
                        }
                        if (sourceType === 'tableau') break;
                    }
                }
            }

            // If card is not found in any playable position, do nothing
            if (sourceType === null) {
                console.log(`Card ${cardId} is not in a playable position, ignoring double-click`);
                return;
            }

            // --- Group detection: check if this card is part of a valid stack ---
            // A "group" means there are N cards below this card's position that
            // form a valid alternating-color stack.  If so, the user can
            // double-click any card in the group to move the whole stack.
            let isGroup = false;
            let numCardsInStack = 1;
            if (sourceType === 'tableau' && cardIndex !== null) {
                // The card was placed by TableauColumn with data-card-index
                // Check if cards from cardIndex to top form a valid stack
                const stackSize = getValidStackSize(sourceIdx, cardIndex);
                if (stackSize > 1) {
                    isGroup = true;
                    numCardsInStack = stackSize;
                    console.log(`Detected group: ${numCardsInStack} cards from index ${cardIndex}`);
                }
            }

            // If this is a group, only allow tableau moves (no foundation, no free cell)
            if (isGroup) {
                // --- Group: only move to the closest valid tableau column ---
                const sourceColPos = sourceType === 'tableau' ? sourceIdx : -1;
                let bestColIdx = -1;
                let bestDistance = Infinity;

                for (let colIdx = 0; colIdx < gameState.tableau.length; colIdx++) {
                    // Can't move to the same column
                    if (colIdx === sourceIdx) {
                        continue;
                    }
                    const col = gameState.tableau[colIdx];
                    // For groups, only check if the target column supports the
                    // bottom card of the group (the card at cardIndex)
                    const bottomCard = col[cardIndex];
                    if (canPlaceOnTableau(col)) {
                        const distance = Math.abs(colIdx - sourceColPos);
                        if (distance < bestDistance) {
                            bestDistance = distance;
                            bestColIdx = colIdx;
                        }
                    }
                }

                if (bestColIdx !== -1) {
                    console.log(`Moving group from ${sourceType} ${sourceIdx} (start at ${cardIndex}) to tableau ${bestColIdx}`);
                    await gameState.move(sourceType, sourceIdx, 'tableau', bestColIdx, numCardsInStack);
                    return;
                }

                console.log(`No valid tableau column for group move`);
                return;
            }

            // --- Single card: use existing priority logic ---

            // --- Priority 1: Try to move to foundation ---
            const foundation = gameState.foundations[foundationIdx] || [];
            const topCard = foundation.length > 0 ? foundation[foundation.length - 1] : null;
            const cardRankIdx = rankOrder.indexOf(rank);

            let canMoveToFoundation = false;
            if (!topCard && rank === 'A') {
                canMoveToFoundation = true;
            } else if (topCard && topCard.suit === suit) {
                const topRankIdx = rankOrder.indexOf(topCard.rank);
                if (cardRankIdx === topRankIdx + 1) {
                    canMoveToFoundation = true;
                }
            }

            if (canMoveToFoundation) {
                console.log(`Moving ${cardId} from ${sourceType} ${sourceIdx} to foundation ${foundationIdx}`);
                await gameState.move(sourceType, sourceIdx, 'foundation', foundationIdx);
                return;
            }

            // --- Priority 2: Try to move to the closest valid tableau column ---
            // Find all valid target columns, then pick closest by index distance
            const sourceColPos = sourceType === 'tableau' ? sourceIdx : -1;
            let bestColIdx = -1;
            let bestDistance = Infinity;

            for (let colIdx = 0; colIdx < gameState.tableau.length; colIdx++) {
                // Can't move to the same column
                if (sourceType === 'tableau' && colIdx === sourceIdx) {
                    continue;
                }
                const col = gameState.tableau[colIdx];
                if (canPlaceOnTableau(col)) {
                    const distance = Math.abs(colIdx - sourceColPos);
                    if (distance < bestDistance) {
                        bestDistance = distance;
                        bestColIdx = colIdx;
                    }
                }
            }

            if (bestColIdx !== -1) {
                console.log(`Moving ${cardId} from ${sourceType} ${sourceIdx} to tableau ${bestColIdx}`);
                await gameState.move(sourceType, sourceIdx, 'tableau', bestColIdx);
                return;
            }

            // --- Priority 3: Try to move to a free cell ---
            let freeCellIdx = -1;
            for (let i = 0; i < gameState.freeCells.length; i++) {
                if (gameState.freeCells[i] === null) {
                    freeCellIdx = i;
                    break;
                }
            }

            if (freeCellIdx !== -1) {
                console.log(`Moving ${cardId} from ${sourceType} ${sourceIdx} to freecell ${freeCellIdx}`);
                await gameState.move(sourceType, sourceIdx, 'freecell', freeCellIdx);
                return;
            }

            // --- Priority 4: No valid move ---
            console.log(`No valid auto-move for ${cardId}: foundation blocked, no tableau moves, no free cells`);
        });
    }

    /**
     * Setup native HTML DnD drag events.
     * If drag-source and drag-index attributes are set, use them to build
     * structured drag data (for cards in free cells, foundations, etc.).
     * Otherwise fall back to plain card-id (for tableau cards handled by
     * TableauColumn's own dragstart override).
     */
    setupDrag() {
        const cardEl = this.shadowRoot.querySelector('.card');
        const cardId = this.getAttribute('card-id');
        const dragSource = this.getAttribute('drag-source');
        const dragIndex = this.getAttribute('drag-index');

        cardEl.addEventListener('dragstart', (e) => {
            if (dragSource !== null) {
                const dragData = { source: dragSource };
                if (dragIndex !== null) {
                    const idx = parseInt(dragIndex, 10);
                    if (dragSource === 'tableau') dragData.columnIndex = idx;
                    else if (dragSource === 'freecell') dragData.cellIndex = idx;
                    else if (dragSource === 'foundation') dragData.foundationIndex = idx;
                }
                e.dataTransfer.setData('text/plain', JSON.stringify(dragData));
            } else {
                e.dataTransfer.setData('text/plain', cardId);
            }
            e.dataTransfer.effectAllowed = 'move';
            cardEl.classList.add('dragging');
        });

        cardEl.addEventListener('dragend', () => {
            cardEl.classList.remove('dragging');
        });
    }
}

customElements.define('game-card', GameCard);
