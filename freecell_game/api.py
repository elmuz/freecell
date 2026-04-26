"""
FreeCell Solitaire - Flask API
Provides HTTP endpoints for game state and moves.
"""

from flask import Flask, jsonify
import json
from typing import Any

from freecell_game.game import Card, Rank, Suit, create_deck, shuffle_deck, deal_stock


app = Flask(__name__)


class FreeCellGame:
    """Game state and logic controller"""
    
    def __init__(self):
        self._game_state: dict = {}
        
    def init_game(self) -> dict:
        """Initialize a new game and return the initial state"""
        deck = create_deck()
        shuffled = shuffle_deck(deck)
        
        # Deal stock
        remaining, stock = deal_stock(shuffled, [])
        
        return {
            "stock": stock,
            "free_cells": [None, None, None, None],
            "tableau": [[] for _ in range(6)], 
            "foundations": [[], [], [], []]
        }
    
    def move_card(
        self,
        from_pile: str,
        from_idx: int, 
        to_pile: str,
        to_idx: int
    ) -> dict:
        """
        Apply a move and return the new game state.
        
        Valid source piles: "stock", "free_cells", "tableau"
        Valid destination piles: "tableau", "foundations"
        Card can be moved from tableau (last card in column)
        Foundation cards can be moved back to stock from foundation
        """
        raise NotImplementedError("Move logic will be implemented")
    
    def get_move_validations(self) -> dict:
        """Get what moves are currently valid"""
        return {"valid_moves": []}


game: FreeCellGame | None = None


@app.route("/newgame", methods=["POST"])
def new_game():
    """Start a new game"""
    global game
    game = FreeCellGame()
    state = game.init_game()
    return jsonify({"status": "ok", "state": state})


@app.route("/state", methods=["GET"])
def get_state():
    """Get current game state"""
    if game is None:
        return jsonify({"error": "No game active"}), 400
    
    return jsonify(game._game_state)


@app.route("/move", methods=["POST"])
def do_move():
    """Perform a player move"""
    if game is None:
        return jsonify({"error": "No game active"}), 400
    
    data = request.get_json()
    from_pile = data["from_pile"]
    from_idx = data["from_idx"]
    to_pile = data["to_pile"]
    to_idx = data["to_idx"]
    
    # Apply move and get new state
    state = game.move_card(from_pile, from_idx, to_pile, to_idx)
    return jsonify(state)


@app.route("/valid-moves", methods=["GET"])
def get_valid_moves():
    """Get currently valid moves"""
    if game is None:
        return jsonify({"error": "No game active"}), 400
    
    return jsonify(game.get_valid_moves())


@app.route("/reshuffle", methods=["POST"])
def reshuffle():
    """Reshuffle the stock deck"""
    if game is None:
        return jsonify({"error": "No game active"}), 400
    
    raise NotImplementedError("Reshuffle logic TBD")


if __name__ == "__main__":
    app.run(debug=True, port=5000)
