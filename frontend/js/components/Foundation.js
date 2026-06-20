/**
 * Custom Element: <game-foundation>
 * Foundation pile (same suit, ascending A-K)
 * Shows suit symbol in empty slots
 */
import gameState from '../state/gameState.js';
import selectionState from '../state/selectionState.js';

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
        // Mouse tracking for tap detection (distinguish tap from drag)
        this._tapStartX = null;
        this._tapStartY = null;
    }

    connectedCallback() {
        gameState.addEventListener('state-changed', () => this.render());
        this.render();
        this.setupDrop();
        this.setupTapDetection();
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
                    width: 180px;
                    height: 252px;
                    border: 2px dashed #888;
                    border-radius: 10px;
                    padding:0;
                    box-sizing: border-box;
                    background: rgba(255,255,255,0.08);
                    touch-action: none;
                }
                .empty {
                    width: 100%;
                    height: 100%;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    color: #aaa;
                    font-size: 44px;
                }
                .suit-hint {
                    font-size: 44px;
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
                    drag-source="foundation"
                    drag-index="${this.foundationIndex}"
                ></game-card>
            ` : `
                <div class="empty">
                    <span class="suit-hint">${suitSymbol}</span>
                </div>
            `}
        `;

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

    setupTapDetection() {
        // Track mousedown position to distinguish tap from drag
        this.addEventListener('mousedown', (e) => {
            this._tapStartX = e.clientX;
            this._tapStartY = e.clientY;
        });

        // On click (after mouseup without significant movement), select the card
        this.addEventListener('click', (e) => {
            const dx = Math.abs(e.clientX - this._tapStartX);
            const dy = Math.abs(e.clientY - this._tapStartY);
            if (dx < 5 && dy < 5) {
                const cards = gameState.foundations[this.foundationIndex];
                if (cards.length > 0) {
                    const topCard = cards[cards.length - 1];
                    selectionState.selectCard('foundation', this.foundationIndex, topCard.id);
                    console.log(`Selected foundation card: ${topCard.id}`);
                }
            }
        });
    }
}

customElements.define('game-foundation', Foundation);
