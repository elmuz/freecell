#!/usr/bin/env python3
"""Write deal fixtures for the JS solver probe.

The browser already has the current board, so the production worker does not
need to deal. For a Node benchmark we need deterministic boards; this script
exports the Python solver's deals as JSON.

    uv run python scripts/js_solver_probe/gen_deals.py --seeds 1-100
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from solver.state import deal  # noqa: E402


def parse_seeds(value: str) -> list[int]:
    seeds: list[int] = []
    for part in value.split(","):
        if "-" in part:
            start, end = part.split("-", 1)
            seeds.extend(range(int(start), int(end) + 1))
        else:
            seeds.append(int(part))
    return seeds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default="1-100")
    parser.add_argument("--out", default=str(Path(__file__).with_name("deals.json")))
    args = parser.parse_args()

    payload = {}
    for seed in parse_seeds(args.seeds):
        state = deal(seed)
        payload[seed] = {
            "tab": [list(column) for column in state.tableau],
            "free": list(state.free),
            "found": list(state.found),
        }
    Path(args.out).write_text(json.dumps(payload))
    print(f"wrote {len(payload)} deals to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
