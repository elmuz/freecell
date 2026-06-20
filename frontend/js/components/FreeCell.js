/**
 * Custom Element: <free-cell>
 * Single card slot (1 card max)
 * Drop target for any card
 */
import gameState from '../state/gameState.js';
import selectionState from '../state/selectionState.js';

class FreeCell extends HTMLElement {
    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
        this.cellIndex = parseInt(this.getAttribute('cell-index')) || 0;
    }

    connectedCallback() {
        gameState.addEventListener('state-changed', () => this.render());
        this.render();
        this.setupDrop();
        this.setupTapDetection();
    }

    render() {
        const card = gameState.freeCells[this.cellIndex];
        this.shadowRoot.innerHTML = `
            <style>
                :host {
                    display: block;
                    width: 180px;
                    height: 252px;
                    border: 2px dashed #888;
                    border-radius: 10px;
                    padding: 0;
                    box-sizing: border-box;
                    background: rgba(255,255,255,0.08);
                    touch-action: none;
                }
                :host(.selected) {
                    border-color: #ffd700;
                    border-style: solid;
                }
                .empty {
                    width: 100%;
                    height: 100%;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    color: #aaa;
                    font-size: 24px;
                }
            </style>
            ${card ? `
                <game-card
                    card-id="${card.id}"
                    suit="${card.suit}"
                    rank="${card.rank}"
                    color="${card.color}"
                    face-up="${card.isFaceUp}"
                    drag-source="freecell"
                    drag-index="${this.cellIndex}"
                ></game-card>
            ` : `
                <div class="empty">F${this.cellIndex + 1}</div>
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

                console.log(`Moving from ${sourceType} ${sourceIdx} to free cell ${this.cellIndex}`);
                await gameState.move(sourceType, sourceIdx, 'freecell', this.cellIndex);
            } catch (err) {
                console.error('Error during drop:', err);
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
                const card = gameState.freeCells[this.cellIndex];
                if (card) {
                    selectionState.selectCard('freecell', this.cellIndex, card.id);
                    console.log(`Selected free cell card: ${card.id}`);
                }
            }
        });
    }
}

customElements.define('free-cell', FreeCell);
