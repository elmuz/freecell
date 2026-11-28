"""Tests for the UX-oriented API additions.

Covers seeded deals (shareable game numbers), the move log returned by
/api/move, atomic undo of an auto-play cascade, the concrete /api/hint move
and position restore.
"""

from fastapi.testclient import TestClient

import main as app_module
from main import Card, GameState

client = TestClient(app_module.app)


def _layout(state: dict) -> list:
    return [[c["id"] for c in col] for col in state["tableau"]]


def test_seeded_deal_is_reproducible():
    first = client.post("/api/deal", json={"seed": 4242}).json()
    second = client.post("/api/deal", json={"seed": 4242}).json()
    assert first["gameNumber"] == 4242
    assert _layout(first) == _layout(second)
    other = client.post("/api/deal", json={"seed": 4243}).json()
    assert _layout(other) != _layout(first)


def test_deal_without_body_still_works():
    response = client.post("/api/deal")
    assert response.status_code == 200
    assert response.json()["gameNumber"] > 0


def test_move_returns_ordered_steps_with_card_ids():
    client.post("/api/deal", json={"seed": 7})
    state = client.get("/api/state").json()
    # Find a legal tableau -> free cell move.
    col = next(i for i, c in enumerate(state["tableau"]) if c)
    target = next(i for i, c in enumerate(state["freeCells"]) if c is None)
    response = client.post(
        "/api/move",
        json={
            "source_type": "tableau",
            "source_idx": col,
            "target_type": "freecell",
            "target_idx": target,
            "num_cards": 1,
            "auto_play": False,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["moves"][0]["card_ids"] == [state["tableau"][col][-1]["id"]]
    assert body["moves"][0]["auto"] is False


def test_auto_play_cascade_is_one_undo_step():
    g = app_module.game
    g.__init__()
    g.tableau = [[] for _ in range(8)]
    ace = Card("hearts", "A")
    two = Card("hearts", "2")
    g.tableau[0] = [two, ace]  # ace on top, 2 buried
    # The other two aces are already home, so once the heart ace lands the
    # position is trivially solvable and the whole cascade auto-plays.
    g.foundations[2] = [Card("clubs", "A")]
    g.foundations[3] = [Card("spades", "A")]
    g.suit_to_foundation = {suit: i for i, suit in enumerate(Card.SUITS)}

    response = client.post(
        "/api/move",
        json={"source_type": "tableau", "source_idx": 0, "target_type": "foundation", "target_idx": 0},
    )
    assert response.status_code == 200
    body = response.json()
    # Ace to foundation, then the auto-play cascade must put the 2 up too.
    assert [step["card_ids"] for step in body["moves"]] == [["hearts-A"], ["hearts-2"]]
    assert body["moves"][1]["auto"] is True
    assert len(body["foundations"][0]) == 2

    undo = client.post("/api/undo")
    assert undo.status_code == 200
    assert undo.json()["foundations"][0] == []
    assert [c["id"] for c in undo.json()["tableau"][0]] == ["hearts-2", "hearts-A"]
    assert [c["id"] for c in undo.json()["foundations"][2]] == ["clubs-A"]
    # A second undo must now fail: the cascade was a single step.
    assert client.post("/api/undo").status_code == 400


def test_auto_play_can_be_disabled():
    g = app_module.game
    g.__init__()
    g.tableau = [[] for _ in range(8)]
    g.tableau[0] = [Card("hearts", "2"), Card("hearts", "A")]
    g.suit_to_foundation = {suit: i for i, suit in enumerate(Card.SUITS)}

    body = client.post(
        "/api/move",
        json={
            "source_type": "tableau",
            "source_idx": 0,
            "target_type": "foundation",
            "target_idx": 0,
            "auto_play": False,
        },
    ).json()
    assert len(body["moves"]) == 1
    assert len(body["foundations"][0]) == 1


def test_hint_returns_a_concrete_legal_move():
    client.post("/api/deal", json={"seed": 99})
    hint = client.get("/api/hint").json()
    assert hint["move"] is not None
    move = hint["move"]
    before = client.get("/api/state").json()
    response = client.post(
        "/api/move",
        json={
            "source_type": move["source_type"],
            "source_idx": move["source_idx"],
            "target_type": move["target_type"],
            "target_idx": move["target_idx"],
            "num_cards": move["num_cards"],
            "auto_play": False,
        },
    )
    assert response.status_code == 200, f"hint suggested an illegal move: {move}"
    assert before["gameNumber"] == 99


def test_hint_prefers_safe_foundation_move():
    g = app_module.game
    g.__init__()
    g.tableau = [[] for _ in range(8)]
    g.tableau[0] = [Card("spades", "K"), Card("hearts", "A")]
    g.suit_to_foundation = {suit: i for i, suit in enumerate(Card.SUITS)}
    hint = client.get("/api/hint").json()["move"]
    assert hint["target_type"] == "foundation"
    assert hint["card_ids"] == ["hearts-A"]


def test_restore_rebuilds_position_and_clears_history():
    client.post("/api/deal", json={"seed": 123})
    saved = client.get("/api/state").json()
    client.post("/api/deal", json={"seed": 321})
    restored = client.post(
        "/api/restore",
        json={
            "freeCells": saved["freeCells"],
            "foundations": saved["foundations"],
            "tableau": saved["tableau"],
            "gameNumber": saved["gameNumber"],
            "seed": saved["seed"],
        },
    ).json()
    assert _layout(restored) == _layout(saved)
    assert restored["gameNumber"] == 123
    assert restored["canUndo"] is False
    assert restored["moveCount"] == 0


def test_state_exposes_move_count_and_game_number():
    client.post("/api/deal", json={"seed": 555})
    state = client.get("/api/state").json()
    assert state["gameNumber"] == 555
    assert state["moveCount"] == 0


def test_game_state_deal_accepts_seed():
    g = GameState()
    g.deal(seed=1)
    layout_one = [[c.id for c in col] for col in g.tableau]
    g.deal(seed=1)
    assert [[c.id for c in col] for col in g.tableau] == layout_one
    assert g.game_number == 1
