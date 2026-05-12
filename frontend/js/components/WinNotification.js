/**
 * Custom Element: <win-notification>
 * Shows a win message when the game is completed
 */
class WinNotification extends HTMLElement {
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
                    display: none;
                    position: fixed;
                    top: 0;
                    left: 0;
                    width: 100%;
                    height: 100%;
                    background: rgba(0, 0, 0, 0.7);
                    z-index: 1000;
                    justify-content: center;
                    align-items: center;
                }
                :host(.show) {
                    display: flex;
                }
                .modal {
                    background: linear-gradient(135deg, #1a7b1a 0%, #2d8f2d 100%);
                    border: 3px solid #ffd700;
                    border-radius: 16px;
                    padding: 40px;
                    text-align: center;
                    box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5);
                    animation: slideIn 0.5s ease-out;
                }
                @keyframes slideIn {
                    from {
                        transform: translateY(-100px);
                        opacity: 0;
                    }
                    to {
                        transform: translateY(0);
                        opacity: 1;
                    }
                }
                h1 {
                    color: #ffd700;
                    font-size: 48px;
                    margin: 0 0 20px 0;
                    text-shadow: 2px 2px 4px rgba(0, 0, 0, 0.5);
                }
                p {
                    color: white;
                    font-size: 20px;
                    margin: 0 0 30px 0;
                }
                button {
                    padding: 12px 32px;
                    font-size: 18px;
                    cursor: pointer;
                    border: 2px solid #ffd700;
                    border-radius: 8px;
                    background: rgba(255, 215, 0, 0.2);
                    color: #ffd700;
                    font-weight: bold;
                    transition: all 0.3s;
                }
                button:hover {
                    background: rgba(255, 215, 0, 0.4);
                    transform: scale(1.05);
                }
            </style>
            <div class="modal">
                <h1>🎉 You Win! 🎉</h1>
                <p>Congratulations! You completed the game!</p>
                <button id="new-game-btn">Play Again</button>
            </div>
        `;

        this.shadowRoot.getElementById('new-game-btn').addEventListener('click', () => {
            this.hide();
            if (window.gameState) {
                window.gameState.deal();
            }
        });
    }

    show() {
        this.classList.add('show');
    }

    hide() {
        this.classList.remove('show');
    }
}

customElements.define('win-notification', WinNotification);
