import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { solveRestarts, applyMove, isWin } from './solver.mjs';

const dealsPath = process.env.DEALS || fileURLToPath(new URL('./deals.json', import.meta.url));
const deals = JSON.parse(fs.readFileSync(dealsPath, 'utf8'));
const seeds = process.argv[2] ? process.argv[2].split(',').flatMap((part) => { const [a,b] = part.split('-').map(Number); return b ? Array.from({length:b-a+1},(_,i)=>a+i) : [a]; }) : Array.from({ length: 30 }, (_, i) => i + 1);
const budget = Number(process.argv[3] || 2.0);
const maxNodes = Number(process.argv[4] || 250000);
const rows = [];
for (const seed of seeds) {
  const st = deals[seed];
  const t0 = performance.now();
  const r = solveRestarts(st, { timeLimit: budget, maxNodes, maxStates: 250000, autoplay: true });
  const elapsed = (performance.now() - t0) / 1000;
  let valid = null;
  if (r.status === 'solved') {
    let cur = st;
    valid = true;
    for (const mv of r.line) {
      try { cur = applyMove(cur, mv); } catch { valid = false; break; }
    }
    valid = valid && isWin(cur);
  }
  rows.push({ seed, status: r.status, moves: r.line.length, nodes: r.nodes, elapsed, valid });
  console.log(`${String(seed).padStart(4)} ${r.status.padEnd(8)} moves=${String(r.line.length).padEnd(4)} nodes=${String(r.nodes).padEnd(7)} ${elapsed.toFixed(2)}s valid=${valid}`);
}
const solved = rows.filter((r) => r.status === 'solved');
const times = rows.map((r) => r.elapsed).sort((a, b) => a - b);
console.log(`\nsolved ${solved.length}/${rows.length}  valid ${solved.filter((r) => r.valid).length}/${solved.length}  median ${times[Math.floor(times.length/2)].toFixed(2)}s  p90 ${times[Math.floor(times.length*0.9)].toFixed(2)}s`);
