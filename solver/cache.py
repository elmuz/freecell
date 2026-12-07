"""A small exact-state cache for solver results.

The server is stateless, but a cache is not game state: it is derived data that
can be discarded at any time. The useful part is that one solve of a deal
populates a hint for every position along the winning line, so a player who
follows the hint pays nothing until they deviate.

Keys are the exact compact state, not the canonical one. The canonical key is
right for pruning the search, but a cached line contains concrete column and
free-cell indices; serving it for an isomorphic-but-differently-ordered state
would be a replay bug. Exact keys cost a little memory and remove that class of
mistake.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from .search import SolveConfig, SolveResult, Status, solve
from .state import Move, State, apply_move, is_win


@dataclass
class CachedSolution:
    """A cached verdict plus a shared winning line and a cursor into it."""

    status: Status
    line: tuple[Move, ...] = ()
    index: int = 0
    nodes: int = 0
    elapsed: float = 0.0
    cached: bool = True

    @property
    def first_move(self) -> Move | None:
        if self.status != "solved" or self.index >= len(self.line):
            return None
        return self.line[self.index]

    @property
    def remaining(self) -> tuple[Move, ...]:
        if self.status != "solved":
            return ()
        return self.line[self.index :]

    def as_result(self) -> SolveResult:
        return SolveResult(
            status=self.status,
            line=list(self.remaining),
            nodes=self.nodes,
            elapsed=self.elapsed,
            exhausted=self.status != "unknown",
            reason="cache",
        )


class SolutionCache:
    """LRU cache of exact positions -> verdict/line cursor."""

    def __init__(self, config: SolveConfig | None = None, max_entries: int = 100_000) -> None:
        self.config = config or SolveConfig()
        self.max_entries = max_entries
        self._data: OrderedDict[State, CachedSolution] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._data)

    def get(self, state: State) -> CachedSolution | None:
        entry = self._data.get(state)
        if entry is None:
            self.misses += 1
            return None
        self._data.move_to_end(state)
        self.hits += 1
        entry.cached = True
        return entry

    def invalidate(self, state: State) -> None:
        self._data.pop(state, None)

    def put(self, state: State, entry: CachedSolution) -> None:
        self._data[state] = entry
        self._data.move_to_end(state)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)

    def hint(self, state: State, config: SolveConfig | None = None) -> CachedSolution:
        """Return a cached verdict/line, or solve and populate the cache."""
        hit = self.get(state)
        if hit is not None:
            return hit

        result = solve(state, config or self.config)
        if result.status == "unknown":
            # Do not negative-cache a timeout: a later request may use a
            # different budget, and an unknown is not evidence of anything.
            return CachedSolution("unknown", nodes=result.nodes, elapsed=result.elapsed, cached=False)

        if result.status == "lost":
            entry = CachedSolution("lost", nodes=result.nodes, elapsed=result.elapsed, cached=False)
            self.put(state, entry)
            return entry

        self._populate_line(state, result)
        entry = self.get(state)
        if entry is None:
            # The line did not verify as a win, so it was not cached. Return
            # the solver's answer but do not make it a cached fact.
            return CachedSolution(
                "solved",
                line=tuple(result.line),
                nodes=result.nodes,
                elapsed=result.elapsed,
                cached=False,
            )
        entry.cached = False
        return entry

    def _populate_line(self, state: State, result: SolveResult) -> None:
        """Store the remaining line at every position along a solved line."""
        line = tuple(result.line)
        current = state
        for index, move in enumerate(line):
            self.put(
                current,
                CachedSolution("solved", line=line, index=index, nodes=result.nodes, elapsed=result.elapsed),
            )
            current = apply_move(current, move)
        # The final position is won; store an empty remaining line.
        if not is_win(current):
            return
        self.put(
            current,
            CachedSolution("solved", line=line, index=len(line), nodes=result.nodes, elapsed=result.elapsed),
        )
