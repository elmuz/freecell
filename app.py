"""
FreeCell Solitaire - Flask Web Server
Provides REST API for the game frontend.
"""

from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from freecell_game import new_game, move_card, undo_move, move_stack, supermove
import os

app = Flask(__name__)
CORS(app)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Store active game state (single game for now)
game_state = None


@app.route("/")
def index():
    """Serve the main HTML page"""
    return send_file(os.path.join(BASE_DIR, "index.html"))


@app.route("/style.css")
def serve_css():
    """Serve the CSS file"""
    response = send_file(os.path.join(BASE_DIR, "style.css"), mimetype="text/css")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.route("/game.js")
def serve_js():
    """Serve the JavaScript file"""
    return send_file(
        os.path.join(BASE_DIR, "game.js"), mimetype="application/javascript"
    )


@app.route("/api/new-game", methods=["POST"])
def api_new_game():
    """Start a new game"""
    global game_state
    game_state = new_game()
    return jsonify({"success": True, "state": game_state.to_dict()})


@app.route("/api/state", methods=["GET"])
def api_get_state():
    """Get current game state"""
    global game_state
    if game_state is None:
        return jsonify({"success": False, "error": "No active game"}), 400
    return jsonify({"success": True, "state": game_state.to_dict()})


@app.route("/api/move", methods=["POST"])
def api_move():
    """Perform a move"""
    global game_state
    if game_state is None:
        return jsonify({"success": False, "error": "No active game"}), 400

    data = request.get_json()
    from_type = data.get("from_type")
    from_idx = data.get("from_idx")
    to_type = data.get("to_type")
    to_idx = data.get("to_idx")

    if None in (from_type, from_idx, to_type, to_idx):
        return jsonify({"success": False, "error": "Missing move parameters"}), 400

    success, message = move_card(game_state, from_type, from_idx, to_type, to_idx)
    return jsonify(
        {
            "success": success,
            "message": message,
            "state": game_state.to_dict() if success else None,
        }
    )


@app.route("/api/move-stack", methods=["POST"])
def api_move_stack():
    """Perform a stack move (multiple cards)"""
    global game_state
    if game_state is None:
        return jsonify({"success": False, "error": "No active game"}), 400

    data = request.get_json()
    from_col = data.get("from_col")
    to_col = data.get("to_col")
    num_cards = data.get("num_cards")

    if None in (from_col, to_col, num_cards):
        return jsonify({"success": False, "error": "Missing parameters"}), 400

    success, message = move_stack(game_state, from_col, to_col, num_cards)
    return jsonify(
        {
            "success": success,
            "message": message,
            "state": game_state.to_dict() if success else None,
        }
    )


@app.route("/api/supermove", methods=["POST"])
def api_supermove():
    """Perform a supermove - automatically use free cells to move stacks"""
    global game_state
    if game_state is None:
        return jsonify({"success": False, "error": "No active game"}), 400

    data = request.get_json()
    from_col = data.get("from_col")
    to_col = data.get("to_col")
    num_cards = data.get("num_cards")

    if None in (from_col, to_col, num_cards):
        return jsonify({"success": False, "error": "Missing parameters"}), 400

    success, message = supermove(game_state, from_col, to_col, num_cards)
    return jsonify(
        {
            "success": success,
            "message": message,
            "state": game_state.to_dict() if success else None,
        }
    )


def api_undo():
    """Undo the last move"""
    global game_state
    if game_state is None:
        return jsonify({"success": False, "error": "No active game"}), 400

    success, message = undo_move(game_state)
    return jsonify(
        {
            "success": success,
            "message": message,
            "state": game_state.to_dict() if success else None,
        }
    )


@app.route("/api/hint", methods=["GET"])
def api_hint():
    """Get a hint for possible moves"""
    global game_state
    if game_state is None:
        return jsonify({"success": False, "error": "No active game"}), 400

    hints = []

    # Check free cells -> foundations
    for i, card in enumerate(game_state.free_cells):
        if card:
            f_idx = game_state.can_move_to_foundation(card)
            if f_idx is not None:
                hints.append(f"Move {card} from free cell {i} to foundation")

    # Check tableau -> foundations
    for i, col in enumerate(game_state.tableau):
        if col:
            card = col[-1]
            f_idx = game_state.can_move_to_foundation(card)
            if f_idx is not None:
                hints.append(f"Move {card} from column {i} to foundation")

    # Check tableau -> tableau moves
    for i, col in enumerate(game_state.tableau):
        if col:
            card = col[-1]
            for j, target in enumerate(game_state.tableau):
                if j != i and game_state.can_move_to_tableau(card, j):
                    hints.append(f"Move {card} from column {i} to column {j}")

    return jsonify(
        {
            "success": True,
            "hints": hints[:5],  # Limit to 5 hints
        }
    )


if __name__ == "__main__":
    print("Starting FreeCell server at http://localhost:5000")
    app.run(debug=True, port=5000)
