#!/usr/bin/env python3
"""Research probe: a compact-state best-first FreeCell solver.

This is the original research probe.  It is superseded by the ``solver/``
package for anything beyond the first measurement; it is kept because
``docs/SOLVER-RESEARCH.md`` cites its numbers.  It is **not** the production
solver and it is not wired into the API.  It exists to answer one question with
a number: how far does a simple heuristic search get on this engine's deals,
and how expensive is the tail?

It deliberately keeps a compact search state (tuples of card integers) instead
of cloning ``GameState``, because that is the first thing a real solver has to
do.  Every line it finds is replayed through ``main.GameState.move_card`` before
it is reported, so the engine remains the authority on legality and on the win.

It cannot prove that a deal is unsolvable.  ``exhausted`` only means the search
ran out of nodes or time; it is not a verdict.  See
``docs/SOLVER-RESEARCH.md`` for why that distinction matters.

Usage
-----
    uv run python scripts/solver_probe.py --seeds 1-30
    uv run python scripts/solver_probe.py --seeds 1,2,3 --time-limit 30
    uv run python scripts/solver_probe.py --seeds 1-10 --json
"""

from __future__ import annotations

import argparse
import heapq
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main  # noqa: E402  (path set above so `main` resolves from the repo root)

# Card encoding matches Card.SUITS / Card.RANKS: suit * 13 + rank.
RED_SUITS = {0, 1}  # hearts, diamonds


def color(card: int) -> int:
    return 0 if card // 13 in RED_SUITS else 1


def rank(card: int) -> int:
    return card % 13


def suit(card: int) -> int:
    return card // 13


State = tuple[tuple[tuple[int, ...], ...], tuple[int, ...], tuple[int, ...]]
Move = tuple[str, int, str, int, int]


def deal_state(seed: int) -> State:
    """Convert the engine's deal into the probe's compact state."""
    game = main.GameState()
    game.deal(seed)
    card_to_int = {
        f"{s}-{r}": si * 13 + ri for si, s in enumerate(main.Card.SUITS) for ri, r in enumerate(main.Card.RANKS)
    }
    tableau = tuple(tuple(card_to_int[c.id] for c in col) for col in game.tableau)
    return tableau, (-1, -1, -1, -1), (0, 0, 0, 0)


def run_length(column: tuple[int, ...]) -> int:
    """Length of the descending, alternating-colour run at the top."""
    n = 1
    while n < len(column):
        below, above = column[-n - 1], column[-n]
        if color(below) == color(above) or rank(below) != rank(above) + 1:
            break
        n += 1
    return n


def legal_moves(state: State) -> list[Move]:
    """Enumerate moves, using symmetry to keep the branching factor honest.

    Free cells are interchangeable, and empty columns are interchangeable, so
    only the first empty one of each is offered.  Moving a whole column onto
    another empty column is skipped: it only renames columns.
    """
    tableau, free, found = state
    free_slots = sum(1 for card in free if card < 0)
    empty_columns = sum(1 for column in tableau if not column)
    first_free = next((i for i, card in enumerate(free) if card < 0), None)
    first_empty_column = next((i for i, column in enumerate(tableau) if not column), None)
    moves: list[Move] = []

    # Eligible cards to their foundation.
    for i, column in enumerate(tableau):
        if column and rank(column[-1]) == found[suit(column[-1])]:
            moves.append(("tableau", i, "foundation", suit(column[-1]), 1))
    for i, card in enumerate(free):
        if card >= 0 and rank(card) == found[suit(card)]:
            moves.append(("freecell", i, "foundation", suit(card), 1))

    for source_idx, column in enumerate(tableau):
        if not column:
            continue
        run = run_length(column)

        if first_free is not None:
            moves.append(("tableau", source_idx, "freecell", first_free, 1))

        for target_idx, target in enumerate(tableau):
            if target_idx == source_idx:
                continue
            if target:
                top = target[-1]
                capacity = (free_slots + 1) * (2**empty_columns)
                # Only one k can have the required rank; stop at the first.
                for count in range(1, min(run, len(column)) + 1):
                    bottom = column[-count]
                    if color(bottom) != color(top) and rank(bottom) == rank(top) - 1:
                        if count <= capacity:
                            moves.append(("tableau", source_idx, "tableau", target_idx, count))
                        break
            elif target_idx == first_empty_column:
                capacity = (free_slots + 1) * (2 ** max(0, empty_columns - 1))
                for count in range(1, min(run, len(column), capacity) + 1):
                    if count == len(column):
                        continue  # whole column to an empty column: pointless symmetry
                    moves.append(("tableau", source_idx, "tableau", target_idx, count))

    for source_idx, card in enumerate(free):
        if card < 0:
            continue
        for target_idx, target in enumerate(tableau):
            if target:
                top = target[-1]
                if color(card) != color(top) and rank(card) == rank(top) - 1:
                    moves.append(("freecell", source_idx, "tableau", target_idx, 1))
            elif target_idx == first_empty_column:
                moves.append(("freecell", source_idx, "tableau", target_idx, 1))

    return moves


