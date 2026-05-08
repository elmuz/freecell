/**
 * Custom Element: <game-card>
 * Renders a single playing card with rank, suit, and color
 * Draggable by default for DnD
 */
class GameCard extends HTMLElement {
    static get observedAttributes() {
        return ['card-id', 'suit', 'rank', 'color', 'face-up'];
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
                    width: 80px;
                    height: 120px;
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
                    font-size: 16px;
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
     * Setup double-click to move card to its foundation
     */
    setupDoubleClick() {
        const cardEl = this.shadowRoot.querySelector('.card');
        const suit = this.getAttribute('suit');
        const rank = this.getAttribute('rank');
        const cardId = this.getAttribute('card-id');

        // Determine foundation index based on suit
        const suitToFoundationIdx = {
            'hearts': 0,
            'diamonds': 1,
            'clubs': 2,
            'spades': 3,
        };
        const foundationIdx = suitToFoundationIdx[suit];

        cardEl.addEventListener('dblclick', async (e) => {
            e.preventDefault();
            e.stopPropagation();
            console.log(`Double-clicked: ${cardId}, attempting move to foundation ${foundationIdx}`);

            // Check if move is valid
            const foundation = gameState.foundations[foundationIdx] || [];
            const topCard = foundation.length > 0 ? foundation[foundation. length - 1] : null;

            // Check if card can go to this foundation
            const rankOrder = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];
            const cardRankIdx = rankOrder.indexOf(rank);

            let canMove = false;
            if (!topCard && rank === 'A') {
                // Ace to empty foundation
                canMove = true;
            } else if (topCard && topCard.suit === suit) {
                // Same suit, check if next rank
                const topRankIdx = rankOrder.indexOf(topCard.rank);
                if (cardRankIdx === topRankIdx + 1) {
                    canMove = true;
                }
            }

            if (!canMove) {
                console.log(`Cannot move ${cardId} to foundation ${foundationIdx}: invalid move`);
                return; // Do nothing if not valid
            }

            // Determine source (where is this card currently?)
            // Check if it's in a free cell
            for (let i = 0; i < gameState.freeCells.length; i++) {
                if (gameState.freeCells[i] && gameState.freeCells[i].id === cardId) {
                    console.log(`Moving ${cardId} from freecell ${i} to foundation ${foundationIdx}`);
                    await gameState.move('freecell', i, 'foundation', foundationIdx);
                    return;
                }
            }

            // Check if it's in a tableau column
            for (let colIdx = 0; colIdx < gameState.tableau.length; colIdx++) {
                const col = gameState.tableau[colIdx];
                if (col && col.length > 0) {
                    const topCardInCol = col[col.length - 1];
                    if (topCardInCol.id === cardId) {
                        console.log(`Moving ${cardId} from tableau ${colIdx} to foundation ${foundationIdx}`);
                        await gameState.move('tableau', colIdx, 'foundation', foundationIdx);
                        return;
                    }
                }
            }

            // Check if it's in a foundation (already there, do nothing)
            console.log(`Card ${cardId} is already in foundation ${foundationIdx} or source not found`);
        });
    }

    /**
     * Setup native HTML DnD drag events
     */
    setupDrag() {
        const cardEl = this.shadowRoot.querySelector('.card');
        const cardId = this.getAttribute('card-id');

        cardEl.addEventListener('dragstart', (e) => {
            e.dataTransfer.setData('text/plain', cardId);
            e.dataTransfer.effectAllowed = 'move';
            cardEl.classList.add('dragging');
        });

        cardEl.addEventListener('dragend', () => {
            cardEl.classList.remove('dragging');
        });
    }
}

customElements.define('game-card', GameCard);
