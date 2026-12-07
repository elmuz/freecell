#!/usr/bin/env python3
"""Replay a JS-generated line through the real engine.

uv run python scripts/js_solver_probe/replay_line.py --seed 1 --line scripts/js_solver_probe/line_1.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import main  # noqa: E402


def main_cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--line", required=True)
    args = parser.parse_args()

    line = json.loads(Path(args.line).read_text())
    game = main.GameState()
    game.deal(args.seed)
    for index, move in enumerate(line):
        if not game.move_card(*move):
            print(f"illegal at move {index}: {move}")
            return 1
    print(f"seed={args.seed} moves={len(line)} win={game.is_win()}")
    return 0 if game.is_win() else 1


if __name__ == "__main__":
    raise SystemExit(main_cli())
