// Tests for the sensitivity analysis (analysis/sensitivity.mjs).

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { analyse, renderBlocks } from '../analysis/sensitivity.mjs';

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const result = analyse();
const spread = ([lo, hi], nominal) => Math.max(Math.abs(lo - nominal), Math.abs(hi - nominal)) / nominal;

test('committed results are reproducible', () => {
  assert.deepEqual(result, JSON.parse(read('analysis/out/sensibilidad.json')),
    'sensibilidad.json is stale: run `node analysis/sensitivity.mjs`');
});

test('README sensitivity section is up to date', () => {
  const readme = read('README.md');
  for (const [name, text] of Object.entries(renderBlocks(result))) {
    assert.ok(readme.includes(`<!-- BEGIN generated:${name} -->\n${text}\n<!-- END generated:${name} -->`),
      `README block "${name}" is stale: run \`node analysis/sensitivity.mjs\``);
  }
});

test('nominal values are the viewer measurements and lie inside their interval', () => {
  for (const m of result.measurements) {
    const [lo, hi] = m.interval95;
    assert.ok(lo < m.nominal && m.nominal < hi, `${m.name}: ${m.nominal} outside [${lo}, ${hi}]`);
  }
});

// The README explains the table with these properties; check them so the prose stays true.

test('the focal length only moves depths', () => {
  for (const m of result.measurements) {
    const effect = spread(m.oneAtATime.focal, m.nominal);
    if (m.axis === 'z') assert.ok(effect > 0.005, `${m.name}: depth should depend on f`);
    else assert.ok(effect < 1e-3, `${m.name}: ${(effect * 100).toFixed(2)} % from f, expected none`);
  }
});

test('the assumed heights scale every measurement by the same factor', () => {
  const effects = result.measurements.map((m) => spread(m.oneAtATime.escala, m.nominal));
  assert.ok(Math.max(...effects) - Math.min(...effects) < 1e-3, `effects differ: ${effects}`);
});

test('the scale is the dominant source', () => {
  for (const m of result.measurements) {
    const scale = spread(m.oneAtATime.escala, m.nominal);
    assert.ok(scale >= spread(m.oneAtATime.focal, m.nominal), `${m.name}: focal dominates`);
    assert.ok(scale >= spread(m.oneAtATime.fuga, m.nominal), `${m.name}: horizon dominates`);
  }
});

test('the horizon weighs most on depths and near the horizon line', () => {
  const effect = Object.fromEntries(result.measurements.map((m) => [m.name, spread(m.oneAtATime.fuga, m.nominal)]));
  const heavy = ['Profundidad del cuarto de María', 'Puente sobre la plataforma', 'Hombre del manto dorado, de pie'];
  const lightest = Math.min(...heavy.map((name) => effect[name]));
  for (const [name, value] of Object.entries(effect)) {
    if (!heavy.includes(name)) assert.ok(value < lightest, `${name} (${value}) weighs more than ${heavy.join(', ')}`);
  }
});

test('the half-braccio tile changes every measurement by the quoted percentage', () => {
  const calibration = JSON.parse(read('public/data/calibration.json'));
  const drop = Math.round((1 - calibration.eyeHeightByMethodM.baldosa / calibration.eyeHeightM) * 100);
  assert.ok(read('README.md').includes(`elegir la baldosa de medio *braccio* cambia todo un ${drop} %`));
  for (const m of result.measurements) {
    assert.ok(Math.abs(1 - m.halfBraccioTile / m.nominal - drop / 100) < 0.01, m.name);
  }
});
