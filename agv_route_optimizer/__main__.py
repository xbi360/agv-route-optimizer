# -*- coding: utf-8 -*-
"""CLI auxiliar de rejilla: resuelve un mapa ASCII con A*, Dijkstra o BFS.

    python -m agv_route_optimizer examples/almacen.txt [--algorithm astar] [--diagonal]

Para el optimizador operativo de rutas de almacén usa la aplicación web
(docs/index.html) o la API ``agv_route_optimizer.optimize_warehouse_routes``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .grid import GridMap, astar, bfs, dijkstra


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Resuelve un mapa de rejilla ASCII con BFS, Dijkstra o A*.")
    parser.add_argument("map", help="ruta a un .txt ('#' muro, '.' libre, 'S' inicio, 'G' meta)")
    parser.add_argument("-a", "--algorithm", choices=["astar", "dijkstra", "bfs"], default="astar")
    parser.add_argument("--diagonal", action="store_true", help="permitir movimiento en 8 direcciones")
    parser.add_argument("--weight", type=float, default=1.0,
                        help="peso de la heurística de A* (1.0 = óptimo)")
    args = parser.parse_args()

    grid = GridMap.parse(Path(args.map).read_text(encoding="utf-8"))
    if args.algorithm == "astar":
        result = astar(grid, diagonal=args.diagonal, weight=args.weight)
    elif args.algorithm == "dijkstra":
        result = dijkstra(grid, diagonal=args.diagonal)
    else:
        result = bfs(grid, diagonal=args.diagonal)

    moves = "8-way" if args.diagonal else "4-way"
    if not result.found:
        print(f"[{args.algorithm}] sin ruta ({result.expanded} nodos explorados, {moves})")
    else:
        print(f"[{args.algorithm}] ruta encontrada: coste={result.cost:.2f} "
              f"pasos={len(result.path) - 1} explorados={result.expanded} ({moves})")
        print(grid.to_ascii(result.path))


if __name__ == "__main__":
    main()
