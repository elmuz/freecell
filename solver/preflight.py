#!/usr/bin/env python3
"""Reproducible preflight for the standalone solver.

Runs the measurements that decide whether the solver is usable:

1. fresh deals at two time budgets;
2. hints from positions along a known winning line (the real mid-game case);
3. random and deliberately bad positions, to see how often a dead end can be
   *proven* (exhausted) rather than merely timed out;
4. one monotone undo-boundary example: last winnable prefix, first lost prefix.

This is a measurement script, not a test. It prints JSON with ``--json``.

    uv run python -m solver.preflight --seeds 1-100
    uv run python -m solver.preflight --seeds 1-30 --json
"""

from __future__ import annotations

import argparse
import json
import random
import statistics

from .search import SolveConfig, solve, solve_dfs
from .state import apply_move, deal, legal_moves
from .verify import replay


def parse_seeds(value: str) -> list[int]:
    seeds: list[int] = []
    for part in value.split(","):
        if "-" in part:
            start, end = part.split("-", 1)
            seeds.extend(range(int(start), int(end) + 1))
        else:
            seeds.append(int(part))
    return seeds


def deal_bench(seeds: list[int], budget: float) -> dict:
    rows = []
    for seed in seeds:
        result = solve(deal(seed), SolveConfig(strategy="restarts", time_limit=budget, max_nodes=250_000))
        valid = replay(seed, result.line) if result.status == "solved" else None
        rows.append(
            {
                "seed": seed,
                "status": result.status,
                "moves": len(result.line),
                "nodes": result.nodes,
                "elapsed": result.elapsed,
                "valid": valid,
            }
        )
    return summarize(rows, budget, "deal")


def summarize(rows: list[dict], budget: float, kind: str) -> dict:
    solved = [row for row in rows if row["status"] == "solved"]
    return {
        "kind": kind,
        "budget": budget,
        "count": len(rows),
        "solved": len(solved),
        "lost": sum(1 for row in rows if row["status"] == "lost"),
        "unknown": sum(1 for row in rows if row["status"] == "unknown"),
        "valid": sum(1 for row in solved if row.get("valid") is True),
        "median": round(statistics.median(row["elapsed"] for row in rows), 3) if rows else 0,
        "p90": round(sorted(row["elapsed"] for row in rows)[int(len(rows) * 0.9)], 3) if rows else 0,
        "unknown_seeds": [row["seed"] for row in rows if row["status"] != "solved"][:20],
        "rows": rows,
    }


def prefix_bench(seeds: list[int], budget: float) -> dict:
    rows = []
    for seed in seeds:
        base = solve(deal(seed), SolveConfig(strategy="restarts", time_limit=2.0, max_nodes=250_000))
        if base.status != "solved":
            continue
        line = base.line
        for prefix in (5, 10, 20, 30, 50):
            if prefix >= len(line):
                continue
            state = deal(seed)
            for move in line[:prefix]:
                state = apply_move(state, move)
            result = solve(state, SolveConfig(strategy="restarts", time_limit=budget, max_nodes=200_000))
            rows.append(
                {
                    "seed": seed,
                    "prefix": prefix,
                    "status": result.status,
                    "moves": len(result.line),
                    "nodes": result.nodes,
                    "elapsed": result.elapsed,
                }
            )
    summary = summarize(rows, budget, "prefix")
    summary["unknown_positions"] = [(row["seed"], row["prefix"]) for row in rows if row["status"] != "solved"][:20]
    return summary


def bad_positions(seeds: list[int], steps: int, budget: float) -> dict:
    rows = []
    for seed in seeds:
        state = deal(seed)
        rng = random.Random(seed * 7919 + steps)
        for _ in range(steps):
            moves = legal_moves(state)
            if not moves:
                break
            state = apply_move(state, rng.choice(moves))

        hint = solve(state, SolveConfig(strategy="restarts", time_limit=budget, max_nodes=200_000))
        proof = solve_dfs(state, SolveConfig(strategy="dfs", time_limit=budget, max_nodes=200_000))
        rows.append(
            {
                "seed": seed,
                "hint": hint.status,
                "proof": proof.status,
                "hint_nodes": hint.nodes,
                "proof_nodes": proof.nodes,
                "elapsed": hint.elapsed,
            }
        )
    contradictions = [row for row in rows if {row["hint"], row["proof"]} == {"solved", "lost"}]
    return {
        "kind": f"bad_positions_{steps}",
        "budget": budget,
        "count": len(rows),
        "hint_statuses": count_statuses(rows, "hint"),
        "proof_statuses": count_statuses(rows, "proof"),
        "contradictions": contradictions,
        "rows": rows,
    }


