# AGV Route Optimizer — Optimización operativa de rutas de almacén con AGVs

Aplicación web + librería Python para resolver un problema real de operaciones logísticas:
**asignar los pedidos de un almacén a una flota limitada de AGVs y construir las rutas óptimas**
que salen y vuelven al depósito respetando la capacidad de cada vehículo, con costes,
tiempos y equilibrio de carga.

![Optimización de rutas de almacén con AGVs](docs/route_optimization_demo.png)

*Escenario de ejemplo (25 × 15, 10 pedidos, 2 AGVs): coste 11,95 €, 114 m recorridos,
tiempo de ciclo 3,44 min. Generado con `examples/optimize_warehouse_demo.py`.*

---

## El problema operativo

### Datos de entrada

| Bloque | Qué se introduce |
|---|---|
| **Almacén** | Mapa de rejilla (estanterías/muros y pasillos) y celda del depósito o base de carga. |
| **Pedidos** | Lista de paradas de picking: nombre, ubicación (fila, columna), peso en kg y tiempo de servicio en segundos. |
| **Flota (limitada)** | Número de AGVs disponibles, capacidad por AGV (kg), velocidad (m/s) y coste fijo por AGV utilizado (€). |
| **Costes y equilibrio** | Coste por metro (€/m), coste por hora de operación (€/h), peso del equilibrio (€/min de ruta crítica) y tamaño de celda (m). |

### Restricciones

- Cada pedido se sirve **exactamente una vez**.
- La carga de cada ruta **no supera la capacidad** del AGV.
- Se usan como máximo los **AGVs disponibles** (una ruta por AGV).
- Todas las rutas **empiezan y terminan en el depósito**.
- Los pedidos inalcanzables o que no caben en un AGV se reportan como **sin asignar**; si la
  demanda total supera la capacidad de la flota, se informa de la infactibilidad.

### Función objetivo

```
score      = Σ coste_ruta + balance_weight × makespan_min

coste_ruta = distancia_m × coste_por_metro
           + (duración_h × coste_por_hora)
           + coste_fijo_AGV

duración_s = distancia_m / velocidad_m_s + Σ tiempo_servicio_s
makespan   = max(duración_min de las rutas usadas)   → ruta crítica
```

Penalizar la duración de la **ruta más larga** (`balance_weight`, €/min) hace que el optimizador
reparta el trabajo entre los AGVs disponibles de forma equilibrada: usar un AGV más reduce el
tiempo de ciclo aunque recorra algún metro extra. Como KPI se informa también el
**desequilibrio** = `makespan − media de duraciones`.

### Línea base y ahorro

Para medir el valor del agrupado se compara con la alternativa **sin agrupar**: cada pedido
asignable se sirve en su propia ruta individual de ida y vuelta al depósito (sin límite de
flota, con los mismos costes, velocidad, tiempo de servicio y coste fijo por AGV).

```
baseline_cost = Σ_pedidos (ida_vuelta_m × coste_por_metro
                           + (ida_vuelta_m / velocidad + servicio_s) / 3600 × coste_por_hora
                           + coste_fijo_AGV)
saving_pct    = (baseline_cost − coste_total) / baseline_cost × 100
```

La solución expone `baseline_cost` y `saving_pct` en Python (`Solution`) y `baselineCost` y
`savingPct` en JavaScript.

### KPIs que devuelve la aplicación

| KPI | Descripción |
|---|---|
| **Coste total (€)** | Suma de costes de las rutas (distancia + tiempo + coste fijo por AGV). |
| **Ahorro vs. sin agrupar (%)** | Reducción del coste frente a servir cada pedido en una ruta individual. |
| **Distancia total (m)** | Metros recorridos por toda la flota. |
| **Tiempo total (min)** | Suma de duraciones de las rutas. |
| **Tiempo de ciclo (min)** | Duración de la ruta más larga (*makespan*). |
| **Desequilibrio (min)** | Diferencia entre la ruta más larga y la media. |
| **AGVs usados** | Vehículos en servicio frente a los disponibles. |
| **Carga media (%)** | Ocupación media de los AGVs usados respecto a su capacidad. |

