# -*- coding: utf-8 -*-
"""Operational warehouse route optimization with a limited fleet of AGVs.

Problem
-------
Given a warehouse grid (free cells and shelves/walls), a depot cell, a list
of pick orders (cell, weight, service time) and a fleet of AGVs (capacity,
speed, fixed cost per vehicle, maximum number of vehicles), build one route
per used AGV starting and ending at the depot so that:

* every order is visited exactly once,
* the load of each route does not exceed the AGV capacity,
* the number of non-empty routes is at most the fleet size,
* the operational cost plus an imbalance penalty is minimised.

Cost model
----------
route_cost = distance_m * cost_per_meter
           + duration_hours * cost_per_hour
           + fixed_cost_per_used_vehicle

duration_s = travel_time_s + sum(service_s of the orders in the route)
makespan   = max(duration_min)  (duration of the longest/critical route)
imbalance  = makespan - mean(duration_min)   (reported balance KPI)
score      = sum(route_cost) + balance_weight * makespan

Penalising the longest route (``balance_weight`` in EUR/min) makes the solver
use the available fleet in a balanced way: splitting work across AGVs lowers
the makespan and therefore the objective.

Baseline and savings
--------------------
``baseline_cost`` is the operational cost of serving every assignable order in
its own individual round trip from the depot (no grouping, fleet limit ignored,
same cost parameters). ``saving_pct`` is the percentage reduction of
``total_cost`` with respect to that baseline.

Solver
------
1. Exact shortest-path distances on the grid between depot and orders.
2. Clarke-Wright savings with capacity check to build a feasible initial
   solution (merging routes while the fleet limit requires it or while the
   merge reduces cost).
3. Deterministic local search: 2-opt (intra-route), relocate, relocate to a
   new route (if fleet slots remain), swap and 2-opt* (inter-route), always
   accepting moves that strictly reduce the objective ``score``.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .grid import Cell, GridMap

EPS = 1e-9


class RoutingError(ValueError):
    """Raised for invalid solver configuration."""


@dataclass(frozen=True)
class Task:
    id: str
    name: str
    cell: Cell
    demand: float
    service_s: float = 0.0


@dataclass
class FleetConfig:
    vehicles: int = 2          # maximum number of AGVs available
    capacity: float = 60.0     # kg per AGV
    speed: float = 1.2         # m/s
    fixed_cost: float = 4.0    # EUR per AGV used


@dataclass
class CostParams:
    cell_size_m: float = 1.0
    cost_per_meter: float = 0.02   # EUR / m
    cost_per_hour: float = 15.0    # EUR / h of route duration
    balance_weight: float = 0.50   # EUR / min of the longest route (makespan)


@dataclass
class Route:
    vehicle: int                 # 1-based AGV number
    tasks: List[Task]
    distance_m: float
    duration_s: float
    load: float
    cost: float


@dataclass
class Solution:
    feasible: bool
    message: str
    routes: List[Route] = field(default_factory=list)
    unassigned: List[Task] = field(default_factory=list)
    total_cost: float = 0.0
    total_distance_m: float = 0.0
    total_duration_min: float = 0.0
    makespan_min: float = 0.0
    imbalance_min: float = 0.0
    score: float = 0.0
    baseline_cost: float = 0.0
    saving_pct: float = 0.0


# ---------------------------------------------------------------------------
# Grid distances
# ---------------------------------------------------------------------------

def bfs_distance_map(grid: GridMap, source: Cell) -> Dict[Cell, int]:
    """Shortest orthogonal step distance from *source* to every free cell."""
    dist: Dict[Cell, int] = {source: 0}
    queue: deque[Cell] = deque([source])
    while queue:
        cur = queue.popleft()
        dc = dist[cur] + 1
        for nxt, _cost in grid.neighbors(cur, diagonal=False):
            if nxt not in dist:
                dist[nxt] = dc
                queue.append(nxt)
    return dist


# ---------------------------------------------------------------------------
# Solver internals
# ---------------------------------------------------------------------------

class _Solver:
    def __init__(self, dist: List[List[float]], demands: List[float],
                 services: List[float], fleet: FleetConfig, costs: CostParams,
                 max_moves: int = 400) -> None:
        self.d = dist
        self.dem = demands          # index 0 = depot (0 demand)
        self.serv = services        # index 0 = depot (0 service)
        self.fleet = fleet
        self.costs = costs
        self.max_moves = max_moves

    # -- route evaluation ---------------------------------------------------
    def seq_distance(self, seq: Sequence[int]) -> float:
        if not seq:
            return 0.0
        d = self.d
        total = d[0][seq[0]]
        for a, b in zip(seq, seq[1:]):
            total += d[a][b]
        return total + d[seq[-1]][0]

    def seq_load(self, seq: Sequence[int]) -> float:
        return sum(self.dem[i] for i in seq)

    def route_stats(self, seq: Sequence[int]) -> Tuple[float, float, float, float]:
        dist = self.seq_distance(seq)
        load = self.seq_load(seq)
        travel_s = dist / self.fleet.speed if self.fleet.speed > 0 else float("inf")
        duration_s = travel_s + sum(self.serv[i] for i in seq)
        cost = (dist * self.costs.cost_per_meter +
                duration_s / 3600.0 * self.costs.cost_per_hour +
                self.fleet.fixed_cost)
        return dist, duration_s, load, cost

    def score(self, routes: Sequence[Sequence[int]]) -> Tuple[float, List[Tuple[float, float, float, float]]]:
        stats = [self.route_stats(r) for r in routes if r]
        if not stats:
            return 0.0, []
        total_cost = sum(s[3] for s in stats)
        makespan_min = max(s[1] / 60.0 for s in stats)
        return total_cost + self.costs.balance_weight * makespan_min, stats

    # -- initial solution: Clarke-Wright savings ----------------------------
    def initial_routes(self, n: int) -> Optional[List[List[int]]]:
        """Start with one route per task and merge via savings.

        Returns None if no capacity-feasible merging reaches the fleet limit.
        """
        capacity = self.fleet.capacity
        routes: List[List[int]] = [[i] for i in range(1, n + 1)]
        fixed = self.fleet.fixed_cost

        while True:
            best_gain = -float("inf")
            best_candidate: Optional[Tuple[int, int, List[int]]] = None
            must_merge = len(routes) > self.fleet.vehicles
            for ia in range(len(routes)):
                a = routes[ia]
                for ib in range(len(routes)):
                    if ia == ib:
                        continue
                    b = routes[ib]
                    if self.seq_load(a) + self.seq_load(b) > capacity + EPS:
                        continue
                    dist_a = self.seq_distance(a)
                    dist_b = self.seq_distance(b)
                    dur_a = dist_a / self.fleet.speed + sum(self.serv[i] for i in a)
                    dur_b = dist_b / self.fleet.speed + sum(self.serv[i] for i in b)
                    candidates = [a + b, a + list(reversed(b))]
                    for merged in candidates:
                        dist_m = self.seq_distance(merged)
                        dur_m = dist_m / self.fleet.speed + sum(self.serv[i] for i in merged)
                        gain = (fixed
                                + (dist_a + dist_b - dist_m) * self.costs.cost_per_meter
                                + ((dur_a + dur_b - dur_m) / 3600.0) * self.costs.cost_per_hour)
                        if gain > best_gain:
                            best_gain = gain
                            best_candidate = (ia, ib, merged)
            if best_candidate is None:
                break
            if not must_merge and best_gain <= EPS:
                break
            ia, ib, merged = best_candidate
            new_routes = [r for k, r in enumerate(routes) if k not in (ia, ib)]
            new_routes.append(merged)
            routes = new_routes
        if len(routes) > self.fleet.vehicles:
            return None
        return routes

    # -- local search -------------------------------------------------------
    def improve(self, routes: List[List[int]]) -> List[List[int]]:
        routes = [list(r) for r in routes if r]
        best_score, _ = self.score(routes)
        K = self.fleet.vehicles
        cap = self.fleet.capacity
        moves = 0
        moved = True

        def trial_eval(new_routes: List[List[int]]) -> Optional[float]:
            cleaned = [r for r in new_routes if r]
            if len(cleaned) > K:
                return None
            return self.score(cleaned)[0]

        while moved and moves < self.max_moves:
            moved = False
            moves += 1

            # 1) 2-opt intra-route
            for ri, r in enumerate(routes):
                if len(r) < 3:
                    continue
                for i in range(len(r) - 1):
                    for j in range(i + 1, len(r)):
                        cand = r[:i] + list(reversed(r[i:j + 1])) + r[j + 1:]
                        trial = [list(x) for x in routes]
                        trial[ri] = cand
                        sc = trial_eval(trial)
                        if sc is not None and sc + EPS < best_score:
                            routes = [x for x in trial if x]
                            best_score = sc
                            moved = True
                            break
                    if moved:
                        break
                if moved:
                    break
            if moved:
                continue

            # 2) relocate (to another route or to a new route)
            for a in range(len(routes)):
                ra = routes[a]
                for i in range(len(ra)):
                    t = ra[i]
                    rem = ra[:i] + ra[i + 1:]
                    # 2a) insert into another route
                    for b in range(len(routes)):
                        if b == a:
                            continue
                        rb = routes[b]
                        if self.seq_load(rb) + self.dem[t] > cap + EPS:
                            continue
                        for pos in range(len(rb) + 1):
                            trial = [list(x) for x in routes]
                            trial[a] = rem
                            trial[b] = rb[:pos] + [t] + rb[pos:]
                            sc = trial_eval(trial)
                            if sc is not None and sc + EPS < best_score:
                                routes = [x for x in trial if x]
                                best_score = sc
                                moved = True
                                break
                        if moved:
                            break
                    if moved:
                        break
                    # 2b) extract the task to a brand new route (if a slot is free)
                    if len(routes) < K and len(ra) > 1:
                        trial = [list(x) for x in routes]
                        trial[a] = rem
                        trial.append([t])
                        sc = trial_eval(trial)
                        if sc is not None and sc + EPS < best_score:
                            routes = [x for x in trial if x]
                            best_score = sc
                            moved = True
                            break
                if moved:
                    break
            if moved:
                continue

            # 3) swap (exchange one task between two routes)
            for a in range(len(routes)):
                for b in range(a + 1, len(routes)):
                    ra, rb = routes[a], routes[b]
                    load_a, load_b = self.seq_load(ra), self.seq_load(rb)
                    for i, ta in enumerate(ra):
                        for j, tb in enumerate(rb):
                            if (load_a - self.dem[ta] + self.dem[tb] > cap + EPS or
                                    load_b - self.dem[tb] + self.dem[ta] > cap + EPS):
                                continue
                            na = ra[:i] + [tb] + ra[i + 1:]
                            nb = rb[:j] + [ta] + rb[j + 1:]
                            trial = [list(x) for x in routes]
                            trial[a], trial[b] = na, nb
                            sc = trial_eval(trial)
                            if sc is not None and sc + EPS < best_score:
                                routes = [x for x in trial if x]
                                best_score = sc
                                moved = True
                                break
                        if moved:
                            break
                    if moved:
                        break
                if moved:
                    break
            if moved:
                continue

            # 4) 2-opt* (exchange tails between two routes)
            for a in range(len(routes)):
                for b in range(a + 1, len(routes)):
                    ra, rb = routes[a], routes[b]
                    for i in range(len(ra) + 1):
                        for j in range(len(rb) + 1):
                            na = ra[:i] + rb[j:]
                            nb = rb[:j] + ra[i:]
                            if self.seq_load(na) > cap + EPS or self.seq_load(nb) > cap + EPS:
                                continue
                            trial = [list(x) for x in routes]
                            trial[a], trial[b] = na, nb
                            sc = trial_eval(trial)
                            if sc is not None and sc + EPS < best_score:
                                routes = [x for x in trial if x]
                                best_score = sc
                                moved = True
                                break
                        if moved:
                            break
                    if moved:
                        break
                if moved:
                    break
        return routes


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def optimize_warehouse_routes(grid: GridMap, depot: Cell,
                              tasks: Sequence[Task],
                              fleet: Optional[FleetConfig] = None,
                              costs: Optional[CostParams] = None,
                              max_moves: int = 400) -> Solution:
    """Optimise AGV picking routes for a warehouse grid.

    See the module docstring for the model, constraints and objective.
    """
    fleet = fleet or FleetConfig()
    costs = costs or CostParams()
    if fleet.vehicles < 1:
        raise RoutingError("La flota debe tener al menos un AGV")
    if fleet.capacity <= 0 or fleet.speed <= 0:
        raise RoutingError("Capacidad y velocidad de la flota deben ser positivas")
    if not grid.is_free(depot):
        raise RoutingError("El depósito debe estar en una celda libre")
    if costs.cell_size_m <= 0:
        raise RoutingError("El tamaño de celda debe ser positivo")

    if not tasks:
        return Solution(True, "Sin pedidos que optimizar")

    # Classify tasks: reachable and fitting in one AGV?
    dist_maps: Dict[Cell, Dict[Cell, int]] = {depot: bfs_distance_map(grid, depot)}
    unassigned: List[Task] = []
    eligible: List[Task] = []
    for t in tasks:
        if not grid.is_free(t.cell):
            unassigned.append(t)
            continue
        dm = dist_maps.get(t.cell)
        if dm is None:
            dm = bfs_distance_map(grid, t.cell)
            dist_maps[t.cell] = dm
        if depot not in dm:
            unassigned.append(t)
            continue
        if t.demand > fleet.capacity + EPS:
            unassigned.append(t)
            continue
        eligible.append(t)

    if not eligible:
        return Solution(False, "Ningún pedido es asignable: revisa ubicaciones y capacidades",
                        unassigned=list(unassigned))

    total_demand = sum(t.demand for t in eligible)
    if total_demand > fleet.vehicles * fleet.capacity + EPS:
        return Solution(
            False,
            f"Capacidad insuficiente: demanda total {total_demand:.0f} kg > "
            f"capacidad de la flota {fleet.vehicles * fleet.capacity:.0f} kg "
            f"({fleet.vehicles} AGVs × {fleet.capacity:.0f} kg)",
            unassigned=list(unassigned) + eligible,
        )

    # Build distance matrix in metres: node 0 = depot, 1..n = eligible tasks
    n = len(eligible)
    d: List[List[float]] = [[0.0] * (n + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        cell_i = depot if i == 0 else eligible[i - 1].cell
        dm = dist_maps[cell_i]
        for j in range(n + 1):
            cell_j = depot if j == 0 else eligible[j - 1].cell
            d[i][j] = dm[cell_j] * costs.cell_size_m

    demands = [0.0] + [t.demand for t in eligible]
    services = [0.0] + [t.service_s for t in eligible]

    solver = _Solver(d, demands, services, fleet, costs, max_moves=max_moves)
    routes = solver.initial_routes(n)
    if routes is None:
        need = _estimate_vehicles_ffd(demands[1:], fleet.capacity)
        return Solution(
            False,
            f"La flota de {fleet.vehicles} AGV(s) no es suficiente por capacidad: "
            f"se estiman necesarios al menos {need} AGV(s)",
            unassigned=list(unassigned) + eligible,
        )

    routes = solver.improve(routes)
    total_score, stats = solver.score(routes)

    out_routes: List[Route] = []
    durations_min: List[float] = []
    for idx, (seq, (dist_m, dur_s, load, cost)) in enumerate(zip(routes, stats), start=1):
        out_routes.append(Route(
            vehicle=idx,
            tasks=[eligible[i - 1] for i in seq],
            distance_m=dist_m,
            duration_s=dur_s,
            load=load,
            cost=cost,
        ))
        durations_min.append(dur_s / 60.0)

    makespan = max(durations_min) if durations_min else 0.0
    mean_dur = (sum(durations_min) / len(durations_min)) if durations_min else 0.0
    imbalance = (makespan - mean_dur) if durations_min else 0.0

    # Línea base sin agrupar: cada pedido asignable en su propia ruta individual
    # (sin límite de flota), con ida y vuelta al depósito.
    baseline_cost = 0.0
    for i in range(1, n + 1):
        round_trip_m = d[0][i] + d[i][0]
        duration_s = round_trip_m / fleet.speed + services[i]
        baseline_cost += (round_trip_m * costs.cost_per_meter
                          + duration_s / 3600.0 * costs.cost_per_hour
                          + fleet.fixed_cost)
    total_cost = sum(r.cost for r in out_routes)
    saving_pct = ((baseline_cost - total_cost) / baseline_cost * 100.0
                  if baseline_cost > 0 else 0.0)

    if unassigned:
        msg = f"Optimizado con {len(out_routes)} AGV(s); {len(unassigned)} pedido(s) sin asignar"
    else:
        msg = f"Rutas optimizadas con {len(out_routes)} AGV(s)"
    return Solution(
        True, msg, routes=out_routes, unassigned=unassigned,
        total_cost=total_cost,
        total_distance_m=sum(r.distance_m for r in out_routes),
        total_duration_min=sum(durations_min),
        makespan_min=makespan,
        imbalance_min=imbalance,
        score=total_score,
        baseline_cost=baseline_cost,
        saving_pct=saving_pct,
    )


def _estimate_vehicles_ffd(demands: Sequence[float], capacity: float) -> int:
    """First-fit decreasing estimate used only to enrich the error message."""
    if capacity <= 0 or not demands:
        return 0
    bins: List[float] = []
    for d in sorted(demands, reverse=True):
        for i, load in enumerate(bins):
            if load + d <= capacity + EPS:
                bins[i] += d
                break
        else:
            bins.append(d)
    return max(len(bins), 1)
