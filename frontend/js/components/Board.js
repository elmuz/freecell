/**
 * Custom Element: <game-board>
 * Renders full FreeCell board: 4 FreeCells, 4 Foundations, 8 TableauColumns
 */
class GameBoard extends HTMLElement {
    constructor() {
        super();
        this.attachShadow({ mode: 'open' });
    }

    connectedCallback() {
        this.render();
    }

    render() {
        this.shadowRoot.innerHTML = `
            <style>
                :host {
                    display: block;
                    padding: 40px;
                }
                .board {
                    max-width: 2200px;
                    margin: 0 auto;
                }
                .top-row {
                    display: flex;
                    justify-content: space-between;
                    margin-bottom: 80px;
                    gap: 40px;
                }
                .free-cells, .foundations {
                    display: flex;
                    gap: 36px;
                }
                .tableau {
                    display: flex;
                    gap: 36px;
                    justify-content: center;
                }
            </style>
            <div class="board">
                <div class="top-row">
                    <div class="free-cells">
                        ${[0,1,2,3].map(i => `<free-cell cell-index="${i}"></free-cell>`).join('')}
                    </div>
                    <div class="foundations">
                        ${[0,1,2,3].map(i => `<game-foundation foundation-index="${i}"></game-foundation>`).join('')}
                    </div>
                </div>
                <div class="tableau">
                    ${[0,1,2,3,4,5,6,7].map(i => `<tableau-column column-index="${i}"></tableau-column>`).join('')}
                </div>
            </div>
        `;
    }
}

customElements.define('game-board', GameBoard);
