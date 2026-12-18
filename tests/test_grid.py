# -*- coding: utf-8 -*-
import unittest
from pathlib import Path

from agv_route_optimizer.grid import (GridMap, astar, bfs, dijkstra, path_cost)

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = (ROOT / "examples" / "almacen.txt").read_text(encoding="utf-8")


class TestGridParsing(unittest.TestCase):
    def test_parse_warehouse(self):
        grid = GridMap.parse(WAREHOUSE)
        self.assertEqual((grid.height, grid.width), (17, 31))
        self.assertEqual(grid.start, (1, 1))
        self.assertEqual(grid.goal, (15, 25))
        self.assertTrue(grid.walls)

    def test_invalid_maps(self):
        cases = [
            "",                          # empty
            "S.G\n####",                 # ragged row
            "S.#\n...",                  # no goal
            "S.GS\n....",                # two starts
            "S.GX\n....",                # unknown character
        ]
        for text in cases:
            with self.assertRaises(ValueError):
                GridMap.parse(text)


class TestGridSearch(unittest.TestCase):
    def setUp(self):
        self.grid = GridMap.parse(WAREHOUSE)

    def tearDown(self):
        pass

    def test_astar_warehouse_4way_optimal(self):
        result = astar(self.grid)
        ref = dijkstra(self.grid)
        self.assertTrue(result.found)
        self.assertEqual(result.path[0], self.grid.start)
        self.assertEqual(result.path[-1], self.grid.goal)
        self.assertAlmostEqual(result.cost, ref.cost)
        self.assertAlmostEqual(path_cost(self.grid, result.path), result.cost)

    def test_astar_warehouse_diagonal(self):
        result = astar(self.grid, diagonal=True)
        ref = dijkstra(self.grid, diagonal=True)
        straight = astar(self.grid, diagonal=False)
        self.assertTrue(result.found)
        self.assertAlmostEqual(result.cost, ref.cost)
        self.assertAlmostEqual(path_cost(self.grid, result.path, diagonal=True), result.cost)
        self.assertLess(result.cost, straight.cost)  # diagonal shortcuts are cheaper

    def test_bfs_matches_astar_on_uniform_grid(self):
        result_bfs = bfs(self.grid)
        result_astar = astar(self.grid)
        self.assertTrue(result_bfs.found)
        self.assertEqual(len(result_bfs.path) - 1, int(result_astar.cost))

    def test_dijkstra_and_astar_expand_same_optimum(self):
        for diagonal in (False, True):
            d = dijkstra(self.grid, diagonal=diagonal)
            a = astar(self.grid, diagonal=diagonal)
            self.assertAlmostEqual(d.cost, a.cost)
            self.assertLessEqual(a.expanded, d.expanded)

    def test_no_path(self):
        grid = GridMap.parse("S#G\n.#.\n.#.\n")
        for result in (bfs(grid), dijkstra(grid), astar(grid)):
            self.assertFalse(result.found)
            self.assertEqual(result.path, [])
            self.assertTrue(result.explored)

    def test_small_solvable_map(self):
        grid = GridMap.parse("S..G\n##.#\n....\n")
        result = astar(grid)
        self.assertTrue(result.found)
        self.assertEqual(result.path, [(0, 0), (0, 1), (0, 2), (0, 3)])
        self.assertAlmostEqual(result.cost, 3.0)

    def test_corner_cutting_is_forbidden(self):
        grid = GridMap.parse("S#.\n.#.\n..G\n")
        neighbours = dict(grid.neighbors((0, 0), diagonal=True))
        self.assertNotIn((1, 1), neighbours)      # diagonal cell is a wall
        self.assertIn((1, 0), neighbours)
        # From (1, 0) the diagonal to (2, 1) would cut the corner (1, 1).
        neighbours_from_1_0 = dict(grid.neighbors((1, 0), diagonal=True))
        self.assertNotIn((2, 1), neighbours_from_1_0)

    def test_weighted_astar_returns_valid_path(self):
        optimal = astar(self.grid)
        weighted = astar(self.grid, weight=2.5)
        self.assertTrue(weighted.found)
        self.assertGreaterEqual(weighted.cost + 1e-9, optimal.cost)
        self.assertAlmostEqual(path_cost(self.grid, weighted.path), weighted.cost)
        self.assertLessEqual(weighted.expanded, optimal.expanded)

    def test_path_cost_rejects_illegal_moves(self):
        with self.assertRaises(ValueError):
            path_cost(self.grid, [(1, 1), (0, 0)])

    def test_ascii_rendering_marks_path(self):
        result = astar(self.grid)
        rendered = self.grid.to_ascii(result.path)
        self.assertIn("S", rendered)
        self.assertIn("G", rendered)
        self.assertIn("*", rendered)


if __name__ == "__main__":
    unittest.main()