def count_statuses(rows: list[dict], field: str) -> dict:
    counts: dict[str, int] = {}
    for row in rows:
        status = row[field]
        counts[status] = counts.get(status, 0) + 1
    return counts


def boundary_example(seed: int, steps: int, budget: float = 1.0) -> dict:
    """Play randomly, then classify every prefix; report the monotone boundary."""
    state = deal(seed)
    rng = random.Random(seed * 1000 + steps)
    moves: list = []
    for _ in range(steps):
        legal = legal_moves(state)
        if not legal:
            break
        move = rng.choice(legal)
        moves.append(move)
        state = apply_move(state, move)

    statuses = []
    for index in range(len(moves) + 1):
        prefix = deal(seed)
        for move in moves[:index]:
            prefix = apply_move(prefix, move)
        result = solve(prefix, SolveConfig(strategy="restarts", time_limit=budget, max_nodes=200_000))
        statuses.append(result.status)

    last_solved = max((i for i, status in enumerate(statuses) if status == "solved"), default=None)
    first_lost = min((i for i, status in enumerate(statuses) if status == "lost"), default=None)
    return {
        "kind": "boundary",
        "seed": seed,
        "steps": steps,
        "statuses": statuses,
        "last_solved": last_solved,
        "first_lost": first_lost,
        "boundary_confirmed": last_solved is not None and first_lost == last_solved + 1,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default="1-50", help="deal seeds, comma list or range (default 1-50)")
    parser.add_argument("--budgets", default="0.5,2.0", help="deal time budgets (default 0.5,2.0)")
    parser.add_argument("--prefix-seeds", type=int, default=20, help="deals used for the mid-game prefix test")
    parser.add_argument("--prefix-budget", type=float, default=1.0)
    parser.add_argument("--bad-seeds", type=int, default=30, help="seeds used for random bad positions")
    parser.add_argument("--bad-steps", default="10,25", help="random playout lengths (default 10,25)")
    parser.add_argument("--bad-budget", type=float, default=1.0)
    parser.add_argument("--boundary-seed", type=int, default=1)
    parser.add_argument("--boundary-steps", type=int, default=25)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    seeds = parse_seeds(args.seeds)
    report: dict = {"deals": [], "prefixes": None, "bad": [], "boundary": None}

    for budget in [float(value) for value in args.budgets.split(",")]:
        report["deals"].append(deal_bench(seeds, budget))

    report["prefixes"] = prefix_bench(seeds[: args.prefix_seeds], args.prefix_budget)
    for steps in [int(value) for value in args.bad_steps.split(",")]:
        report["bad"].append(bad_positions(seeds[: args.bad_seeds], steps, args.bad_budget))
    report["boundary"] = boundary_example(args.boundary_seed, args.boundary_steps)

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    for deal_report in report["deals"]:
        print(
            f"deals budget={deal_report['budget']}s: "
            f"{deal_report['solved']}/{deal_report['count']} solved, "
            f"valid {deal_report['valid']}/{deal_report['solved']}, "
            f"median {deal_report['median']}s p90 {deal_report['p90']}s, "
            f"unknown {deal_report['unknown_seeds']}"
        )
    prefix = report["prefixes"]
    print(
        f"mid-game prefixes: {prefix['solved']}/{prefix['count']} solved, "
        f"median {prefix['median']}s, unknown {prefix['unknown_positions']}"
    )
    for bad in report["bad"]:
        print(
            f"bad positions after {bad['kind'].rsplit('_', 1)[1]} random steps: "
            f"hint {bad['hint_statuses']} proof {bad['proof_statuses']} "
            f"contradictions {len(bad['contradictions'])}"
        )
    boundary = report["boundary"]
    print(
        f"boundary seed={boundary['seed']} steps={boundary['steps']}: "
        f"last_solved={boundary['last_solved']} first_lost={boundary['first_lost']} "
        f"confirmed={boundary['boundary_confirmed']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
