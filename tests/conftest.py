"""
Shared pytest fixtures for FreeCell backend tests.
"""

import pytest
from fastapi.testclient import TestClient

import main as main_module
import records
from main import GameState, app


class Browser:
    """A stateless API client, shaped like `frontend/js/core/store.js`.

    The server keeps no game: every request carries `{seed, steps}` and gets the
    resulting action list back. This helper is the reference client for the
    tests, so a test reads like the browser it stands in for. The redo stack
    lives here for the same reason it lives in the store - nothing on the server
    remembers it.
    """

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.seed: int | None = None
        self.steps: list = []
        self.redo_stack: list = []

    def ref(self) -> dict:
        return {"seed": self.seed, "steps": self.steps}

    def _sync(self, response):
        if response.status_code == 200:
            data = response.json()
            if "steps" in data:
                self.steps = data["steps"]
            if data.get("seed") is not None:
                self.seed = data["seed"]
        return response

    # -- the same surface the browser calls ---------------------------------

    def deal(self, seed: int | None = None):
        body = {} if seed is None else {"seed": seed}
        self.redo_stack = []
        return self._sync(self.client.post("/api/deal", json=body))

    def state(self):
        """Replay the current position (what the old GET /api/state returned)."""
        return self.client.post("/api/restore", json=self.ref())

    def move(self, move: dict, auto_play: bool = True):
        """`auto_play` may sit in the dict, like the old session-style tests."""
        spec = dict(move)
        auto_play = spec.pop("auto_play", auto_play)
        self.redo_stack = []
        return self._sync(self.client.post("/api/move", json={**self.ref(), "move": spec, "auto_play": auto_play}))

    def undo(self):
        if not self.steps:
            return self.client.post("/api/undo", json=self.ref())
        response = self._sync(self.client.post("/api/undo", json=self.ref()))
        if response.status_code == 200:
            self.redo_stack.append(response.json()["undone"])
        return response

    def redo(self):
        if not self.redo_stack:
            return self.client.post("/api/redo", json={**self.ref(), "action": None})
        action = self.redo_stack.pop()
        return self._sync(self.client.post("/api/redo", json={**self.ref(), "action": action}))

    def reset(self):
        """Back to the deal that is on the table."""
        self.steps = []
        self.redo_stack = []
        return self.client.post("/api/deal", json={"seed": self.seed})

    def restore(self, ref: dict | None = None):
        self.seed = (ref or self.ref())["seed"]
        self.steps = []
        return self._sync(self.client.post("/api/restore", json=ref or self.ref()))

    def hint(self):
        return self.client.post("/api/hint", json=self.ref())

    def check_win(self):
        return self.client.post("/api/check-win", json=self.ref())

    def can_auto_resolve(self):
        return self.client.post("/api/can-auto-resolve", json=self.ref())

    def auto_resolve(self):
        return self._sync(self.client.post("/api/auto-resolve", json=self.ref()))

    def can_partial_resolve(self):
        return self.client.post("/api/can-partial-resolve", json=self.ref())

    def partial_resolve(self):
        return self._sync(self.client.post("/api/partial-resolve", json=self.ref()))

    def solvability_status(self):
        return self.client.post("/api/solvability-status", json=self.ref())

    def solvability_path(self, depth: int = 4, max_nodes: int = 5000):
        return self.client.post("/api/solvability-path", json={**self.ref(), "depth": depth, "max_nodes": max_nodes})


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    """Keep the per-IP limiter out of the way; one test turns it back on."""
    monkeypatch.setattr(main_module, "RATE_LIMIT", 0)
    monkeypatch.setattr(main_module, "_hits", {})
    monkeypatch.setattr(main_module, "RESULT_RATE_LIMIT", 0)
    monkeypatch.setattr(main_module, "_result_hits", {})


@pytest.fixture(autouse=True)
def _no_records(monkeypatch):
    """Records are opt-in: a test that wants them sets FREECELL_DB itself."""
    monkeypatch.setenv("FREECELL_DB", "")
    records.reset()
    yield
    records.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def browser(client):
    """A client that carries its own deal and action list, like the browser."""
    return Browser(client)


@pytest.fixture
def game():
    """Fresh game state with 8 empty tableau columns, 4 empty free cells, 4 empty foundations."""
    g = GameState()
    g.free_cells = [None, None, None, None]
    g.foundations = [[], [], [], []]
    g.tableau = [[], [], [], [], [], [], [], []]  # 8 columns
    g.suit_to_foundation = {"hearts": 0, "diamonds": 1, "clubs": 2, "spades": 3}
    return g


@pytest.fixture
def dealt_game():
    """Game with a fresh deal (52 cards distributed to tableau)."""
    g = GameState()
    g.deal()
    return g
