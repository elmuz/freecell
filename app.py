"""
FreeCell Solitaire - Flask Web Server
"""

from flask import Flask, jsonify
from freecell_game.game import create_deck, shuffle_deck

app = Flask(__name__)


@app.route("/")
def index():
    return open("index.html").read()


@app.route("/newgame", methods=["POST"])
def new_game():
    """Create a new game"""
    deck = create_deck()
    shuffled = shuffle_deck(deck)
    
    # 45 cards to tableau (0-44), remainder to stock (27-39)
    stock = []
    tableau = [[], [], [], [], [], []]
    
    # Stack cards into tableau columns
    # Classic FreeCell: 7 columns, 5 cards each = 35 cards
    # But we use a 7-column triangulation: row 0 has 7, row 1 has 6, etc.
    
    dealt = {}
    for i, card in enumerate(shuffled):
        if i < 27:
            # Stock cards
            stock.append(card)
        elif i < 45:
            # Tableau
            col_idx = (i // 7) - 1 if i < 21 else i // 6
            tableau[col_idx].append(card) if col_idx < 6 else dealt.append(card)
        else:
            dealt.append(card)
    
    return jsonify({"status": "ok"})


@app.route("/state")
def get_state():
    return jsonify({"status": "ok"})


@app.route("/reshuffle", methods=["POST"])
def reshuffle():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
