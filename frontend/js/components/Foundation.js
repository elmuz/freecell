/**
 * Custom Element: <game-foundation>
 * Foundation pile (same suit, ascending A-K)
 * Shows suit symbol in empty slots
 */
import gameState from '../state/gameState.js';

class Foundation extends HTMLElement {
    static get observedAttributes() {
        return ['foundation-index'];
    }

    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
        this.foundationIndex = parseInt(this.getAttribute('foundation-index')) || 0;
        // Map foundation index to suit symbol
        this.suitSymbols = ['♥', '♦', '♣', '♠'];
        this.suitNames = ['hearts', 'diamonds', 'clubs', 'spades'];
    }

    connectedCallback() {
        gameState.addEventListener('state-changed', () => this.render());
        this.render();
        this.setupDrop();
    }

    attributeChangedCallback() {
        this.render();
    }

    render() {
        const cards = gameState.foundations[this.foundationIndex];
        const topCard = cards.length > 0 ? cards[cards.length - 1] : null;
        const suitSymbol = this.suitSymbols[this.foundationIndex];
        const suitName = this.suitNames[this.foundationIndex];

        this.shadowRoot.innerHTML = `
            <style>
                :host {
                    display: block;
                    width: 80px;
                    height: 120px;
                    border: 2px dashed #666;
                    border-radius: 8px;
                    padding:0;
                    box-sizing: border-box;
                    background: rgba(255,255,255,0.1);
                }
                .empty {
                    width: 100%;
                    height: 100%;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    color: #aaa;
                    font-size: 36px;
                }
                .suit-hint {
                    font-size: 36px;
                    opacity: 0.3;
                }
            </style>
            ${topCard ? `
                <game-card
                    card-id="${topCard.id}"
                    suit="${topCard.suit}"
                    rank="${topCard.rank}"
                    color="${topCard.color}"
                    face-up="${topCard.isFaceUp}"
                ></game-card>
            ` : `
                <div class="empty">
                    <span class="suit-hint">${suitSymbol}</span>
                </div>
            `}
        `;

        if (topCard) {
            setTimeout(() => {
                const cardEl = this.shadowRoot.querySelector('game-card');
                if (cardEl) {
                    cardEl.addEventListener('dragstart', (e) => {
                        this.handleCardDragStart(e);
                    });
                }
            }, 0);
        }
    }

    setupDrop() {
        this.addEventListener('dragover', (e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
            this.style.borderColor = '#ff0';
        });

        this.addEventListener('dragleave', () => {
            this.style.borderColor = '#666';
        });

        this.addEventListener('drop', async (e) => {
            e.preventDefault();
            this.style.borderColor = '#666';
            const data = e.dataTransfer.getData('text/plain');
            if (!data) return;

            try {
                const parsed = JSON.parse(data);
                let sourceType, sourceIdx;

                if (parsed.source === 'tableau') {
                    sourceType = 'tableau';
                    sourceIdx = parsed.columnIndex;
                } else if (parsed.source === 'freecell') {
                    sourceType = 'freecell';
                    sourceIdx = parsed.cellIndex;
                } else if (parsed.source === 'foundation') {
                    sourceType = 'foundation';
                    sourceIdx = parsed.foundationIndex;
                } else {
                    return;
                }

                console.log(`Moving from ${sourceType} ${sourceIdx} to foundation ${this.foundationIndex}`);
                await gameState.move(sourceType, sourceIdx, 'foundation', this.foundationIndex);
            } catch (err) {
                console.error('Error during drop to foundation:', err);
            }
        });
    }

    handleCardDragStart(e) {
        const cards = gameState.foundations[this.foundationIndex];
        if (!cards.length) return;

        const topCard = cards[cards.length - 1];
        const dragData = {
            source: 'foundation',
            foundationIndex: this.foundationIndex
        };
        e.dataTransfer.setData('text/plain', JSON.stringify(dragData));
        e.dataTransfer.effectAllowed = 'move';
    }
}

customElements.define('game-foundation', Foundation);
