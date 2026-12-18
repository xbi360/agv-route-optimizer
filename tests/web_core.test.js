/*
 * Tests del núcleo JavaScript de la aplicación web (docs/index.html).
 * Uso:  node tests/web_core.test.js
 * Ejecuta el script embebido en docs/index.html (sin DOM) y comprueba que el
 * optimizador JS produce los mismos resultados que el núcleo Python.
 */
const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.join(__dirname, '..', 'docs', 'index.html'), 'utf8');
const match = html.match(/<script>([\s\S]*?)<\/script>/);
if (!match) { console.error('No <script> block found in docs/index.html'); process.exit(1); }

const tests = `
function assert(cond, msg){ if(!cond) throw new Error('FAIL: ' + msg); }
function approx(a, b, msg, tol){ tol = tol || 1e-6; if(Math.abs(a - b) > tol) throw new Error('FAIL approx: ' + msg + ' (' + a + ' != ' + b + ')'); }

function openGrid(cols, rows, depotCol){
  const g = {cols, rows, walls: new Uint8Array(cols * rows)};
  for(let c = 0; c < cols; c++){ g.walls[c] = 1; g.walls[(rows-1)*cols + c] = 1; }
  for(let r = 0; r < rows; r++){ g.walls[r*cols] = 1; g.walls[r*cols + cols - 1] = 1; }
  return {grid: g, depot: {r: 1, c: depotCol || 1}};
}
function mkTasks(cols, demand, service){
  return cols.map((c, i) => ({id: 'P' + (i+1), name: 'Pedido ' + (i+1), r: 1, c, demand, service}));
}
const C_BASE = {cellSize: 1, costPerMeter: 1, costPerHour: 0, balanceWeight: 0};

// 1) ruta única en fila
{
  const {grid, depot} = openGrid(21, 6, 1);
  const tasks = mkTasks([5, 9, 13, 17], 10, 60);
  const sol = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 1, capacity: 100, speed: 1, fixedCost: 0}, C_BASE);
  assert(sol.feasible && sol.routes.length === 1, 'single route');
  const r = sol.routes[0];
  assert(r.tasks.map(t => t.id).join(',') === 'P1,P2,P3,P4', 'order');
  approx(r.distance_m, 32, 'distance');
  approx(r.duration_s, 272, 'duration');
  approx(r.load, 40, 'load');
  approx(r.cost, 32, 'cost');
  approx(sol.makespanMin, 272/60, 'makespan');
  approx(sol.score, 32, 'score');
  // Línea base sin agrupar: rutas individuales ida+vuelta (8+16+24+32 = 80 m)
  approx(sol.baselineCost, 80, 'baseline');
  approx(sol.savingPct, 60, 'saving pct');
}

// 2) capacidad: un pedido por ruta
{
  const {grid, depot} = openGrid(21, 6, 1);
  const tasks = mkTasks([5, 9, 13, 17], 6, 0);
  const sol = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 4, capacity: 10, speed: 1, fixedCost: 0}, C_BASE);
  assert(sol.feasible && sol.routes.length === 4, '4 routes');
  for(const r of sol.routes){ assert(r.tasks.length === 1 && r.load <= 10, 'one task each'); }
  approx(sol.baselineCost, sol.totalCost, 'baseline equals total when ungrouped');
  approx(sol.savingPct, 0, 'zero saving when ungrouped');
}

// 3) bin packing: flota insuficiente pese a capacidad total
{
  const {grid, depot} = openGrid(21, 6, 1);
  const tasks = mkTasks([5, 9, 13], 6, 0);
  const sol = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 2, capacity: 10, speed: 1, fixedCost: 0}, C_BASE);
  assert(!sol.feasible, 'infeasible');
  assert(sol.message.includes('no es suficiente') && sol.message.includes('3'), 'message: ' + sol.message);
}

// 4) demanda total > capacidad de flota
{
  const {grid, depot} = openGrid(21, 6, 1);
  const tasks = mkTasks([5, 9, 13, 17], 6, 0);
  const sol = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 2, capacity: 10, speed: 1, fixedCost: 0}, C_BASE);
  assert(!sol.feasible && sol.message.includes('Capacidad insuficiente'), 'total demand');
  assert(sol.unassigned.length === 4, 'all unassigned');
  assert(sol.baselineCost === 0 && sol.savingPct === 0, 'no baseline/saving when infeasible');
}

// 5) equilibrio: reparte entre los AGVs disponibles
{
  const {grid, depot} = openGrid(21, 6, 10);
  const tasks = [
    {id: 'A', name: 'Izquierda', r: 1, c: 3, demand: 5, service: 0},
    {id: 'B', name: 'Derecha', r: 1, c: 17, demand: 5, service: 0}
  ];
  const costs = {cellSize: 1, costPerMeter: 1, costPerHour: 0, balanceWeight: 1};
  const sol2 = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 2, capacity: 10, speed: 1, fixedCost: 0}, costs);
  assert(sol2.feasible && sol2.routes.length === 2, 'two routes');
  approx(sol2.makespanMin, 14/60, 'makespan 2 routes');
  const sol1 = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 1, capacity: 10, speed: 1, fixedCost: 0}, costs);
  assert(sol1.feasible && sol1.routes.length === 1, 'one route');
  approx(sol1.totalDistance, 28, 'single distance');
  assert(sol1.score > sol2.score, 'balance improves score');
}

// 6) coste fijo: evita vehículos innecesarios
{
  const {grid, depot} = openGrid(21, 6, 1);
  const tasks = mkTasks([5, 9], 5, 0);
  const sol = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 3, capacity: 50, speed: 1, fixedCost: 10},
    {cellSize: 1, costPerMeter: 1, costPerHour: 0, balanceWeight: 0});
  assert(sol.feasible && sol.routes.length === 1, 'one route');
  approx(sol.totalCost, sol.totalDistance + 10, 'fixed cost');
  // Línea base: dos rutas individuales (8 m + fijo 10) + (16 m + fijo 10) = 44
  approx(sol.baselineCost, 44, 'baseline with fixed cost');
  approx(sol.savingPct, (44 - 26) / 44 * 100, 'saving with fixed cost');
}

// 7) pedidos sin asignar
{
  const {grid, depot} = openGrid(21, 6, 1);
  const tasks = mkTasks([5, 9], 10, 0);
  tasks.push({id: 'W', name: 'En estantería', r: 0, c: 0, demand: 5, service: 0});
  tasks.push({id: 'H', name: 'Demasiado pesado', r: 1, c: 13, demand: 500, service: 0});
  const sol = optimizeWarehouseRoutes(grid, depot, tasks,
    {vehicles: 2, capacity: 50, speed: 1, fixedCost: 0}, C_BASE);
  assert(sol.feasible, 'feasible');
  assert(sol.unassigned.map(t => t.id).sort().join(',') === 'H,W', 'unassigned');
  assert(sol.routes.flatMap(r => r.tasks.map(t => t.id)).sort().join(',') === 'P1,P2', 'served');
  assert(sol.message.includes('2 pedido(s) sin asignar'), 'message');
}

// 8) escenario por defecto 25x15: paridad con Python (coste 11.95 EUR, 114 m, ciclo 3.44 min)
{
  const grid = emptyGrid(25, 15); fillWarehouse(grid);
  const depot = {r: 1, c: 1};
  const spots = [[1,6],[2,11],[1,16],[5,6],[5,16],[8,11],[8,21],[11,6],[11,16],[13,21]];
  const demands = [12, 8, 15, 10, 18, 7, 14, 9, 11, 13];
  const services = [30, 20, 45, 25, 40, 20, 35, 25, 30, 35];
  const tasks = spots.map((s, i) => ({id: 'P' + (i+1), name: 'Pedido ' + (i+1), r: s[0], c: s[1], demand: demands[i], service: services[i]}));
  const fleet = {vehicles: 2, capacity: 70, speed: 1.2, fixedCost: 4};
  const costs = {cellSize: 1, costPerMeter: 0.02, costPerHour: 15, balanceWeight: 0.5};
  const sol = optimizeWarehouseRoutes(grid, depot, tasks, fleet, costs);
  assert(sol.feasible && sol.routes.length === 2 && sol.unassigned.length === 0, 'default feasible');
  assert(sol.routes.flatMap(r => r.tasks.map(t => t.id)).length === 10, '10 tasks');
  for(const r of sol.routes){
    assert(r.load <= 70 + 1e-6, 'capacity respected');
    approx(r.cost, r.distance_m * 0.02 + r.duration_s / 3600 * 15 + 4, 'cost per route');
  }
  approx(sol.totalCost, 11.95, 'parity cost vs Python', 0.01);
  approx(sol.totalDistance, 114.0, 'parity distance vs Python', 0.1);
  approx(sol.makespanMin, 3.44, 'parity makespan vs Python', 0.01);
  approx(sol.score, sol.totalCost + 0.5 * sol.makespanMin, 'score');
  approx(sol.baselineCost, 49.486111, 'parity baseline vs Python', 0.001);
  approx(sol.savingPct, 75.8585, 'parity saving vs Python', 0.01);
  assert(sol.totalCost < sol.baselineCost && sol.savingPct > 0, 'grouping saves cost');
}

// 9) sin pedidos y configuración inválida
{
  const {grid, depot} = openGrid(21, 6, 1);
  const sol = optimizeWarehouseRoutes(grid, depot, [], {vehicles: 4, capacity: 100, speed: 1}, C_BASE);
  assert(sol.feasible && sol.routes.length === 0 && sol.message.includes('Sin pedidos'), 'empty');
  let threw = false;
  try { optimizeWarehouseRoutes(grid, {r: 0, c: 0}, [], {vehicles: 1, capacity: 10, speed: 1}, C_BASE); } catch(e){ threw = true; }
  assert(threw, 'depot on wall must throw');
}
console.log('Web core tests OK');
`;

try {
  new Function(match[1] + '\n' + tests + '\n')();
} catch (err) {
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
}
