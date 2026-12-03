/* Headless adapter for the pinned upstream. No API/model calls or browser UI. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL, fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
import {performance} from 'node:perf_hooks';
import {createHash} from 'node:crypto';

const directory = path.dirname(fileURLToPath(import.meta.url));
const spec = JSON.parse(await fs.readFile(path.join(directory, 'upstream.json'), 'utf8'));
const patches = JSON.parse(await fs.readFile(path.join(directory, 'patches.json'), 'utf8'));
const flags = process.argv.slice(2);
const argument = name => {const i = flags.indexOf(name); return i >= 0 ? flags[i + 1] : null;};

export function seededRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state += 0x6D2B79F5;
    let n = state;
    n = Math.imul(n ^ n >>> 15, n | 1);
    n ^= n + Math.imul(n ^ n >>> 7, n | 61);
    return ((n ^ n >>> 14) >>> 0) / 4294967296;
  };
}

export function validateRequest(request) {
  if (!request || !spec.mechanics_sets.includes(request.set)) throw new Error('Unsupported season: this upstream has combat mechanics for 6/6.5 only; no S19 prediction is permitted.');
  if (!Number.isInteger(request.trials) || request.trials < 1 || request.trials > 2000) throw new Error('trials must be 1..2000');
  if (!Number.isInteger(request.seed) || request.seed < 0 || request.seed > 4294967295) throw new Error('seed must be uint32');
  for (const side of ['own', 'enemy']) {
    const board = request[side];
    if (!Array.isArray(board) || !board.length || board.length > 28) throw new Error('Both boards must contain 1..28 units');
    const occupied = new Set();
    for (const unit of board) {
      if (!unit || typeof unit.apiName !== 'string' || !Number.isInteger(unit.star) || unit.star < 1 || unit.star > 3) throw new Error('Invalid unit or star level');
      if (!Array.isArray(unit.pos) || unit.pos.length !== 2 || !unit.pos.every(Number.isInteger) || unit.pos[0] < 0 || unit.pos[0] > 3 || unit.pos[1] < 0 || unit.pos[1] > 6) throw new Error('Invalid position');
      const key = unit.pos.join(',');
      if (occupied.has(key)) throw new Error('Two units occupy the same hex');
      occupied.add(key);
      if (!Array.isArray(unit.items) || unit.items.length > 3 || !unit.items.every(v => typeof v === 'string' || Number.isInteger(v))) throw new Error('Invalid item list');
    }
  }
  if (request.augments !== undefined && (!Array.isArray(request.augments) || request.augments.length !== 2 || request.augments.some(a => !Array.isArray(a) || a.length > 3 || a.some(v => typeof v !== 'string')))) throw new Error('Invalid augment lists');
  return request;
}

export async function simulate(source, request) {
  validateRequest(request);
  const revision = execFileSync('git', ['-C', source, 'rev-parse', 'HEAD'], {encoding: 'utf8'}).trim();
  if (revision !== spec.commit) throw new Error('Upstream revision differs from the audited commit');
  const modified = execFileSync('git', ['-C', source, 'diff', '--name-only', 'HEAD'], {encoding: 'utf8'}).trim().split(/\r?\n/).filter(Boolean);
  const untracked = execFileSync('git', ['-C', source, 'ls-files', '--others', '--exclude-standard'], {encoding: 'utf8'}).trim();
  if (modified.some(file => !patches.some(patch => patch.path === file)) || untracked) throw new Error('Unexpected source modifications');
  for (const patch of patches) {
    const content = (await fs.readFile(path.join(source, patch.path), 'utf8')).replace(/\r\n/g, '\n');
    if (createHash('sha256').update(content).digest('hex') !== patch.patched_sha256) throw new Error('Source patch mismatch: ' + patch.path + '; run scripts/setup_simulator.py');
  }
  const moduleAt = relative => import(pathToFileURL(path.join(source, 'node_modules', relative)).href);
  const {Window} = await moduleAt('happy-dom/lib/index.js');
  const browser = new Window({url: 'http://localhost'});
  // Separate in-memory browser state; never touch the user's browser profile.
  globalThis.window = browser;
  globalThis.document = browser.document;
  Object.defineProperty(globalThis, 'localStorage', {value: browser.localStorage, configurable: true});
  browser.localStorage.setItem('TFTSIM_set', String(request.set));
  browser.localStorage.setItem('TFTSIM_v', '2');
  const {createServer} = await moduleAt('vite/dist/node/index.js');
  const server = await createServer({root: source, server: {middlewareMode: true, hmr: false, watch: null},
    optimizeDeps: {noDiscovery: true, include: []},
    ssr: {noExternal: ['@tacticians-academy/academy-library']}, logLevel: 'error'});
  const originalRandom = Math.random, originalLog = console.log;
  const warnings = [];
  console.log = (...args) => {if (warnings.length < 20) warnings.push(args.map(String).join(' ').slice(0, 300));};
  try {
    const store = await server.ssrLoadModule('/src/store/store.ts');
    const {ChampionUnit} = await server.ssrLoadModule('/src/sim/ChampionUnit.ts');
    const loop = await server.ssrLoadModule('/src/sim/loop.ts');
    await store.setSetNumber(request.set);
    if (store.state.setNumber !== request.set || store.setData.champions.length < 20) throw new Error('Upstream set data did not load');
    const unitData = new Map(store.setData.champions.map(unit => [unit.apiName, unit]));
    const itemData = new Map();
    for (const item of store.setData.currentItems) {itemData.set(item.apiName, item); itemData.set(item.id, item);}
    for (const board of [request.own, request.enemy]) for (const unit of board) {
      if (!unitData.has(unit.apiName)) throw new Error('Unknown unit: ' + unit.apiName + ' (upstream would otherwise silently substitute a dummy)');
      for (const item of unit.items) if (!itemData.has(item)) throw new Error('Unknown item: ' + item);
    }
    const augments = request.augments || [[], []];
    const availableAugments = new Map(store.setData.activeAugments.map(augment => [augment.name, augment]));
    for (const list of augments) for (const name of list) if (!availableAugments.has(name)) throw new Error('Unknown augment: ' + name);
    const start = performance.now();
    const outcomes = [0, 0]; let timeouts = 0, elapsedTotal = 0;
    const orderResults = [{trials: 0, own_wins: 0}, {trials: 0, own_wins: 0}];
    const metrics = [request.own, request.enemy].map(board => board.map(unit => ({apiName: unit.apiName, mean_attacks: 0, mean_casts: 0, mean_remaining_health: 0})));
    for (let trial = 0; trial < request.trials; trial++) {
      Math.random = seededRandom((request.seed + trial) >>> 0);
      store.state.units = []; store.state.winningTeam = null; store.state.chosen = null;
      store.state.augmentsByTeam = augments.map(list => [...list.map(name => availableAugments.get(name)), ...Array(3 - list.length).fill(null)]);
      // Alternate execution order to expose/reduce the engine's team-order bias.
      const sequence = trial % 2 ? [1, 0] : [0, 1];
      const units = [[], []];
      for (const side of sequence) for (const unit of side ? request.enemy : request.own) {
        const [row, col] = unit.pos;
        const hex = side ? [6 - col, 3 - row] : [col, 4 + row];
        const champion = new ChampionUnit(unit.apiName, hex, unit.star);
        champion.team = side; champion.items = unit.items.map(item => itemData.get(item));
        units[side].push(champion); store.state.units.push(champion);
      }
      loop.clearDelays();
      store.resetUnitsAfterUpdating();
      loop.initGame(performance.now(), true);
      let elapsed = 0;
      while (store.state.winningTeam == null && elapsed < 29950) {
        const until = elapsed + loop.GAME_TICK_MS * .99;
        elapsed = loop.fastForwardUntil(time => time >= until);
        // Resolve delayed spell/effect promises between frames, not after combat.
        await Promise.resolve(); await Promise.resolve();
      }
      elapsedTotal += elapsed;
      if (store.state.winningTeam == null) timeouts++; else outcomes[store.state.winningTeam]++;
      orderResults[trial % 2].trials++;
      if (store.state.winningTeam === 0) orderResults[trial % 2].own_wins++;
      for (let side = 0; side < 2; side++) for (let i = 0; i < units[side].length; i++) {
        metrics[side][i].mean_attacks += units[side][i].basicAttackCount / request.trials;
        metrics[side][i].mean_casts += units[side][i].castCount / request.trials;
        metrics[side][i].mean_remaining_health += Math.max(0, units[side][i].health) / request.trials;
      }
    }
    return {set: request.set, source_commit: revision, trials: request.trials, seed: request.seed,
      own_wins: outcomes[0], enemy_wins: outcomes[1], timeouts,
      insertion_order_results: {own_first: orderResults[0], enemy_first: orderResults[1]},
      simulated_win_pct: timeouts || warnings.some(w => w.startsWith('ERR')) ? null : outcomes[0] * 100 / request.trials,
      mean_combat_seconds: elapsedTotal / request.trials / 1000,
      compute_seconds: (performance.now() - start) / 1000, units: metrics, warnings,
      calibrated_against_live: false,
      scope: 'Pinned legacy engine, sets 6/6.5 only. Experimental simulation output, not measured live-game win probability. Missing overtime and undocumented mechanics remain upstream limitations.'};
  } finally {
    Math.random = originalRandom; console.log = originalLog;
    await server.close(); await browser.happyDOM.close();
  }
}

if (argument('--source') && argument('--input')) {
  try {
    const source = path.resolve(argument('--source'));
    const input = await fs.readFile(argument('--input'), 'utf8');
    if (input.length > 100000) throw new Error('Input too large');
    const result = await simulate(source, JSON.parse(input));
    process.stdout.write(JSON.stringify(result, null, 2) + '\n');
  } catch (error) {process.stderr.write(String(error.stack || error) + '\n'); process.exitCode = 1;}
}
