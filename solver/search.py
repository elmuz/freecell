"""Search strategies for the standalone FreeCell solver.

The solver answers two questions:

``solved``
    A winning line was found. It is returned move by move and can be replayed
    through the engine's ``move_card``.

``lost``
    The reachable state space was exhausted with no win. This is a proof, not a
    heuristic. It is only returned by an exhaustive search that finished.

``unknown``
    The node or time budget ran out. Never report this as ``lost`` to a player.

Two strategies are implemented because they fail differently:

* ``best_first`` is fast on most positions but keeps a priority queue;
* ``dfs`` uses less memory and is the exhaustive strategy for proofs.

``solve(..., strategy="portfolio")`` tries the fast strategy first and then the
exhaustive one with the remaining budget.
"""

from __future__ import annotations

import heapq
import random
import time
from dataclasses import dataclass, field
from typing import Literal

from .state import (
    Move,
    State,
    apply_move,
    auto_play_app_cascade,
    canonical_key,
    is_safe_foundation,
    is_win,
    legal_moves,
    rank,
    suit,
)

Status = Literal["solved", "lost", "unknown"]
Strategy = Literal["best_first", "dfs", "portfolio", "restarts"]


@dataclass(frozen=True)
class SolveConfig:
    max_nodes: int = 200_000
    max_states: int = 250_000
    time_limit: float = 2.0
    use_safe_autoplay: bool = True
    canonical_keys: bool = True
    strategy: Strategy = "restarts"
    check_interval: int = 256
    # Fraction of the budget spent on best-first before the portfolio falls
    # back to DFS. Ignored when ``strategy`` names one search.
    best_first_share: float = 0.5
    # Randomised restarts: each attempt gets at most this many seconds of the
    # remaining budget. Noise 0 is the deterministic heuristic; larger values
    # diversify the ordering when the deterministic search gets stuck.
    restart_time_slice: float = 0.25
    first_restart_slice: float = 0.5
    # (heuristic noise, RNG seed) pairs, chosen on the 1..100 hard tail. The
    # first entry is deterministic and gets the first slice; the rest are short
    # diversified attempts. A plan, not a promise: the final answer is still
    # whatever the search proves.
    restart_plan: tuple[tuple[float, int], ...] = (
        (0.0, 42),
        (20.0, 42001),
        (20.0, 7),
        (50.0, 13),
        (20.0, 3),
        (20.0, 42),
        (100.0, 7),
    )
    noise: float = 0.0
    random_seed: int = 42


@dataclass
class SolveResult:
    status: Status
    line: list[Move] = field(default_factory=list)
    nodes: int = 0
    elapsed: float = 0.0
    exhausted: bool = False
    reason: str = ""

    @property
    def first_move(self) -> Move | None:
        return self.line[0] if self.line else None

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "moves": len(self.line),
            "nodes": self.nodes,
            "elapsed": round(self.elapsed, 3),
            "exhausted": self.exhausted,
            "reason": self.reason,
        }


