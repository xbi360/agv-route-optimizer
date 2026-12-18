# -*- coding: utf-8 -*-
"""Caso de ejemplo: optimización operativa de rutas de AGVs en un almacén.

Ejecuta:
    python examples/optimize_warehouse_demo.py

* Resuelve un escenario de almacén 25 x 15 con 10 pedidos y 2 AGVs.
* Imprime los KPIs y las rutas por AGV.
* Genera la imagen docs/route_optimization_demo.png para el README.
"""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agv_route_optimizer.grid import Cell, GridMap
from agv_route_optimizer.routing import (CostParams, FleetConfig, Task,
                                  optimize_warehouse_routes)

COLS, ROWS = 25, 15
TASK_SPOTS = [(1, 6), (2, 11), (1, 16), (5, 6), (5, 16),
              (8, 11), (8, 21), (11, 6), (11, 16), (13, 21)]
DEMANDS = [12, 8, 15, 10, 18, 7, 14, 9, 11, 13]
SERVICES = [30, 20, 45, 25, 40, 20, 35, 25, 30, 35]


def build_warehouse() -> GridMap:
    rows: List[List[str]] = []
    for r in range(ROWS):
        row: List[str] = []
        for c in range(COLS):
            border = r in (0, ROWS - 1) or c in (0, COLS - 1)
            shelf_row = 3 <= r <= ROWS - 3 and ((r - 3) % 3) in (0, 1)
            aisle = (c % 5) == 1
            wall = border or (shelf_row and not aisle)
            row.append("#" if wall else ".")
        rows.append(row)
    rows[1][1] = "S"
    rows[13][23] = "G"
    text = "\n".join("".join(r) for r in rows)
    return GridMap.parse(text)


def build_tasks() -> List[Task]:
    return [Task(id=f"P{i + 1}", name=f"Pedido {i + 1}", cell=spot,
                 demand=DEMANDS[i], service_s=SERVICES[i])
            for i, spot in enumerate(TASK_SPOTS)]


def shortest_path_cells(grid: GridMap, start: Cell, goal: Cell) -> List[Cell]:
    """Camino ortogonal más corto entre dos celdas libres (BFS)."""
    prev: Dict[Cell, Cell] = {start: start}
    q: deque[Cell] = deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for nxt, _cost in grid.neighbors(cur, diagonal=False):
            if nxt not in prev:
                prev[nxt] = cur
                q.append(nxt)
    path: List[Cell] = []
    cur2 = goal
    while cur2 != start:
        path.append(cur2)
        cur2 = prev.get(cur2, start)
    path.append(start)
    path.reverse()
    return path


def main() -> None:
    grid = build_warehouse()
    tasks = build_tasks()
    fleet = FleetConfig(vehicles=2, capacity=70.0, speed=1.2, fixed_cost=4.0)
    costs = CostParams(cell_size_m=1.0, cost_per_meter=0.02,
                       cost_per_hour=15.0, balance_weight=0.5)
    sol = optimize_warehouse_routes(grid, grid.start, tasks, fleet, costs)

    print(sol.message)
    print(f"  Coste total:        {sol.total_cost:7.2f} EUR")
    print(f"  Ahorro:             {sol.saving_pct:7.1f} %  (sin agrupar: {sol.baseline_cost:.2f} EUR)")
    print(f"  Distancia total:    {sol.total_distance_m:7.1f} m")
    print(f"  Tiempo total:       {sol.total_duration_min:7.2f} min")
    print(f"  Tiempo de ciclo:    {sol.makespan_min:7.2f} min")
    print(f"  Desequilibrio:      {sol.imbalance_min:7.2f} min")
    print(f"  AGVs usados:        {len(sol.routes)} / {fleet.vehicles}")
    for route in sol.routes:
        seq = " -> ".join(t.name for t in route.tasks)
        print(f"\n  AGV {route.vehicle}: {route.load:.0f}/{fleet.capacity:.0f} kg | "
              f"{route.distance_m:.1f} m | {route.duration_s / 60:.2f} min | "
              f"{route.cost:.2f} EUR")
        print(f"    {seq}")

    # ------------------------- gráfico para el README -------------------------
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, Rectangle

    colors = ["#1c8fa6", "#f08c00", "#7048e8", "#2b8a3e", "#d6336c"]
    fig, ax = plt.subplots(figsize=(11.2, 6.6))
    for r, c in grid.walls:
        ax.add_patch(Rectangle((c, r), 1, 1, facecolor="#1f2d3d", edgecolor="none", zorder=1))
    # marco del mapa
    ax.add_patch(Rectangle((0, 0), grid.width, grid.height, facecolor="none",
                           edgecolor="#1f2d3d", linewidth=1.5, zorder=2))

    depot = grid.start
    for idx, route in enumerate(sol.routes):
        col = colors[idx % len(colors)]
        cells: List[Cell] = [depot] + [t.cell for t in route.tasks] + [depot]
        xs: List[float] = []
        ys: List[float] = []
        for a, b in zip(cells, cells[1:]):
            leg = shortest_path_cells(grid, a, b)
            for cell in leg:
                x, y = cell[1] + 0.5, cell[0] + 0.5
                if xs and abs(xs[-1] - x) < 1e-9 and abs(ys[-1] - y) < 1e-9:
                    continue
                xs.append(x)
                ys.append(y)
        ax.plot(xs, ys, color=col, linewidth=3.4, solid_capstyle="round",
                solid_joinstyle="round", zorder=4, alpha=0.95)
        for k, t in enumerate(route.tasks):
            ax.plot(t.cell[1] + 0.5, t.cell[0] + 0.5, marker="o", markersize=14.5,
                    color=col, markeredgecolor="white", markeredgewidth=1.8, zorder=5)
            ax.text(t.cell[1] + 0.5, t.cell[0] + 0.5, str(k + 1), color="white",
                    fontsize=8.8, fontweight="bold", ha="center", va="center", zorder=6)

    # depósito
    ax.add_patch(Rectangle((depot[1] + 0.5 - 0.42, depot[0] + 0.5 - 0.42), 0.84, 0.84,
                           facecolor="#14324f", edgecolor="white", linewidth=1.6,
                           zorder=7, joinstyle="round"))
    ax.text(depot[1] + 0.5, depot[0] + 0.5, "D", color="white", fontsize=11,
            fontweight="bold", ha="center", va="center", zorder=8)

    ax.set_xlim(0, grid.width)
    ax.set_ylim(grid.height, 0)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(
        f"Optimización de rutas de almacén con AGVs — {len(sol.routes)} AGVs · "
        f"coste {sol.total_cost:.2f} € · ciclo {sol.makespan_min:.2f} min · "
        f"{sol.total_distance_m:.0f} m recorridos",
        fontsize=13, fontweight="bold", color="#14324f", pad=12)

    legend = [
        Line2D([0], [0], marker="s", color="w", markerfacecolor="#14324f", markersize=11, label="Depósito (D)"),
    ]
    for idx, route in enumerate(sol.routes):
        legend.append(Patch(facecolor=colors[idx % len(colors)],
                            label=f"Ruta AGV {route.vehicle} ({route.load:.0f} kg, "
                                  f"{route.distance_m:.0f} m, {route.duration_s / 60:.1f} min)"))
    legend.append(Patch(facecolor="#1f2d3d", label="Estanterías"))
    ax.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, -0.01),
              ncol=4, frameon=False, fontsize=9.2)

    out = ROOT / "docs" / "route_optimization_demo.png"
    fig.savefig(out, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"\nImagen guardada en {out}")


if __name__ == "__main__":
    main()
