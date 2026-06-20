/**
 * Custom Element: <tableau-column>
 * Renders a tableau column with stacked cards (38px offset per card)
 */
import gameState from '../state/gameState.js';

class TableauColumn extends HTMLElement {
    static get observedAttributes() {
        return ['column-index'];
    }

    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
        this.columnIndex = parseInt(this.getAttribute('column-index')) || 0;
    }

    connectedCallback() {
        gameState.addEventListener('state-changed', () => this.render());
        this.render();
        this.setupDrop();
    }

    attributeChangedCallback() {
        this.columnIndex = parseInt(this.getAttribute('column-index')) || 0;
        this.render();
    }

    render() {
        const cards = gameState.tableau[this.columnIndex] || [];
        const cardOffset = 70;

        this.shadowRoot.innerHTML = `
            <style>
                :host {
                    display: block;
                    width: 180px;
                    min-height: 370px;
                    border: 2px dashed #888;
                    border-radius: 10px;
                    padding: 0;
                    box-sizing: border-box;
                    position: relative;
                    background: rgba(255,255,255,0.08);
                }
                .cards-container {
                    position: relative;
                    width: 100%;
                    min-height: 252px;
                }
                game-card {
                    position: absolute;
                    top: 0;
                    left: 0;
                    transition: top 0.2s ease;
                }
            </style>
            <div class="cards-container">
                ${cards.map((card, index) => `
                    <game-card
                        card-id="${card.id}"
                        suit="${card.suit}"
                        rank="${card.rank}"
                        color="${card.color}"
                        face-up="${card.isFaceUp}"
                        style="top: ${index * cardOffset}px; z-index: ${index + 1}"
                        data-card-index="${index}"
                    ></game-card>
                `).join('')}
            </div>
        `;

        setTimeout(() => {
            const cardElements = this.shadowRoot.querySelectorAll('game-card');
            cardElements.forEach((cardEl) => {
                const cardIndex = parseInt(cardEl.getAttribute('data-card-index'));
                cardEl.addEventListener('dragstart', (e) => {
                    this.handleCardDragStart(e, cardIndex);
                });
            });
        }, 0);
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
                let sourceType, sourceIdx, numCards = 1;

                if (parsed.source === 'tableau') {
                    sourceType = 'tableau';
                    sourceIdx = parsed.columnIndex;
                    numCards = parsed.stackIds ? parsed.stackIds.length : 1;
                } else if (parsed.source === 'freecell') {
                    sourceType = 'freecell';
                    sourceIdx = parsed.cellIndex;
                } else if (parsed.source === 'foundation') {
                    sourceType = 'foundation';
                    sourceIdx = parsed.foundationIndex;
                } else {
                    return;
                }

                console.log(`Moving from ${sourceType} ${sourceIdx} to tableau ${this.columnIndex}, numCards=${numCards}`);
                await gameState.move(sourceType, sourceIdx, 'tableau', this.columnIndex, numCards);
            } catch (err) {
                console.error('Error during drop:', err);
            }
        });
    }

    handleCardDragStart(e, cardIndex) {
        const cards = gameState.tableau[this.columnIndex] || [];
        const stack = cards.slice(cardIndex);
        const stackIds = stack.map(card => card.id);

        const dragData = {
            source: 'tableau',
            columnIndex: this.columnIndex,
            cardIndex: cardIndex,
            stackIds: stackIds
        };
        console.log('Drag start from tableau:', dragData);
        e.dataTransfer.setData('text/plain', JSON.stringify(dragData));
        e.dataTransfer.effectAllowed = 'move';
    }
}

customElements.define('tableau-column', TableauColumn);
