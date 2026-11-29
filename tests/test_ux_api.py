"""Tests for the UX-oriented API additions.

Covers seeded deals (shareable game numbers), the move log returned by
/api/move, atomic undo of an auto-play cascade, the concrete /api/hint move
and position restore.
"""

from conftest import Browser
from fastapi.testclient import TestClient

import main as app_module
from main import Card, GameState

browser = Browser(TestClient(app_module.app))


def _layout(state: dict) -> list:
    return [[c["id"] for c in col] for col in state["tableau"]]


def test_seeded_deal_is_reproducible():
    first = browser.deal(4242).json()
    second = browser.deal(4242).json()
    assert first["gameNumber"] == 4242
    assert _layout(first) == _layout(second)
    other = browser.deal(4243).json()
    assert _layout(other) != _layout(first)


def test_deal_without_body_still_works():
    response = browser.deal()
    assert response.status_code == 200
    assert response.json()["gameNumber"] > 0


def test_move_returns_ordered_steps_with_card_ids():
    browser.deal(7)
    state = browser.state().json()
    # Find a legal tableau -> free cell move.
    col = next(i for i, c in enumerate(state["tableau"]) if c)
    target = next(i for i, c in enumerate(state["freeCells"]) if c is None)
    response = browser.move(
        {
            "source_type": "tableau",
            "source_idx": col,
            "target_type": "freecell",
            "target_idx": target,
            "num_cards": 1,
            "auto_play": False,
        }
    )
    assert response.status_code == 200
    body = response.json()
    assert body["moves"][0]["card_ids"] == [state["tableau"][col][-1]["id"]]
    assert body["moves"][0]["auto"] is False


def _find_cascade(seeds=range(1, 120)):
    """Find a real deal and move where the safe-foundation cascade fires.

    The position cannot be injected any more - the API only accepts a deal and
    an action list - so the test searches real deals for the situation instead
    of building one by hand.
    """
    for seed in seeds:
        game = GameState()
        game.deal(seed)
        for move in game._get_legal_moves():
            clone = game._clone()
            if not clone.move_card(*move):
                continue
            mark = len(clone._history)
            clone.partial_resolve()
            if len(clone._history) > mark:
                return seed, {
                    "source_type": move[0],
                    "source_idx": move[1],
                    "target_type": move[2],
                    "target_idx": move[3],
                    "num_cards": 1,
                }
    return None


def test_auto_play_cascade_is_one_undo_step():
    found = _find_cascade()
    assert found, "no cascading deal in the search window"
    seed, move = found

    browser.deal(seed)
    before = browser.state().json()
    body = browser.move(move).json()

    # The move, then everything the cascade did, in order.
    assert len(body["moves"]) >= 2
    assert body["moves"][0]["auto"] is False
    assert all(step["auto"] for step in body["moves"][1:])
    # ...but only one user action, whatever the cascade moved.
    assert len(body["steps"]) == 1
    assert len(body["steps"][0]["auto"]) == len(body["moves"]) - 1

    undone = browser.undo().json()
    assert undone["tableau"] == before["tableau"]
    assert undone["foundations"] == before["foundations"]
    # A second undo must fail: the cascade was never its own step.
    assert browser.undo().status_code == 400


def test_auto_play_can_be_disabled():
    found = _find_cascade()
    assert found, "no cascading deal in the search window"
    seed, move = found

    browser.deal(seed)
    body = browser.move(move, auto_play=False).json()
    assert len(body["moves"]) == 1
    assert body["moves"][0]["auto"] is False
    assert body["steps"][0]["auto"] == []


def test_hint_prefers_a_safe_foundation_move():
    # Engine-level: the position is built by hand, because the API no longer
    # accepts a board it did not deal.
    game = GameState()
    game.tableau = [[] for _ in range(8)]
    game.tableau[0] = [Card("spades", "K"), Card("hearts", "A")]
    game.suit_to_foundation = {suit: i for i, suit in enumerate(Card.SUITS)}
    hint = game.suggest_move()
    assert hint is not None
    assert hint["target_type"] == "foundation"
    assert hint["card_ids"] == ["hearts-A"]


def test_hint_never_suggests_an_illegal_move():
    """Regression for the capacity mismatch that made 20% of hints unplayable."""
    for seed in range(1, 41):
        browser.deal(seed)
        hint = browser.hint().json()["move"]
        if hint is None:
            continue
        move = {key: hint[key] for key in ("source_type", "source_idx", "target_type", "target_idx", "num_cards")}
        response = browser.move(move, auto_play=False)
        assert response.status_code == 200, f"seed {seed}: hint {move} was rejected"


def test_hint_returns_a_concrete_legal_move():
    browser.deal(99)
    hint = browser.hint().json()
    assert hint["move"] is not None
    move = hint["move"]
    before = browser.state().json()
    response = browser.move(
        {
            "source_type": move["source_type"],
            "source_idx": move["source_idx"],
            "target_type": move["target_type"],
            "target_idx": move["target_idx"],
            "num_cards": move["num_cards"],
            "auto_play": False,
        }
    )
    assert response.status_code == 200, f"hint suggested an illegal move: {move}"
    assert before["gameNumber"] == 99


def test_restore_rebuilds_position_from_the_action_list():
    browser.deal(123)
    state = browser.state().json()
    col = next(i for i, c in enumerate(state["tableau"]) if c)
    browser.move({"source_type": "tableau", "source_idx": col, "target_type": "freecell", "target_idx": 0})
    saved = browser.ref()
    expected = browser.state().json()

    browser.deal(321)
    restored = browser.restore(saved)
    assert restored.status_code == 200
    body = restored.json()
    assert _layout(body) == _layout(expected)
    assert body["freeCells"] == expected["freeCells"]
    assert body["gameNumber"] == 123
    assert body["moveCount"] == 1
    assert body["canUndo"] is True


def test_restore_rejects_a_step_the_engine_would_not_play():
    browser.deal(123)
    tampered = {
        "seed": 123,
        "steps": [
            {
                "move": {"source_type": "tableau", "source_idx": 0, "target_type": "foundation", "target_idx": 3},
                "auto": [],
            }
        ],
    }
    assert browser.restore(tampered).status_code == 400


def test_state_exposes_move_count_and_game_number():
    browser.deal(555)
    state = browser.state().json()
    assert state["gameNumber"] == 555
    assert state["moveCount"] == 0


def test_game_state_deal_accepts_seed():
    g = GameState()
    g.deal(seed=1)
    layout_one = [[c.id for c in col] for col in g.tableau]
    g.deal(seed=1)
    assert [[c.id for c in col] for col in g.tableau] == layout_one
    assert g.game_number == 1
