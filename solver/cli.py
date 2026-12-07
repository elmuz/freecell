"""Command line for the standalone solver.

Examples
--------
    uv run python -m solver solve --seed 1 --time-limit 5
    uv run python -m solver bench --seeds 1-30 --time-limit 2
    uv run python -m solver bench --seeds 1-10 --strategy dfs --json
"""

from __future__ import annotations

import argparse
import json
import statistics
import time

from .search import SolveConfig, solve
from .state import Move, State, apply_move, card_name, deal, suit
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


def describe(state: State, line: list[Move]) -> list[str]:
    rows: list[str] = []
    current = state
    for index, move in enumerate(line, 1):
        source_type, source_index, target_type, target_index, count = move
        if source_type == "tableau":
            card = current.tableau[source_index][-count]
            source = f"tableau {source_index + 1}"
        else:
            card = current.free[source_index]
            source = f"free cell {source_index + 1}"
        if target_type == "foundation":
            target = f"foundation {suit(card) + 1}"
        elif target_type == "freecell":
            target = f"free cell {target_index + 1}"
        else:
            target = f"column {target_index + 1}"
        rows.append(f"{index:>3}  {card_name(card):>16}  {source:>12} -> {target}  ({count})")
        current = apply_move(current, move)
    return rows


def config_from_args(args: argparse.Namespace) -> SolveConfig:
    return SolveConfig(
        max_nodes=args.max_nodes,
        time_limit=args.time_limit,
        use_safe_autoplay=not args.no_autoplay,
        canonical_keys=not args.no_canonical,
        strategy=args.strategy,
    )


def command_solve(args: argparse.Namespace) -> int:
    state = deal(args.seed)
    result = solve(state, config_from_args(args))
    print(
        f"seed={args.seed} status={result.status} moves={len(result.line)} nodes={result.nodes} elapsed={result.elapsed:.3f}s"
    )
    if result.line:
        valid = replay(args.seed, result.line)
        print(f"engine replay: {'win' if valid else 'INVALID'}")
        if args.verbose:
            for row in describe(state, result.line):
                print(row)
        else:
            print(f"first move: {result.first_move}")
    if result.reason:
        print(f"reason: {result.reason}")
    return 0 if result.status == "solved" and (not args.validate or replay(args.seed, result.line)) else 1


def command_bench(args: argparse.Namespace) -> int:
    seeds = parse_seeds(args.seeds)
    config = config_from_args(args)
    rows = []
    started = time.perf_counter()
    for seed in seeds:
        state = deal(seed)
        result = solve(state, config)
        valid: bool | None = None
        if result.status == "solved":
            valid = replay(seed, result.line)
        rows.append(
            {
                "seed": seed,
                "status": result.status,
                "moves": len(result.line),
                "nodes": result.nodes,
                "elapsed": round(result.elapsed, 3),
                "valid": valid,
                "reason": result.reason,
            }
        )
        if not args.json:
            print(
                f"{seed:>6} {result.status:<8} moves={len(result.line):<4} "
                f"nodes={result.nodes:<7} {result.elapsed:>5.2f}s valid={valid}",
                flush=True,
            )

    total = time.perf_counter() - started
    solved = [row for row in rows if row["status"] == "solved"]
    valid_count = sum(1 for row in solved if row["valid"])
    summary = {
        "seeds": len(rows),
        "solved": len(solved),
        "lost": sum(1 for row in rows if row["status"] == "lost"),
        "unknown": sum(1 for row in rows if row["status"] == "unknown"),
        "valid_lines": valid_count,
        "solve_rate": len(solved) / len(rows) if rows else 0.0,
        "median_seconds": statistics.median(row["elapsed"] for row in rows) if rows else 0.0,
        "p90_seconds": sorted(row["elapsed"] for row in rows)[int(len(rows) * 0.9)] if rows else 0.0,
        "total_seconds": round(total, 2),
        "config": {
            "strategy": config.strategy,
            "time_limit": config.time_limit,
            "max_nodes": config.max_nodes,
            "autoplay": config.use_safe_autoplay,
            "canonical": config.canonical_keys,
        },
    }
    if args.json:
        print(json.dumps({"summary": summary, "rows": rows}, indent=2))
    else:
        print(
            f"\nsolved {summary['solved']}/{summary['seeds']} ({summary['solve_rate']:.0%})  "
            f"lost {summary['lost']}  unknown {summary['unknown']}  "
            f"valid {summary['valid_lines']}/{summary['solved']}  "
            f"median {summary['median_seconds']:.2f}s  p90 {summary['p90_seconds']:.2f}s  "
            f"total {summary['total_seconds']:.1f}s"
        )
        print("'lost' means the reachable state space was exhausted; 'unknown' is not a verdict.")
    return 0 if summary["valid_lines"] == summary["solved"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--time-limit", type=float, default=2.0, help="seconds per position (default 2)")
        p.add_argument("--max-nodes", type=int, default=200_000, help="node budget per position (default 200000)")
        p.add_argument(
            "--strategy",
            choices=["best_first", "dfs", "portfolio", "restarts"],
            default="restarts",
            help="search strategy (default restarts)",
        )
        p.add_argument("--no-autoplay", action="store_true", help="disable sound safe-foundation autoplay")
        p.add_argument("--no-canonical", action="store_true", help="disable symmetry-reduced visited keys")

    solve_parser = sub.add_parser("solve", help="solve one seeded deal")
    solve_parser.add_argument("--seed", type=int, required=True)
    solve_parser.add_argument("--verbose", action="store_true", help="print every move")
    solve_parser.add_argument("--validate", action="store_true", default=True, help=argparse.SUPPRESS)
    common(solve_parser)
    solve_parser.set_defaults(func=command_solve)

    bench_parser = sub.add_parser("bench", help="benchmark a range of deals")
    bench_parser.add_argument("--seeds", default="1-10", help="comma list or range, e.g. 1-30")
    bench_parser.add_argument("--json", action="store_true")
    common(bench_parser)
    bench_parser.set_defaults(func=command_bench)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