def apply_move(state: State, move: Move) -> State:
    tableau, free, found = state
    source_type, source_idx, target_type, target_idx, count = move
    tableau = list(tableau)
    free = list(free)
    found = list(found)

    if source_type == "tableau":
        source = tableau[source_idx]
        cards = source[-count:]
        tableau[source_idx] = source[:-count]
    else:
        cards = (free[source_idx],)
        free[source_idx] = -1

    if target_type == "foundation":
        found[suit(cards[0])] += 1
    elif target_type == "freecell":
        free[target_idx] = cards[0]
    else:
        tableau[target_idx] = tableau[target_idx] + tuple(cards)

    return tuple(tableau), tuple(free), tuple(found)


def heuristic(state: State) -> float:
    """Greedy score: foundation progress, mobility, runs, buried cards.

    This is intentionally simple.  A real solver would tune it, use a
    transposition table and order moves instead of scoring every child.
    """
    tableau, free, found = state
    score = sum(found) * 120
    score += sum(1 for column in tableau if not column) * 18
    score += sum(1 for card in free if card < 0) * 7

    for column in tableau:
        if column and rank(column[-1]) <= 3:
            score += (4 - rank(column[-1])) * 4
        best = 1
        run = 1
        for i in range(len(column) - 1, 0, -1):
            below, above = column[i - 1], column[i]
            if color(below) != color(above) and rank(below) == rank(above) + 1:
                run += 1
                best = max(best, run)
            else:
                run = 1
        score += best * 3

    for column in tableau:
        highest_by_suit: dict[int, int] = {}
        for card in column:
            s, r = suit(card), rank(card)
            if s in highest_by_suit and highest_by_suit[s] < r:
                score -= (r - highest_by_suit[s]) * 1.5
            highest_by_suit[s] = max(highest_by_suit.get(s, -1), r)

    return score


def replay(seed: int, line: list[Move]) -> bool:
    """Check a found line through the real engine."""
    game = main.GameState()
    game.deal(seed)
    for move in line:
        if not game.move_card(*move):
            return False
    return game.is_win()


def solve(seed: int, max_nodes: int, time_limit: float) -> dict:
    start = deal_state(seed)
    started = time.perf_counter()

    counter = 0
    heap: list[tuple[float, int, State, int, Optional[Move]]] = [(-heuristic(start), counter, start, -1, None)]
    parent: dict[int, tuple[int, Optional[Move]]] = {0: (-1, None)}
    seen = {start}
    nodes = 0

    while heap:
        _, node_id, state, _parent_id, _ = heapq.heappop(heap)
        nodes += 1

        if nodes % 2048 == 0 and time.perf_counter() - started > time_limit:
            return _result(seed, "timeout", nodes, started, None)
        if sum(state[2]) == 52:
            line: list[Move] = []
            current = node_id
            while parent[current][0] != -1:
                previous, move = parent[current]
                if move is None:  # pragma: no cover - only the root has no move
                    raise RuntimeError("non-root node has no move")
                line.append(move)
                current = previous
            line.reverse()
            return _result(seed, "solved", nodes, started, line)

        for move in legal_moves(state):
            child = apply_move(state, move)
            if child in seen:
                continue
            seen.add(child)
            counter += 1
            parent[counter] = (node_id, move)
            heapq.heappush(heap, (-heuristic(child), counter, child, node_id, move))

        if nodes >= max_nodes or len(seen) > max_nodes * 3:
            return _result(seed, "exhausted", nodes, started, None)

    return _result(seed, "exhausted", nodes, started, None)


def _result(seed: int, status: str, nodes: int, started: float, line: Optional[list[Move]]) -> dict:
    elapsed = time.perf_counter() - started
    return {
        "seed": seed,
        "status": status,
        "nodes": nodes,
        "seconds": round(elapsed, 3),
        "moves": len(line) if line else 0,
        "valid": replay(seed, line) if line else None,
        "_line": line,
    }


def parse_seeds(value: str) -> list[int]:
    seeds: list[int] = []
    for part in value.split(","):
        if "-" in part:
            start, end = part.split("-", 1)
            seeds.extend(range(int(start), int(end) + 1))
        else:
            seeds.append(int(part))
    return seeds


def main_cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default="1-10", help="comma list or range, e.g. 1-30 (default 1-10)")
    parser.add_argument("--max-nodes", type=int, default=250_000, help="node budget per deal (default 250000)")
    parser.add_argument("--time-limit", type=float, default=8.0, help="seconds per deal (default 8)")
    parser.add_argument("--json", action="store_true", help="print raw JSON")
    args = parser.parse_args()

    results = []
    for seed in parse_seeds(args.seeds):
        result = solve(seed, args.max_nodes, args.time_limit)
        line = result.pop("_line")
        results.append(result)
        if not args.json:
            print(
                f"{seed:>6} {result['status']:<9} moves={result['moves']:<4} "
                f"nodes={result['nodes']:<7} {result['seconds']:>5.1f}s valid={result['valid']}",
                flush=True,
            )
        result["_line"] = line

    if args.json:
        print(json.dumps([{k: v for k, v in r.items() if k != "_line"} for r in results], indent=2))
        return 0

    solved = [r for r in results if r["status"] == "solved"]
    valid = sum(1 for r in solved if r["valid"])
    print(
        f"\nsolved {len(solved)}/{len(results)}  "
        f"valid lines {valid}/{len(solved)}  "
        f"median {statistics.median(r['seconds'] for r in results):.2f}s"
    )
    print("'exhausted'/'timeout' is not a proof of unsolvability.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