---

## Aplicación web (sin dependencias)

Archivo único [`docs/index.html`](docs/index.html) (HTML + CSS + JavaScript, sin frameworks ni CDN):

- **Editor del almacén:** herramienta **Mover** (activa por defecto) para arrastrar paradas y
  el depósito a celdas libres con marcador fantasma, además de pintar o borrar
  estanterías/muros, reubicar el depósito y añadir paradas con un clic; tamaños de 17 × 11 a
  47 × 29 y plantillas *Almacén*, *Vacío* y *Aleatorio*.
- **Deshacer / rehacer:** historial de hasta 50 pasos (`Ctrl+Z`, `Ctrl+Y` / `Ctrl+Shift+Z` o
  botones en «Editor del mapa») sobre muros, depósito, pedidos, edición en tabla y mapa.
- **Selección mapa ↔ tabla:** al pasar el ratón o hacer clic en una fila se resalta el pedido
  en el mapa con un halo, y al hacer clic en un marcador del mapa se resalta y desplaza su
  fila en la tabla.
- **Tabla de pedidos editable:** nombre, peso (kg) y tiempo de servicio (s) por pedido, con
  eliminación y generador automático de pedidos.
- **Flota y costes configurables:** AGVs disponibles, capacidad, velocidad, coste fijo,
  €/m, €/h, peso del equilibrio y tamaño de celda.
- **Cambios sin aplicar:** si se edita el mapa, los pedidos o los parámetros con una solución
  ya calculada, las rutas se atenúan, la simulación se detiene y aparece el aviso
  «Cambios sin aplicar» con acceso directo a optimizar; los avisos breves se muestran como
  toasts.
- **Optimización con un clic:** dibuja sobre el mapa las rutas de cada AGV siguiendo los
  pasillos reales, con paradas numeradas, secuencia de pedidos, **llegada estimada a cada
  parada**, carga, distancia, duración y coste por ruta, además de los KPIs y avisos de
  infactibilidad o pedidos sin asignar.
- **Simulación en tiempo real de la flota:** al optimizar, los AGVs empiezan a moverse por sus
  rutas sobre el mapa a velocidad real (×1) o acelerada (×2, ×5, ×10, ×30, ×60). Cada AGV
  recorre su trazado, se detiene el tiempo de servicio de cada parada (marcada con ✓ al
  completarse) y regresa al depósito. Incluye cronómetro `t = mm:ss / mm:ss`, línea de tiempo
  para avanzar o retroceder, botones ▶ Iniciar / ⏸ Pausar / ↺ Reiniciar y estado en vivo por
  AGV («En ruta a Pedido 4 · parada 2/5», «Sirviendo Pedido 4», «Regresando al depósito»,
  «Finalizado»).
- **Persistencia y offline:** autoguardado en `localStorage`; manifiesto PWA y service worker
  para usar la aplicación sin conexión.

### Cómo abrirla

```bash
# opción 1: abrir el archivo directamente
start docs/index.html            # Windows
# xdg-open docs/index.html       # Linux

# opción 2: servidor local (necesario para el service worker / PWA)
python -m http.server 8000 --directory docs
# abre http://localhost:8000
```

Si el repositorio se publica en GitHub, activa **GitHub Pages** en
`Settings → Pages → Deploy from a branch → main / docs` y la aplicación quedará disponible en
`https://xbi360.github.io/agv-route-optimizer/`.

---

## Motor de optimización

El mismo modelo está implementado en **Python** (`agv_route_optimizer/routing.py`) y en **JavaScript**
(`docs/index.html`), con tests que verifican que ambos producen los mismos resultados.

1. **Distancias exactas en el almacén.** Búsqueda en anchura (BFS) sobre la rejilla ortogonal
   desde el depósito y desde cada pedido para construir la matriz de distancias en metros y
   reconstruir después los caminos reales por los pasillos (el módulo `agv_route_optimizer/grid.py`
   incluye además A\* y Dijkstra como utilidades de búsqueda en rejilla).
