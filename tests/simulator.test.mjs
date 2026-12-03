import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {seededRandom, validateRequest} from '../simulation/runner.mjs';

const fixture = JSON.parse(fs.readFileSync(new URL('../examples/simulator-set6.5.json', import.meta.url)));
const source = process.env.TFT_SIMULATOR_SOURCE;
const runner = new URL('../simulation/runner.mjs', import.meta.url);

test('S19 and invalid boards fail before loading the legacy engine', () => {
  for (const change of [{set: 19}, {trials: 0}, {seed: -1}, {augments: [['unknown']]}]) {
    assert.throws(() => validateRequest({...fixture, ...change}));
  }
  const unit = fixture.own[0];
  for (const own of [[unit, unit], [{...unit, pos: [4, 0]}], [{...unit, star: true}], []]) {
    assert.throws(() => validateRequest({...fixture, own}));
  }
});

test('seeded RNG repeats the same sequence', () => {
  const a = seededRandom(1901), b = seededRandom(1901), c = seededRandom(1902);
  const values = () => Array.from({length: 20}, () => a());
  const first = values();
  assert.deepEqual(first, Array.from({length: 20}, () => b()));
  assert.notDeepEqual(first, Array.from({length: 20}, () => c()));
});

function run(request) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'tft-simulator-test-'));
  try {
    const input = path.join(directory, 'board.json');
    fs.writeFileSync(input, JSON.stringify(request));
    return spawnSync(process.execPath, [runner.pathname.replace(/^\/([A-Za-z]:)/, '$1'), '--source', source, '--input', input],
      {encoding: 'utf8', timeout: 60000});
  } finally {fs.rmSync(directory, {recursive: true, force: true});}
}

test('real engine repeats results and Brand consumes casts', {skip: !source}, () => {
  const input = {...fixture, trials: 40};
  const first = run(input), second = run(input);
  assert.equal(first.status, 0, first.stderr); assert.equal(second.status, 0, second.stderr);
  const a = JSON.parse(first.stdout), b = JSON.parse(second.stdout);
  delete a.compute_seconds; delete b.compute_seconds;
  assert.deepEqual(a, b);
  assert.equal(a.trials, a.own_wins + a.enemy_wins + a.timeouts);
  assert.equal(a.timeouts, 0);
  assert.equal(a.calibrated_against_live, false);
  assert.ok(a.units[1][0].mean_casts > 0, 'Brand regression: fireball must return its effect so postCast consumes mana');
  assert.ok(a.units[1][0].mean_casts < 10, 'Brand must not cast every frame');
});

test('unknown champions/items do not silently become dummies', {skip: !source}, () => {
  for (const change of [{apiName: 'DA_Elise19'}, {items: ['missing-item']}]) {
    const result = run({...fixture, trials: 1, own: [{...fixture.own[0], ...change}]});
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /Unknown unit|Unknown item/);
  }
});
