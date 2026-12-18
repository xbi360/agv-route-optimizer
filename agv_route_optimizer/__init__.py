# -*- coding: utf-8 -*-
"""AGV Route Optimizer: optimización operativa de rutas de almacén con AGVs.

El paquete expone:
* ``agv_route_optimizer.grid``    - rejilla del almacén y búsqueda de caminos (A*, BFS, Dijkstra).
* ``agv_route_optimizer.routing`` - modelo de pedidos/flota y optimizador de rutas.
"""

from .grid import (GridMap, SearchResult, astar, bfs, dijkstra, path_cost)
from .routing import (CostParams, FleetConfig, Route, RoutingError, Solution, Task,
                      bfs_distance_map, optimize_warehouse_routes)

__all__ = [
    "GridMap", "SearchResult", "astar", "bfs", "dijkstra", "path_cost",
    "Task", "FleetConfig", "CostParams", "Route", "Solution", "RoutingError",
    "bfs_distance_map", "optimize_warehouse_routes",
]
__version__ = "1.5.0"
