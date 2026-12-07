import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { solveRestarts } from './solver.mjs';
const dealsPath = process.env.DEALS || fileURLToPath(new URL('./deals.json', import.meta.url));
const deals = JSON.parse(fs.readFileSync(dealsPath,'utf8'));
const seed = Number(process.argv[2] || 1);
const r = solveRestarts(deals[seed], { timeLimit: Number(process.argv[3] || 2), maxNodes: 300000, maxStates: 250000, autoplay: true });
fs.writeFileSync(fileURLToPath(new URL(`./line_${seed}.json`, import.meta.url)), JSON.stringify(r.line));
console.log(seed, r.status, r.line.length, r.nodes, r.elapsed);
