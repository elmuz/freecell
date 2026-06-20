/**
 * Custom Element: <game-card>
 * Renders a single playing card with rank, suit, and color.
 * Draggable by default for DnD.
 *
 * Rich card face design with:
 *   - Corner rank + suit markers (top-left + bottom-right)
 *   - Standard two-column pip layout for number cards
 *   - Large centered letter for face cards, large symbol for Ace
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
     * Build the center pip pattern for a number card.
     *
     * Uses column-based layout:
     *   - 2, 3: single column, stacked vertically
     *   - 4, 6: two columns (2+2, 3+3)
     *   - 5, 7, 8, 9, 10: three columns with centered middle
     *     (2+1+2, 3+1+3, 3+2+3, 4+1+4, 4+2+4)
     */
    _buildPipPattern(rank, suitSymbol, symClass) {
        const s = `<span class="${symClass}">${suitSymbol}</span>`;

        // Each entry = count of symbols in that column
        const patterns = {
            '2':  [2],           // single column, 2 stacked
            '3':  [3],           // single column, 3 stacked
            '4':  [2, 2],        // two columns, 2+2
            '5':  [2, 1, 2],     // three columns, 2+1+2
            '6':  [3, 3],        // two columns, 3+3
            '7':  [3, 1, 3],     // three columns, 3+1+3
            '8':  [3, 2, 3],     // three columns, 3+2+3
            '9':  [4, 1, 4],     // three columns, 4+1+4
            '10': [4, 2, 4],     // three columns, 4+2+4
        };

        const cols = patterns[rank];
        if (!cols) return '';

        if (cols.length === 1) {
            return `
                <div class="pip-col-1">
                    ${Array(cols[0]).fill(s).join('')}
                </div>
            `;
        }

        const gridClass = cols.length === 2 ? 'pip-grid-2col' : 'pip-grid-3col';
        return `
            <div class="${gridClass}">
                ${cols.map((count, i) => `
                    <div class="pip-col ${i === 1 && cols.length === 3 ? 'pip-col-center' : ''}">
                        ${Array(count).fill(s).join('')}
                    </div>
                `).join('')}
            </div>
        `;
    }

    /**
     * Build the center pattern for a card based on rank and suit symbol.
     */
    _buildCenterPattern(rank, suitSymbol, color) {
        const symClass = color === 'red' ? 'sym-red' : 'sym-black';
        const s = suitSymbol;

        switch (rank) {
            case 'A':
                return `
                    <div class="center-layout ace-layout">
                        <span class="ace-sym ${symClass}">${s}</span>
                    </div>
                `;
            case '2': case '3': case '4': case '5':
            case '6': case '7': case '8': case '9': case '10':
                return this._buildPipPattern(rank, s, symClass);
            case 'J': case 'Q': case 'K':
                return `
                    <div class="center-layout face-layout">
                        <span class="face-letter ${symClass}">${rank}</span>
                    </div>
                `;
            default:
                return '';
        }
    }

    /**
     * Render card content with rich face design.
     */
    render() {
        const suit = this.getAttribute('suit') || 'hearts';
        const rank = this.getAttribute('rank') || 'A';
        const color = this.getAttribute('color') || 'red';
        const faceUp = this.getAttribute('face-up') !== 'false';

        // Suit symbols
        const suitSymbols = {
            'hearts': '♥',
            'diamonds': '♦',
            'clubs': '♣',
            'spades': '♠'
        };
        const suitSymbol = suitSymbols[suit] || '?';
        const centerPattern = this._buildCenterPattern(rank, suitSymbol, color);

        this.shadowRoot.innerHTML = `
            <style>
                :host {
                    display: inline-block;
                    width: 180px;
                    height: 252px;
                    margin: 0;
                }
                .card {
                    width: 100%;
                    height: 100%;
                    background: white;
                    border: 1px solid #333;
                    border-radius: 10px;
                    position: relative;
                    padding: 0;
                    box-sizing: border-box;
                    cursor: grab;
                    user-select: none;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    box-shadow: 0 2px 6px rgba(0,0,0,0.25);
                    overflow: hidden;
                    color: ${color === 'red' ? '#cc0000' : '#111'};
                }
                .card.dragging {
                    opacity: 0.5;
                }
                .face-down {
                    background: linear-gradient(135deg, #1a7b1a 0%, #145c14 100%);
                    border-color: #0f4f0f;
                }
                .face-down::after {
                    content: '♠♥♦♣';
                    position: absolute;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%);
                    font-size: 48px;
                    color: rgba(255,255,255,0.15);
                    letter-spacing: 8px;
                }

                /* ---- Corner markers ---- */
                .corner {
                    position: absolute;
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    line-height: 1;
                    z-index: 2;
                }
                .corner-tl {
                    top: 6px;
                    left: 8px;
                }
                .corner-br {
                    bottom: 6px;
                    right: 8px;
                    transform: rotate(180deg);
                }
                .corner .rank {
                    font-size: 26px;
                    font-weight: bold;
                    letter-spacing: -1px;
                }
                .corner .suit {
                    font-size: 22px;
                    margin-top: -3px;
                }

                /* ---- Center pattern ---- */
                .center-area {
                    position: absolute;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%);
                    z-index: 1;
                    width: 100%;
                    box-sizing: border-box;
                }

                .center-layout {
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    justify-content: center;
                }

                /* Symbol colors */
                .sym-red {
                    color: #cc0000;
                }
                .sym-black {
                    color: #111;
                }

                /* ---- Ace: large center symbol ---- */
                .ace-layout {
                    min-height: 100px;
                    justify-content: center;
                }
                .ace-sym {
                    font-size: 80px;
                    line-height: 1;
                }

                /* ---- Pip layouts ---- */
                /* Single column (2, 3) */
                .pip-col-1 {
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    gap: 0;
                    line-height: 1;
                }
                .pip-col-1 span {
                    font-size: 30px;
                    line-height: 1;
                }

                /* Two columns (4, 6) */
                .pip-grid-2col {
                    display: flex;
                    flex-direction: row;
                    justify-content: center;
                    gap: 18px;
                }

                /* Three columns (5, 7, 8, 9, 10) */
                .pip-grid-3col {
                    display: flex;
                    flex-direction: row;
                    justify-content: center;
                    gap: 10px;
                }

                .pip-col {
                    display: flex;
                    flex-direction: column;
                    align-items: center;
                    gap: 0;
                    line-height: 1;
                }
                .pip-col span {
                    font-size: 30px;
                    line-height: 1;
                }
                .pip-col-center {
                    justify-content: center;
                }

                /* ---- Face cards (J, Q, K) ---- */
                .face-layout {
                    width: 100%;
                    height: 120px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                }
                .face-letter {
                    font-size: 96px;
                    font-weight: bold;
                    line-height: 1;
                    text-shadow: 0 0 12px rgba(255,255,255,0.8);
                }
            </style>
            <div class="card ${faceUp ? '' : 'face-down'}" draggable="true">
                ${faceUp ? `
                    <div class="corner corner-tl">
                        <span class="rank">${rank}</span>
                        <span class="suit">${suitSymbol}</span>
                    </div>
                    <div class="corner corner-br">
                        <span class="rank">${rank}</span>
                        <span class="suit">${suitSymbol}</span>
                    </div>
                    <div class="center-area">
                        ${centerPattern}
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