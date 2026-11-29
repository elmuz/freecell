#!/usr/bin/env python3
"""Measure how good the Hint button actually is.

Plays a run of seeded deals by following one strategy blindly - the engine's
own ``suggest_move`` or a uniform random legal move - and reports how the games
end. It is a benchmark, not a test: the point is a number that a change to the
hint logic has to move.

Usage
-----
    uv run python scripts/bench_hints.py                    # 200 deals, both
    uv run python scripts/bench_hints.py --seeds 500
    uv run python scripts/bench_hints.py --strategy hint --json

Outcomes per deal:

    win       all 52 cards reached the foundations
    cycle     the position repeated: the policy loops forever
    deadlock  no legal move was left
    illegal   the policy proposed a move the engine rejected
    limit     still playing after --max-moves

``cards_home`` is the foundation count when the deal ended, so a policy that
never wins still shows whether it makes progress.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main  # noqa: E402  (path set above so `main` resolves from the repo root)

Move = tuple[str, int, str, int, int]


def hint_move(game: main.GameState) -> Optional[Move]:
    suggestion = game.suggest_move()
    if not suggestion:
        return None
    return (
        suggestion["source_type"],
        suggestion["source_idx"],
        suggestion["target_type"],
        suggestion["target_idx"],
        suggestion["num_cards"],
    )


def random_move(game: main.GameState, rng: random.Random) -> Optional[Move]:
    moves = game._get_legal_moves()
    if not moves:
        return None
    source_type, source_idx, target_type, target_idx = rng.choice(moves)
    return (source_type, source_idx, target_type, target_idx, 1)


def play_deal(
    seed: int,
    choose: Callable[[main.GameState], Optional[Move]],
    max_moves: int,
) -> tuple[str, int, int]:
    game = main.GameState()
    game.deal(seed)
    seen: set = set()

    for move_count in range(max_moves):
        if game.is_win():
            return "win", move_count, 52
        key = game._state_key()
        if key in seen:
            return "cycle", move_count, sum(len(f) for f in game.foundations)
        seen.add(key)

        move = choose(game)
        if move is None:
            return "deadlock", move_count, sum(len(f) for f in game.foundations)
        if not game.move_card(*move):
            return "illegal", move_count, sum(len(f) for f in game.foundations)
        game.partial_resolve()

    return "limit", max_moves, sum(len(f) for f in game.foundations)


def run(strategy: str, seeds: int, max_moves: int) -> dict:
    rng = random.Random(0)
    if strategy == "hint":
        choose = hint_move
    else:
        choose = lambda game: random_move(game, rng)  # noqa: E731

    started = time.perf_counter()
    results = [play_deal(seed, choose, max_moves) for seed in range(1, seeds + 1)]
    elapsed = time.perf_counter() - started

    outcomes: dict[str, int] = {}
    for kind, _, _ in results:
        outcomes[kind] = outcomes.get(kind, 0) + 1

    return {
        "strategy": strategy,
        "seeds": seeds,
        "outcomes": dict(sorted(outcomes.items())),
        "win_rate": outcomes.get("win", 0) / seeds,
        "cards_home_median": statistics.median(c for _, _, c in results),
        "cards_home_best": max(c for _, _, c in results),
        "moves_median": statistics.median(m for _, m, _ in results),
        "ms_per_deal": round(elapsed / seeds * 1000, 2),
    }


def main_cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=200, help="deals to play (default 200)")
    parser.add_argument(
        "--strategy",
        choices=["hint", "random", "both"],
        default="both",
        help="policy to follow (default: both)",
    )
    parser.add_argument("--max-moves", type=int, default=500, help="give up after N moves (default 500)")
    parser.add_argument("--json", action="store_true", help="print raw JSON")
    args = parser.parse_args()

    strategies = ["hint", "random"] if args.strategy == "both" else [args.strategy]
    reports = [run(name, args.seeds, args.max_moves) for name in strategies]

    if args.json:
        print(json.dumps(reports, indent=2))
        return 0

    for report in reports:
        print(
            f"{report['strategy']:<7} deals={report['seeds']:<4} "
            f"win={report['win_rate']:.0%}  {report['outcomes']}\n"
            f"        cards home: median {report['cards_home_median']:.0f}/52 "
            f"best {report['cards_home_best']}/52   moves median {report['moves_median']:.0f}   "
            f"{report['ms_per_deal']} ms/deal"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