2. **Solución inicial — ahorros de Clarke-Wright con capacidad.** Se parte de una ruta por
   pedido y se fusionan las rutas más beneficiosas (ahorro en distancia y tiempo + coste fijo
   evitado) mientras la capacidad lo permita; si la flota es limitada se fuerza la fusión hasta
   que el número de rutas sea factible. Si no es posible, se devuelve un mensaje explicando la
   infactibilidad (capacidad total insuficiente o vehículos necesarios estimados por
   *first-fit decreasing*).
3. **Búsqueda local determinista** sobre la función objetivo completa (costes + equilibrio):
   - `2-opt` dentro de cada ruta (elimina cruces),
   - `relocate` de un pedido a otra ruta u **obtener una nueva ruta** si quedan AGVs libres,
   - `swap` de dos pedidos entre rutas,
   - `2-opt*` intercambiando colas entre dos rutas.
   Solo se aceptan movimientos que reducen estrictamente el `score`.
4. **Resultado.** Rutas por AGV con secuencia de paradas, llegada estimada, distancia,
   duración, carga y coste; KPIs agregados; pedidos sin asignar; validación de capacidad y flota.

**Paridad comprobada:** con el escenario de ejemplo (25 × 15, 10 pedidos, 2 AGVs de 70 kg), el
optimizador devuelve en Python y en JavaScript **2 AGVs, 11,95 €, 114 m y 3,44 min de ciclo**,
frente a **49,49 €** de línea base sin agrupar: un **ahorro del 75,86 %**.

---

## Inicio rápido

Requisitos: Python 3.10+ (el núcleo y los tests usan solo la librería estándar; `matplotlib` solo
es necesario para generar la imagen del ejemplo).

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux / macOS
pip install -r requirements.txt

# 1) caso de ejemplo: imprime KPIs y genera docs/route_optimization_demo.png
python examples/optimize_warehouse_demo.py

# 2) tests Python y tests del núcleo JavaScript
python -m unittest discover -v
node tests/web_core.test.js

# 3) instalar el paquete (opcional)
pip install -e .
```

---

## Uso como librería Python

```python
from agv_route_optimizer import (CostParams, FleetConfig, GridMap, Task,
                          optimize_warehouse_routes)

grid = GridMap.parse(open("examples/almacen.txt", encoding="utf-8").read())
depot = grid.start

tasks = [
    Task("P1", "Pedido 1", (1, 6), demand=12, service_s=30),
    Task("P2", "Pedido 2", (5, 16), demand=18, service_s=40),
    Task("P3", "Pedido 3", (8, 11), demand=7, service_s=20),
    # ...
]
fleet = FleetConfig(vehicles=2, capacity=70, speed=1.2, fixed_cost=4.0)
costs = CostParams(cell_size_m=1.0, cost_per_meter=0.02,
                   cost_per_hour=15.0, balance_weight=0.5)

sol = optimize_warehouse_routes(grid, depot, tasks, fleet, costs)

print(sol.message)
print(f"Coste total: {sol.total_cost:.2f} EUR | ahorro: {sol.saving_pct:.1f} % | "
      f"distancia: {sol.total_distance_m:.1f} m | ciclo: {sol.makespan_min:.2f} min")
for route in sol.routes:
    print(f"AGV {route.vehicle}: {route.load:.0f} kg, {route.distance_m:.1f} m, "
          f"{route.duration_s/60:.2f} min -> " + " -> ".join(t.name for t in route.tasks))
```

Salida del ejemplo incluido (`python examples/optimize_warehouse_demo.py`):

```text
Rutas optimizadas con 2 AGV(s)
  Coste total:          11.95 EUR
  Ahorro:                75.9 %  (sin agrupar: 49.49 EUR)
  Distancia total:      114.0 m
  Tiempo total:          6.67 min
  Tiempo de ciclo:       3.44 min
  Desequilibrio:         0.11 min
  AGVs usados:        2 / 2

  AGV 1: 56/70 kg | 64.0 m | 3.22 min | 6.09 EUR
    Pedido 7 -> Pedido 10 -> Pedido 9 -> Pedido 5

  AGV 2: 61/70 kg | 50.0 m | 3.44 min | 5.86 EUR
    Pedido 1 -> Pedido 4 -> Pedido 8 -> Pedido 6 -> Pedido 2 -> Pedido 3
