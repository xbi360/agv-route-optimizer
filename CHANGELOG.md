# Changelog

## [1.5.0] — 2026-12-18

### Añadido
- **Interacción directa en el mapa:** nueva herramienta **Mover** (activa por defecto) para
  arrastrar paradas y depósito a celdas libres con marcador fantasma; si la celda no es válida
  vuelven a su posición original. Selección bidireccional mapa ↔ tabla: al pasar el ratón o
  hacer clic en una fila se resalta el pedido en el mapa con un halo, y al hacer clic en un
  marcador se resalta y desplaza su fila en la tabla.
- **Deshacer / rehacer:** historial de hasta 50 instantáneas del almacén editable (muros,
  depósito, pedidos y `nextTaskId`) con `Ctrl+Z`, `Ctrl+Y` / `Ctrl+Shift+Z` y botones en la
  cabecera de «Editor del mapa»; los trazos de muro se apilan al terminar el trazo y la
  edición de tabla al confirmar el campo.
- **Estado «Cambios sin aplicar»:** al modificar mapa, pedidos, flota o costes con una solución
  existente, las rutas se atenúan, la simulación se detiene y aparece un aviso con botón
  «Optimizar»; si los cambios se revierten (o se deshacen), la solución vuelve a quedar
  vigente.
- **Toasts breves** en la esquina inferior derecha para confirmaciones («Rutas optimizadas»,
  «Pedido eliminado», «Mapa actualizado»…) y errores de infactibilidad.
- **KPI «Ahorro vs. sin agrupar»:** línea base operativa con una ruta individual por pedido
  (sin límite de flota). `optimize_warehouse_routes` expone `baseline_cost` y `saving_pct` en
  `Solution`, y `optimizeWarehouseRoutes` expone `baselineCost` y `savingPct`.

### Cambiado
- Tests Python y Node ampliados con la línea base, el ahorro y la paridad del escenario por
  defecto (49,49 € sin agrupar y 75,86 % de ahorro); el caso de ejemplo imprime el ahorro.
- Versión 1.5.0 y caché del service worker actualizada (`agv-route-optimizer-v2`).

## [1.4.0] — 2026-12-18

### Cambiado
- **Iconografía profesional:** fuera emojis; todos los iconos de la interfaz son SVG de
  [Lucide](https://lucide.dev) incrustados (sin CDN, funciona offline): botones, herramientas
  del mapa, simulación, papelera de pedidos y marca de parada completada dibujada en canvas.
- **Interfaz simplificada:** eliminados leyendas, notas explicativas, subtítulos y pie de
  página residuales; panel reorganizado con acciones principales arriba y secciones
  plegables («Flota y costes», «Editor del mapa»); tarjetas de ruta sin chips duplicados.
- Mapa ampliado a 800 px lógicos y estados de simulación en texto limpio.

## [1.3.0] — 2026-12-18

### Cambiado
- **Interfaz rediseñada para mayor visibilidad y jerarquía visual:** cabecera con logotipo y
  subtítulo, tipografía y controles más grandes, mayor contraste, tarjetas KPI con acentos de
  color, botón principal «Optimizar rutas» destacado, mapa más grande, marcadores de AGV más
  visibles, barra de simulación reforzada, estados en vivo resaltados y tabla de pedidos con
  cabecera fija y hover.

## [1.2.0] — 2026-12-18

### Añadido
- **Simulación en tiempo real de los AGVs en el mapa:** movimiento continuo de cada AGV por su
  ruta (velocidad ×1 real, ×2, ×5, ×10, ×30 y ×60), paradas de servicio con cuenta atrás,
  marcas ✓ en paradas completadas, retorno al depósito, cronómetro, línea de tiempo
  interactiva, controles ▶/⏸/↺ y estado en vivo por AGV en las tarjetas de ruta. La
  simulación arranca automáticamente al optimizar.

## [1.1.0] — 2026-12-18

### Cambiado
- Proyecto renombrado a **AGV Route Optimizer** (`agv-route-optimizer`, paquete Python
  `agv_route_optimizer`) para reflejar mejor su propósito: optimización operativa de rutas de
  almacén con AGVs.

### Añadido
- **Mapa más claro:** leyenda explicativa de los marcadores `P1, P2…` (pedidos) y *tooltip* al
  pasar el ratón por depósito, pedidos, paradas y estanterías con peso, tiempo de servicio,
  asignación (AGV y nº de parada) y llegada estimada.

## [1.0.0] — 2026-12-18

### Añadido
- **Optimizador operativo de rutas de almacén con AGVs** (`agv_route_optimizer/routing.py`):
  - modelo de pedidos (ubicación, peso, tiempo de servicio), flota limitada (nº de AGVs, capacidad, velocidad, coste fijo) y parámetros de coste/equilibrio;
  - distancias exactas sobre la rejilla del almacén mediante BFS/A*;
  - solución inicial por ahorros de Clarke-Wright con capacidad;
  - búsqueda local determinista: 2-opt, relocate, relocate a nueva ruta, swap y 2-opt*;
  - KPIs: coste total, distancia, tiempo total, tiempo de ciclo (makespan), desequilibrio, AGVs usados y carga media;
  - detección de infactibilidades y pedidos sin asignar.
- **Aplicación web** (`docs/index.html`, sin dependencias):
  - editor de mapa del almacén (muros, depósito, paradas), tamaños y plantillas;
  - tablas editables de pedidos y generador de pedidos;
  - configuración de flota y costes;
  - rutas por AGV sobre el mapa con secuencia de paradas y llegada estimada;
  - exportación/importación de escena JSON, exportación de rutas CSV y PNG;
  - autoguardado local y PWA offline (manifest + service worker).
- Ejemplo ejecutable `examples/optimize_warehouse_demo.py` que imprime KPIs y genera `docs/route_optimization_demo.png`.
- Tests: `tests/test_routing.py` y `tests/web_core.test.js` (paridad Python/JavaScript).
- Empaquetado (`pyproject.toml`) y flujo de integración continua (`.github/workflows/ci.yml`).

### Eliminado
- Enfoque de "laboratorio de algoritmos" (demos y comparativas de A*/RRT) para centrar el producto en la optimización operativa de rutas.