def heuristic(state: State) -> float:
    """Greedy score used to order best-first nodes and DFS children.

    Foundation progress dominates; mobility and runs break ties; buried cards
    of the same suit are penalised. Safe autoplay runs before this, so the
    foundation count already includes the cards that needed no decision.
    """
    tableau, free, found = state
    score = float(sum(found) * 120)
    score += sum(1 for column in tableau if not column) * 18
    score += sum(1 for card in free if card < 0) * 7

    for column in tableau:
        if not column:
            continue
        card = column[-1]
        if rank(card) == found[suit(card)] and is_safe_foundation(card, found):
            score += 25
        if rank(card) <= 3:
            score += (4 - rank(card)) * 4

        best = 1
        run = 1
        for i in range(len(column) - 1, 0, -1):
            below, above = column[i - 1], column[i]
            if (below // 13 in (0, 1)) != (above // 13 in (0, 1)) and below % 13 == above % 13 + 1:
                run += 1
                best = max(best, run)
            else:
                run = 1
        score += best * 3

    for card in free:
        if card >= 0 and rank(card) == found[suit(card)] and is_safe_foundation(card, found):
            score += 25

    for column in tableau:
        highest_by_suit: dict[int, int] = {}
        for card in column:
            s, r = suit(card), rank(card)
            if s in highest_by_suit and highest_by_suit[s] < r:
                score -= (r - highest_by_suit[s]) * 1.5
            highest_by_suit[s] = max(highest_by_suit.get(s, -1), r)

    return score


def _key(state: State, config: SolveConfig):
    return canonical_key(state) if config.canonical_keys else state


def _edge(state: State, move: Move, config: SolveConfig) -> tuple[State, tuple[Move, ...]]:
    child = apply_move(state, move)
    if not config.use_safe_autoplay:
        return child, (move,)
    child, auto = auto_play_app_cascade(child)
    return child, (move, *auto)


def _reconstruct(parent: dict[int, tuple[int, tuple[Move, ...]]], node_id: int) -> list[Move]:
    parts: list[tuple[Move, ...]] = []
    current = node_id
    while current != 0:
        previous, edge = parent[current]
        parts.append(edge)
        current = previous
    parts.reverse()
    line = list(parent[0][1])
    for part in parts:
        line.extend(part)
    return line


def _prepare(state: State, config: SolveConfig) -> tuple[State, tuple[Move, ...]]:
    if not config.use_safe_autoplay:
        return state, ()
    return auto_play_app_cascade(state)


def solve(state: State, config: SolveConfig | None = None) -> SolveResult:
    config = config or SolveConfig()
    if config.strategy == "best_first":
        return solve_best_first(state, config)
    if config.strategy == "dfs":
        return solve_dfs(state, config)
    if config.strategy == "portfolio":
        return solve_portfolio(state, config)
    return solve_restarts(state, config)


def solve_restarts(state: State, config: SolveConfig | None = None) -> SolveResult:
    """Try the deterministic search, then randomised restarts.

    The deterministic best-first run is excellent on most deals. A handful of
    hard positions trap it in one region of the tree; a small random noise in
    the child ordering is enough to escape. Each attempt is still an ordinary
    search, so a ``solved`` line is a real win and ``lost`` is still an
    exhausted state space - only the order of exploration changes.

    This strategy is tuned for a **fast hint** (the deterministic attempt gets
    half the budget, capped at 0.5 s). For deep analysis use ``best_first`` or
    ``portfolio`` with a longer budget; do not reuse the short restart slice for
    a 10 s proof.
    """
    config = config or SolveConfig()
    started = time.perf_counter()
    plan = config.restart_plan or ((0.0, config.random_seed),)
    used_nodes = 0
    last: SolveResult | None = None

    attempt = 0
    while attempt < 64:
        elapsed = time.perf_counter() - started
        remaining_time = config.time_limit - elapsed
        remaining_nodes = config.max_nodes - used_nodes
        if remaining_time <= 0 or remaining_nodes <= 0:
            break
        noise, restart_seed = plan[attempt % len(plan)]
        first_slice = min(config.first_restart_slice, max(0.01, config.time_limit * 0.5))
        slice_time = min(first_slice if attempt == 0 else config.restart_time_slice, remaining_time)
        slice_nodes = max(1, min(remaining_nodes, config.max_nodes // max(1, len(plan))))
        result = solve_best_first(
            state,
            SolveConfig(
                max_nodes=slice_nodes,
                max_states=config.max_states,
                time_limit=slice_time,
                use_safe_autoplay=config.use_safe_autoplay,
                canonical_keys=config.canonical_keys,
                strategy="best_first",
                check_interval=config.check_interval,
                noise=noise,
                random_seed=restart_seed,
            ),
        )
        used_nodes += result.nodes
        last = result
        if result.status != "unknown":
            result.nodes = used_nodes
            result.elapsed = time.perf_counter() - started
            return result
        attempt += 1

    result = last or SolveResult("unknown", [], used_nodes, time.perf_counter() - started, False, "no attempts")
    result.nodes = used_nodes
    result.elapsed = time.perf_counter() - started
    result.reason = "restarts exhausted: " + (result.reason or "no solution within budget")
    return result


def solve_portfolio(state: State, config: SolveConfig | None = None) -> SolveResult:
    """Run best-first, then spend what is left on exhaustive DFS."""
    config = config or SolveConfig()
    started = time.perf_counter()
    first_nodes = max(1, int(config.max_nodes * config.best_first_share))
    first_time = max(0.01, config.time_limit * config.best_first_share)
    first = solve_best_first(
        state,
        SolveConfig(
            max_nodes=first_nodes,
            max_states=config.max_states,
            time_limit=first_time,
            use_safe_autoplay=config.use_safe_autoplay,
            canonical_keys=config.canonical_keys,
            strategy="best_first",
            check_interval=config.check_interval,
        ),
    )
    if first.status != "unknown":
        return first

    remaining_time = max(0.01, config.time_limit - (time.perf_counter() - started))
    remaining_nodes = max(1, config.max_nodes - first.nodes)
    second = solve_dfs(
        state,
        SolveConfig(
            max_nodes=remaining_nodes,
            max_states=config.max_states,
            time_limit=remaining_time,
            use_safe_autoplay=config.use_safe_autoplay,
            canonical_keys=config.canonical_keys,
            strategy="dfs",
            check_interval=config.check_interval,
        ),
    )
    second.nodes += first.nodes
    second.elapsed = time.perf_counter() - started
    if second.status == "unknown":
        second.reason = f"best_first: {first.reason}; dfs: {second.reason}"
    return second


def solve_best_first(state: State, config: SolveConfig | None = None) -> SolveResult:
    config = config or SolveConfig()
    started = time.perf_counter()
    state, prefix = _prepare(state, config)

    if is_win(state):
        return SolveResult("solved", list(prefix), 0, time.perf_counter() - started, True, "already won")
    if not legal_moves(state):
        return SolveResult("lost", [], 0, time.perf_counter() - started, True, "no legal moves")

    parent: dict[int, tuple[int, tuple[Move, ...]]] = {0: (-1, prefix)}
    heap: list[tuple[float, int, State]] = [(-heuristic(state), 0, state)]
    seen = {_key(state, config)}
    rng = random.Random(config.random_seed)
    nodes = 0
    generated = 0

    while heap:
        _, node_id, current = heapq.heappop(heap)
        nodes += 1
        if nodes % config.check_interval == 0 and time.perf_counter() - started > config.time_limit:
            return SolveResult("unknown", [], nodes, time.perf_counter() - started, False, "time limit")

        for move in legal_moves(current):
            child, edge = _edge(current, move, config)
            if is_win(child):
                line = _reconstruct(parent, node_id)
                line.extend(edge)
                return SolveResult("solved", line, nodes, time.perf_counter() - started, True, "win")
            key = _key(child, config)
            if key in seen:
                continue
            seen.add(key)
            generated += 1
            parent[generated] = (node_id, edge)
            score = heuristic(child)
            if config.noise:
                score += rng.uniform(-config.noise, config.noise)
            heapq.heappush(heap, (-score, generated, child))

        if nodes >= config.max_nodes:
            return SolveResult("unknown", [], nodes, time.perf_counter() - started, False, "node limit")
        if len(seen) > config.max_states:
            return SolveResult("unknown", [], nodes, time.perf_counter() - started, False, "state limit")

    return SolveResult("lost", [], nodes, time.perf_counter() - started, True, "state space exhausted")


def solve_dfs(state: State, config: SolveConfig | None = None) -> SolveResult:
    config = config or SolveConfig()
    started = time.perf_counter()
    state, prefix = _prepare(state, config)

    if is_win(state):
        return SolveResult("solved", list(prefix), 0, time.perf_counter() - started, True, "already won")
    if not legal_moves(state):
        return SolveResult("lost", [], 0, time.perf_counter() - started, True, "no legal moves")

    parent: dict[int, tuple[int, tuple[Move, ...]]] = {0: (-1, prefix)}
    stack: list[tuple[State, int]] = [(state, 0)]
    seen = {_key(state, config)}
    rng = random.Random(config.random_seed)
    nodes = 0
    generated = 0

    while stack:
        current, node_id = stack.pop()
        nodes += 1
        if nodes % config.check_interval == 0 and time.perf_counter() - started > config.time_limit:
            return SolveResult("unknown", [], nodes, time.perf_counter() - started, False, "time limit")

        children: list[tuple[State, tuple[Move, ...], int]] = []
        for move in legal_moves(current):
            child, edge = _edge(current, move, config)
            if is_win(child):
                line = _reconstruct(parent, node_id)
                line.extend(edge)
                return SolveResult("solved", line, nodes, time.perf_counter() - started, True, "win")
            key = _key(child, config)
            if key in seen:
                continue
            seen.add(key)
            generated += 1
            parent[generated] = (node_id, edge)
            children.append((child, edge, generated))

        # Push the most promising child last so it is popped first.
        if config.noise:
            children.sort(key=lambda item: heuristic(item[0]) + rng.uniform(-config.noise, config.noise))
        else:
            children.sort(key=lambda item: heuristic(item[0]))
        for child, edge, child_id in reversed(children):
            stack.append((child, child_id))

        if nodes >= config.max_nodes:
            return SolveResult("unknown", [], nodes, time.perf_counter() - started, False, "node limit")
        if len(seen) > config.max_states:
            return SolveResult("unknown", [], nodes, time.perf_counter() - started, False, "state limit")

    return SolveResult("lost", [], nodes, time.perf_counter() - started, True, "state space exhausted")
