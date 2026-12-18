# -*- coding: utf-8 -*-
import unittest

from agv_route_optimizer.grid import GridMap
from agv_route_optimizer.routing import (CostParams, FleetConfig, RoutingError, Task,
                                  bfs_distance_map, optimize_warehouse_routes)

GRID_TXT = """
#####################
#...................#
#...................#
#...................#
#...................#
#####################
"""


def make_grid(depot_col=1):
    """Open 6x21 warehouse: depot in row 1, free interior, border walls."""
    base = [list(line) for line in GRID_TXT.strip("\n").splitlines()]
    base[1][depot_col] = "S"
    base[-2][-2] = "G"   # marcador requerido por GridMap.parse (no se usa aquí)
    grid = GridMap.parse("\n".join("".join(r) for r in base))
    return grid, grid.start


class TestDistanceMap(unittest.TestCase):
    def test_bfs_distances_on_open_row(self):
        grid, depot = make_grid(1)
        dm = bfs_distance_map(grid, depot)
        self.assertEqual(dm[(1, 1)], 0)
        self.assertEqual(dm[(1, 17)], 16)
        self.assertEqual(dm[(2, 5)], 5)  # 1 abajo + 4 derecha


class TestRouting(unittest.TestCase):
    def setUp(self):
        self.grid, self.depot = make_grid(1)

    def make_tasks(self, cols=(5, 9, 13, 17), demand=10.0, service=60.0):
        return [Task(id=f"P{i+1}", name=f"Pedido {i+1}", cell=(1, c),
                     demand=demand, service_s=service) for i, c in enumerate(cols)]

    def test_single_vehicle_visits_all_tasks_in_order(self):
        tasks = self.make_tasks()
        fleet = FleetConfig(vehicles=1, capacity=100, speed=1.0, fixed_cost=0.0)
        costs = CostParams(cell_size_m=1.0, cost_per_meter=1.0, cost_per_hour=0.0, balance_weight=0.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, costs)
        self.assertTrue(sol.feasible)
        self.assertEqual(len(sol.routes), 1)
        route = sol.routes[0]
        self.assertEqual([t.id for t in route.tasks], ["P1", "P2", "P3", "P4"])
        self.assertAlmostEqual(route.distance_m, 32.0)     # 4+4+4+4 + 16 de vuelta
        self.assertAlmostEqual(route.duration_s, 32.0 + 240.0)
        self.assertAlmostEqual(route.load, 40.0)
        self.assertAlmostEqual(route.cost, 32.0)
        self.assertAlmostEqual(sol.total_distance_m, 32.0)
        self.assertAlmostEqual(sol.makespan_min, 272.0 / 60.0)
        self.assertAlmostEqual(sol.imbalance_min, 0.0)
        self.assertAlmostEqual(sol.score, 32.0)
        # Línea base sin agrupar: 4 rutas individuales ida+vuelta (4, 8, 12 y 16 -> 80 m)
        self.assertAlmostEqual(sol.baseline_cost, 80.0)
        self.assertAlmostEqual(sol.saving_pct, 60.0)

    def test_capacity_forces_one_task_per_route(self):
        tasks = self.make_tasks(demand=6.0, service=0.0)
        fleet = FleetConfig(vehicles=4, capacity=10, speed=1.0, fixed_cost=0.0)
        costs = CostParams(cost_per_meter=1.0, cost_per_hour=0.0, balance_weight=0.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, costs)
        self.assertTrue(sol.feasible)
        self.assertEqual(len(sol.routes), 4)
        for route in sol.routes:
            self.assertEqual(len(route.tasks), 1)
            self.assertLessEqual(route.load, 10)
        served = sorted(t.id for r in sol.routes for t in r.tasks)
        self.assertEqual(served, ["P1", "P2", "P3", "P4"])
        # Sin agrupación posible: el coste coincide con la línea base (ahorro 0 %)
        self.assertAlmostEqual(sol.baseline_cost, sol.total_cost)
        self.assertAlmostEqual(sol.saving_pct, 0.0)

    def test_bin_packing_fleet_limit_detected(self):
        # 6+6+6 = 18 kg caben en 2 AGVs de 10 kg por peso total, pero ningún par cabe
        tasks = self.make_tasks(cols=(5, 9, 13), demand=6.0, service=0.0)
        fleet = FleetConfig(vehicles=2, capacity=10, speed=1.0, fixed_cost=0.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, CostParams())
        self.assertFalse(sol.feasible)
        self.assertIn("no es suficiente", sol.message)
        self.assertIn("3", sol.message)  # al menos 3 AGVs por capacidad
        self.assertEqual(sol.routes, [])

    def test_total_demand_exceeds_fleet_capacity(self):
        tasks = self.make_tasks(demand=6.0, service=0.0)    # 24 kg > 2 x 10 kg
        fleet = FleetConfig(vehicles=2, capacity=10, speed=1.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, CostParams())
        self.assertFalse(sol.feasible)
        self.assertIn("Capacidad insuficiente", sol.message)
        self.assertEqual(len(sol.unassigned), 4)
        self.assertEqual(sol.baseline_cost, 0.0)
        self.assertEqual(sol.saving_pct, 0.0)

    def test_balance_uses_available_fleet(self):
        grid, depot = make_grid(10)
        tasks = [Task("A", "Izquierda", (1, 3), 5.0, 0.0),
                 Task("B", "Derecha", (1, 17), 5.0, 0.0)]
        costs = CostParams(cell_size_m=1.0, cost_per_meter=1.0, cost_per_hour=0.0, balance_weight=1.0)
        fleet2 = FleetConfig(vehicles=2, capacity=10, speed=1.0, fixed_cost=0.0)
        sol2 = optimize_warehouse_routes(grid, depot, tasks, fleet2, costs)
        self.assertTrue(sol2.feasible)
        self.assertEqual(len(sol2.routes), 2)               # reparte para bajar el makespan
        self.assertAlmostEqual(sol2.makespan_min, 14.0 / 60.0)
        fleet1 = FleetConfig(vehicles=1, capacity=10, speed=1.0, fixed_cost=0.0)
        sol1 = optimize_warehouse_routes(grid, depot, tasks, fleet1, costs)
        self.assertTrue(sol1.feasible)
        self.assertEqual(len(sol1.routes), 1)
        self.assertAlmostEqual(sol1.total_distance_m, 28.0)
        self.assertGreater(sol1.score, sol2.score)
        self.assertGreater(sol1.makespan_min, sol2.makespan_min)

    def test_fixed_cost_avoids_unnecessary_vehicles(self):
        tasks = self.make_tasks(cols=(5, 9), demand=5.0, service=0.0)
        fleet = FleetConfig(vehicles=3, capacity=50, speed=1.0, fixed_cost=10.0)
        costs = CostParams(cost_per_meter=1.0, cost_per_hour=0.0, balance_weight=0.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, costs)
        self.assertTrue(sol.feasible)
        self.assertEqual(len(sol.routes), 1)               # una ruta es más barata que dos
        self.assertAlmostEqual(sol.total_cost, sol.total_distance_m + 10.0)

    def test_unassigned_tasks_are_reported(self):
        tasks = self.make_tasks(cols=(5, 9), demand=10.0, service=0.0)
        tasks.append(Task("W", "En estantería", (0, 0), 5.0, 0.0))
        tasks.append(Task("H", "Demasiado pesado", (1, 13), 500.0, 0.0))
        fleet = FleetConfig(vehicles=2, capacity=50, speed=1.0, fixed_cost=0.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, CostParams())
        self.assertTrue(sol.feasible)
        self.assertEqual(sorted(t.id for t in sol.unassigned), ["H", "W"])
        served = sorted(t.id for r in sol.routes for t in r.tasks)
        self.assertEqual(served, ["P1", "P2"])
        self.assertIn("2 pedido(s) sin asignar", sol.message)

    def test_no_tasks(self):
        sol = optimize_warehouse_routes(self.grid, self.depot, [], FleetConfig(), CostParams())
        self.assertTrue(sol.feasible)
        self.assertEqual(sol.routes, [])
        self.assertIn("Sin pedidos", sol.message)

    def test_solution_consistency_and_kpis(self):
        grid, depot = make_grid(10)
        tasks = [Task("A", "A", (1, 3), 6.0, 30.0),
                 Task("B", "B", (1, 6), 6.0, 15.0),
                 Task("C", "C", (1, 14), 6.0, 20.0),
                 Task("D", "D", (1, 17), 6.0, 10.0),
                 Task("E", "E", (2, 9), 4.0, 25.0)]
        fleet = FleetConfig(vehicles=2, capacity=16, speed=1.0, fixed_cost=2.0)
        costs = CostParams(cell_size_m=1.0, cost_per_meter=0.5, cost_per_hour=12.0, balance_weight=0.4)
        sol = optimize_warehouse_routes(grid, depot, tasks, fleet, costs)
        self.assertTrue(sol.feasible)
        self.assertLessEqual(len(sol.routes), 2)
        served = [t.id for r in sol.routes for t in r.tasks]
        self.assertEqual(sorted(served), ["A", "B", "C", "D", "E"])
        durs = []
        for r in sol.routes:
            self.assertLessEqual(r.load, 16 + 1e-9)
            self.assertAlmostEqual(r.load, sum(t.demand for t in r.tasks))
            expected_dur = r.distance_m / 1.0 + sum(t.service_s for t in r.tasks)
            self.assertAlmostEqual(r.duration_s, expected_dur)
            expected_cost = r.distance_m * 0.5 + expected_dur / 3600.0 * 12.0 + 2.0
            self.assertAlmostEqual(r.cost, expected_cost)
            durs.append(r.duration_s / 60.0)
        self.assertAlmostEqual(sol.total_cost, sum(r.cost for r in sol.routes))
        self.assertAlmostEqual(sol.total_distance_m, sum(r.distance_m for r in sol.routes))
        self.assertAlmostEqual(sol.makespan_min, max(durs))
        self.assertAlmostEqual(sol.imbalance_min, max(durs) - sum(durs) / len(durs))
        self.assertAlmostEqual(sol.score, sol.total_cost + 0.4 * sol.makespan_min)
        # Línea base sin agrupar calculada desde las distancias reales del almacén
        dm = bfs_distance_map(grid, depot)
        expected_baseline = 0.0
        for t in tasks:
            round_trip = 2.0 * dm[t.cell] * 1.0
            round_trip_s = round_trip / 1.0 + t.service_s
            expected_baseline += round_trip * 0.5 + round_trip_s / 3600.0 * 12.0 + 2.0
        self.assertAlmostEqual(sol.baseline_cost, expected_baseline)
        self.assertAlmostEqual(
            sol.saving_pct,
            (expected_baseline - sol.total_cost) / expected_baseline * 100.0,
        )
        self.assertGreater(sol.saving_pct, 0.0)

    def test_baseline_and_savings_for_ungrouped_routes(self):
        # Demanda 6 kg y capacidad 10 kg: cada pedido viaja solo (4 rutas individuales)
        tasks = self.make_tasks(demand=6.0, service=0.0)
        fleet = FleetConfig(vehicles=4, capacity=10, speed=1.0, fixed_cost=1.0)
        costs = CostParams(cell_size_m=1.0, cost_per_meter=2.0, cost_per_hour=6.0, balance_weight=0.0)
        sol = optimize_warehouse_routes(self.grid, self.depot, tasks, fleet, costs)
        self.assertTrue(sol.feasible)
        self.assertEqual(len(sol.routes), 4)
        dm = bfs_distance_map(self.grid, self.depot)
        expected = 0.0
        for t in tasks:
            round_trip = 2.0 * dm[t.cell]
            expected += round_trip * 2.0 + (round_trip / 1.0) / 3600.0 * 6.0 + 1.0
        self.assertAlmostEqual(sol.baseline_cost, expected)
        self.assertAlmostEqual(sol.total_cost, expected)
        self.assertAlmostEqual(sol.saving_pct, 0.0)

    def test_default_scenario_parity_and_savings(self):
        """Escenario 25x15 de la web: paridad numerica y ahorro frente a sin agrupar."""
        cols, rows = 25, 15
        base = []
        for r in range(rows):
            row = []
            for c in range(cols):
                border = r in (0, rows - 1) or c in (0, cols - 1)
                shelf_row = 3 <= r <= rows - 3 and ((r - 3) % 3) in (0, 1)
                aisle = (c % 5) == 1
                row.append("#" if border or (shelf_row and not aisle) else ".")
            base.append(row)
        base[1][1] = "S"
        base[13][23] = "G"
        grid = GridMap.parse("\n".join("".join(r) for r in base))
        depot = grid.start
        spots = [(1, 6), (2, 11), (1, 16), (5, 6), (5, 16), (8, 11), (8, 21), (11, 6), (11, 16), (13, 21)]
        demands = [12, 8, 15, 10, 18, 7, 14, 9, 11, 13]
        services = [30, 20, 45, 25, 40, 20, 35, 25, 30, 35]
        tasks = [Task(f"P{i + 1}", f"Pedido {i + 1}", spots[i], float(demands[i]), float(services[i]))
                 for i in range(10)]
        fleet = FleetConfig(vehicles=2, capacity=70.0, speed=1.2, fixed_cost=4.0)
        costs = CostParams(cell_size_m=1.0, cost_per_meter=0.02, cost_per_hour=15.0, balance_weight=0.5)
        sol = optimize_warehouse_routes(grid, depot, tasks, fleet, costs)
        self.assertTrue(sol.feasible)
        self.assertEqual(len(sol.routes), 2)
        self.assertEqual(sol.unassigned, [])
        self.assertAlmostEqual(sol.total_cost, 11.95, places=2)
        self.assertAlmostEqual(sol.total_distance_m, 114.0, places=1)
        self.assertAlmostEqual(sol.makespan_min, 3.44, places=2)
        self.assertAlmostEqual(sol.baseline_cost, 49.48611111111113, places=6)
        self.assertAlmostEqual(sol.saving_pct, 75.85854616895875, places=6)
        self.assertGreater(sol.saving_pct, 0.0)
        self.assertLess(sol.total_cost, sol.baseline_cost)

    def test_invalid_configuration_raises(self):
        tasks = self.make_tasks()
        with self.assertRaises(RoutingError):
            optimize_warehouse_routes(self.grid, (0, 0), tasks)      # depósito en muro
        with self.assertRaises(RoutingError):
            optimize_warehouse_routes(self.grid, self.depot, tasks, FleetConfig(vehicles=0))
        with self.assertRaises(RoutingError):
            optimize_warehouse_routes(self.grid, self.depot, tasks, FleetConfig(capacity=0))
        with self.assertRaises(RoutingError):
            optimize_warehouse_routes(self.grid, self.depot, tasks, FleetConfig(speed=-1))


if __name__ == "__main__":
    unittest.main()
