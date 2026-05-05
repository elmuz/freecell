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