```

---

## Estructura del proyecto

```text
agv-route-optimizer/
├── agv_route_optimizer/
│   ├── __init__.py        # API pública (v1.5.0)
│   ├── __main__.py        # CLI auxiliar de rejilla (python -m agv_route_optimizer)
│   ├── grid.py            # GridMap + BFS / Dijkstra / A*
│   └── routing.py         # Modelo de pedidos, flota y optimizador de rutas AGV
├── docs/
│   ├── index.html          # Aplicación web completa (editor, tablas, optimizador, KPIs)
│   ├── icon.svg            # Icono de la PWA
│   ├── manifest.webmanifest
│   ├── sw.js               # Service worker (offline)
│   └── route_optimization_demo.png
├── examples/
│   ├── optimize_warehouse_demo.py   # Caso de ejemplo + imagen del README
│   └── almacen.txt                  # Mapa ASCII de ejemplo para el CLI de rejilla
├── tests/
│   ├── test_grid.py        # 12 tests del motor de rejilla
│   ├── test_routing.py     # 13 tests del optimizador de rutas
│   └── web_core.test.js    # Tests Node del núcleo JS + paridad con Python
├── .github/workflows/ci.yml
├── CHANGELOG.md
├── pyproject.toml
├── requirements.txt
├── LICENSE
└── README.md
```

---

## Tests y CI

```text
python -m unittest discover -v   →  Ran 25 tests ... OK
node tests/web_core.test.js      →  Web core tests OK
```

- **`tests/test_routing.py`**: ruta única con distancia/duración/coste exactos, capacidad que
  fuerza una parada por ruta, detección de infactibilidad por *bin packing* y por demanda total,
  reparto equilibrado usando la flota disponible, coste fijo que evita AGVs innecesarios,
  pedidos sin asignar, consistencia de KPIs, línea base y ahorro (`baseline_cost`,
  `saving_pct`), escenario por defecto con paridad frente a la web y validación de
  configuración.
- **`tests/web_core.test.js`**: ejecuta el núcleo JavaScript embebido en `docs/index.html` y
  repite los casos anteriores, incluida la **paridad numérica con Python** en el escenario por
  defecto (coste, distancia, ciclo, línea base y ahorro).
- **CI** (`.github/workflows/ci.yml`): tests Python en 3.10 / 3.12 / 3.13, tests Node y
  comprobación de sintaxis del JavaScript.

---

## Limitaciones y próximos pasos

- Flota homogénea (los AGVs comparten capacidad, velocidad y coste fijo); no hay ventanas
  horarias, prioridades de pedidos, recogida y entrega, múltiples depósitos ni congestión
  entre vehículos.
- El optimizador es heurístico (Clarke-Wright + búsqueda local): obtiene soluciones de buena
  calidad y rápidas, sin certificado de optimalidad.
- Mejoras naturales: importación de pedidos desde CSV/ERP, ventanas horarias (VRPTW), flota
  heterogénea, prioridades, picking por lotes y planificación multi-turno.

## Referencias

- Clarke, G. & Wright, J. W. (1964). *Scheduling of vehicles from a central depot to a number of
  delivery points*. Operations Research, 12(4), 568–581.
- Croes, G. A. (1958). *A method for solving traveling-salesman problems* (origen de 2-opt).
  Operations Research, 6(6), 791–812.
- Red Blob Games — *Introduction to the A\* Algorithm*: <https://www.redblobgames.com/pathfinding/a-star/introduction.html>
  (referencia para el motor de búsqueda en rejilla de `agv_route_optimizer/grid.py`).
- `codecrafters-io/build-your-own-x` (filosofía "aprende construyéndolo tú mismo"):
  <https://github.com/codecrafters-io/build-your-own-x>
- Iconografía de la interfaz: [Lucide Icons](https://lucide.dev) (SVG incrustados, licencia ISC).

## Licencia

MIT — consulta [LICENSE](LICENSE).
