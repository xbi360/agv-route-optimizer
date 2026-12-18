# -*- coding: utf-8 -*-
"""Grid pathfinding: BFS, Dijkstra and A*.

Implemented from scratch following the Red Blob Games tutorial
"Introduction to the A* Algorithm":
https://www.redblobgames.com/pathfinding/a-star/introduction.html

The map is an ASCII grid loaded from text:
    #  wall
    .  free cell
    S  start
    G  goal
Cells are ``(row, col)`` tuples. Movement is 4-connected by default and
8-connected when ``diagonal=True`` (diagonal moves cost sqrt(2) and cannot
cut through wall corners).
"""

from __future__ import annotations

import heapq
import math
from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

Cell = Tuple[int, int]

DIRECTIONS_4: Tuple[Cell, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
DIRECTIONS_8: Tuple[Cell, ...] = DIRECTIONS_4 + ((-1, -1), (-1, 1), (1, -1), (1, 1))

SQRT2 = math.sqrt(2.0)


@dataclass
class GridMap:
    """Rectangular grid with walls, start and goal positions."""

    width: int
    height: int
    walls: Set[Cell]
    start: Cell
    goal: Cell

    @classmethod
    def parse(cls, text: str) -> "GridMap":
        """Build a map from its ASCII representation."""
        rows = [line.rstrip() for line in text.splitlines() if line.strip() != ""]
        if not rows:
            raise ValueError("empty map")
        width = len(rows[0])
        walls: Set[Cell] = set()
        start: Optional[Cell] = None
        goal: Optional[Cell] = None
        for r, row in enumerate(rows):
            if len(row) != width:
                raise ValueError(f"row {r} has length {len(row)}, expected {width}")
            for c, ch in enumerate(row):
                if ch == "#":
                    walls.add((r, c))
                elif ch == "S":
                    if start is not None:
                        raise ValueError("map has more than one start 'S'")
                    start = (r, c)
                elif ch == "G":
                    if goal is not None:
                        raise ValueError("map has more than one goal 'G'")
                    goal = (r, c)
                elif ch in (".", " "):
                    continue
                else:
                    raise ValueError(f"unknown map character {ch!r} at row {r}, col {c}")
        if start is None or goal is None:
            raise ValueError("map needs exactly one 'S' and one 'G'")
        return cls(width=width, height=len(rows), walls=walls, start=start, goal=goal)

    def in_bounds(self, cell: Cell) -> bool:
        r, c = cell
        return 0 <= r < self.height and 0 <= c < self.width

    def is_free(self, cell: Cell) -> bool:
        return self.in_bounds(cell) and cell not in self.walls

    def neighbors(self, cell: Cell, diagonal: bool = False) -> List[Tuple[Cell, float]]:
        """Return ``(neighbor, step_cost)`` for every traversable neighbor."""
        r, c = cell
        directions = DIRECTIONS_8 if diagonal else DIRECTIONS_4
        result: List[Tuple[Cell, float]] = []
        for dr, dc in directions:
            nxt = (r + dr, c + dc)
            if nxt in self.walls or not self.in_bounds(nxt):
                continue
            if dr != 0 and dc != 0:
                # No corner cutting: both orthogonal cells must be free.
                if (r + dr, c) in self.walls or (r, c + dc) in self.walls:
                    continue
                result.append((nxt, SQRT2))
            else:
                result.append((nxt, 1.0))
        return result

    @staticmethod
    def heuristic(a: Cell, b: Cell, diagonal: bool = False) -> float:
        """Admissible heuristic: Manhattan (4-way) or octile (8-way)."""
        dr = abs(a[0] - b[0])
        dc = abs(a[1] - b[1])
        if diagonal:
            return (dr + dc) + (SQRT2 - 2.0) * min(dr, dc)
        return float(dr + dc)

    def to_ascii(self, path: Optional[List[Cell]] = None) -> str:
        """Render the map (optionally with the path marked as '*')."""
        marks = set(path[1:-1]) if path else set()
        lines: List[str] = []
        for r in range(self.height):
            chars: List[str] = []
            for c in range(self.width):
                cell = (r, c)
                if cell == self.start:
                    chars.append("S")
                elif cell == self.goal:
                    chars.append("G")
                elif cell in self.walls:
                    chars.append("#")
                elif cell in marks:
                    chars.append("*")
                else:
                    chars.append(".")
            lines.append("".join(chars))
        return "\n".join(lines)


@dataclass
class SearchResult:
    """Output of a grid search."""

    path: List[Cell]
    cost: float
    expanded: int
    explored: List[Cell]

    @property
    def found(self) -> bool:
        return bool(self.path)


def _reconstruct(came_from: Dict[Cell, Optional[Cell]], start: Cell,
                 goal: Cell) -> List[Cell]:
    path: List[Cell] = []
    current: Optional[Cell] = goal
    while current is not None:
        path.append(current)
        if current == start:
            break
        current = came_from.get(current)
    path.reverse()
    return path


def bfs(grid: GridMap, diagonal: bool = False) -> SearchResult:
    """Breadth-first search (unweighted shortest path)."""
    frontier: deque[Cell] = deque([grid.start])
    came_from: Dict[Cell, Optional[Cell]] = {grid.start: None}
    explored: List[Cell] = []

    while frontier:
        current = frontier.popleft()
        explored.append(current)
        if current == grid.goal:
            break
        for nxt, _cost in grid.neighbors(current, diagonal):
            if nxt not in came_from:
                came_from[nxt] = current
                frontier.append(nxt)

    if grid.goal not in came_from:
        return SearchResult([], math.inf, len(explored), explored)
    path = _reconstruct(came_from, grid.start, grid.goal)
    return SearchResult(path, float(len(path) - 1), len(explored), explored)


def dijkstra(grid: GridMap, diagonal: bool = False) -> SearchResult:
    """Dijkstra's algorithm: expand the frontier by cost from the start."""
    return _best_first(grid, diagonal=diagonal, heuristic_weight=0.0)


def astar(grid: GridMap, diagonal: bool = False, weight: float = 1.0) -> SearchResult:
    """A* search.

    ``weight=1.0`` is the classical optimal A*; values > 1.0 trade
    optimality for speed (weighted A*, as mentioned in Red Blob Games).
    """
    return _best_first(grid, diagonal=diagonal, heuristic_weight=weight)


def _best_first(grid: GridMap, *, diagonal: bool, heuristic_weight: float) -> SearchResult:
    """Shared priority-queue loop for Dijkstra (weight 0) and A*."""
    frontier: List[Tuple[float, int, Cell]] = []
    counter = 0
    heapq.heappush(frontier, (0.0, counter, grid.start))

    came_from: Dict[Cell, Optional[Cell]] = {grid.start: None}
    cost_so_far: Dict[Cell, float] = {grid.start: 0.0}
    explored: List[Cell] = []
    closed: Set[Cell] = set()

    while frontier:
        _priority, _tie, current = heapq.heappop(frontier)
        if current in closed:
            continue
        closed.add(current)
        explored.append(current)

        if current == grid.goal:
            break

        for nxt, step_cost in grid.neighbors(current, diagonal):
            new_cost = cost_so_far[current] + step_cost
            if nxt not in cost_so_far or new_cost < cost_so_far[nxt]:
                cost_so_far[nxt] = new_cost
                priority = new_cost + heuristic_weight * grid.heuristic(nxt, grid.goal, diagonal)
                counter += 1
                heapq.heappush(frontier, (priority, counter, nxt))
                came_from[nxt] = current

    if grid.goal not in came_from:
        return SearchResult([], math.inf, len(explored), explored)
    path = _reconstruct(came_from, grid.start, grid.goal)
    return SearchResult(path, cost_so_far[grid.goal], len(explored), explored)


def path_cost(grid: GridMap, path: List[Cell], diagonal: bool = False) -> float:
    """Validate *path* and return its movement cost."""
    if len(path) < 2:
        return 0.0
    total = 0.0
    for a, b in zip(path, path[1:]):
        moves = {nxt: cost for nxt, cost in grid.neighbors(a, diagonal)}
        if b not in moves:
            raise ValueError(f"illegal move {a} -> {b}")
        total += moves[b]
    return total
