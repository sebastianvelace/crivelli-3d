// Regression tests for the scene geometry and the suggested measurements.
// Run with:  npm test

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PictureSpace, resolvePlanes } from '../src/core/pictureSpace.js';
import { PRESETS } from '../src/app/measure.js';

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');
const calibration = JSON.parse(read('public/data/calibration.json'));
const scene = JSON.parse(read('public/data/scene.json'));
const space = new PictureSpace(calibration);
const planes = resolvePlanes(space, scene.elements);
const elements = new Map(scene.elements.map((el) => [el.id, el]));

const lift = ([id, px]) => space.intersect(px[0], px[1], planes.get(id));
const measure = (preset) => {
  const a = lift(preset.a);
  const b = lift(preset.b);
  return { a, b, length: a.distanceTo(b) };
};

/** Parses the README table of suggested measurements: name -> metres. */
function readmeMeasurements() {
  const section = read('README.md').split('### Medir dentro de la pintura')[1].split('\n\n').find((block) => block.startsWith('| Medición'));
  const rows = section.split('\n').slice(2);
  return rows.map((row) => {
    const [name, value] = row.split('|').slice(1, 3).map((cell) => cell.trim());
    const [number, unit] = value.split(' ');
    const metres = Number(number.replace(',', '.')) / (unit === 'cm' ? 100 : 1);
    return { name, metres };
  });
}

test('every preset lifts both points onto existing planes', () => {
  for (const preset of PRESETS) {
    for (const end of [preset.a, preset.b]) {
      assert.ok(planes.has(end[0]), `${preset.name}: unknown element ${end[0]}`);
      assert.ok(lift(end), `${preset.name}: ${end[1]} does not hit ${end[0]}`);
    }
  }
});

test('each preset measures along the axis it declares', () => {
  // The off-axis components must stay under 2% of the length. A segment that only
  // looks like a depth in the image (for example a vertical line on the floor)
  // has a large X component and fails here.
  for (const preset of PRESETS) {
    assert.ok(['x', 'y', 'z'].includes(preset.axis), `${preset.name}: missing axis`);
    const { a, b, length } = measure(preset);
    for (const axis of ['x', 'y', 'z']) {
      if (axis === preset.axis) continue;
      const offAxis = Math.abs(a[axis] - b[axis]);
      assert.ok(offAxis < 0.02 * length, `${preset.name}: ${axis} component ${offAxis.toFixed(3)} m of ${length.toFixed(3)} m`);
    }
  }
});

test('README table matches the computed measurements', () => {
  const documented = readmeMeasurements();
  assert.equal(documented.length, PRESETS.length, 'README lists a different number of measurements');
  for (const preset of PRESETS) {
    const row = documented.find(({ name }) => name.startsWith(preset.name));
    assert.ok(row, `README has no row for "${preset.name}"`);
    const { length } = measure(preset);
    // The README rounds to the centimetre.
    assert.ok(Math.abs(length - row.metres) <= 0.005 + 1e-9, `${preset.name}: README ${row.metres} m, computed ${length.toFixed(4)} m`);
  }
});

test('assumed heights stay close to the traced segments', () => {
  for (const preset of PRESETS.filter(({ kind }) => kind === 'supuesto')) {
    const { length } = measure(preset);
    assert.ok(Math.abs(length - preset.assumedHeight) < 0.05, `${preset.name}: ${length.toFixed(3)} m vs ${preset.assumedHeight} m`);
  }
});

test("Mary's room floor meets its back wall", () => {
  // The floor polygon must end where the back wall starts, at y = 0.
  const floor = elements.get('cuarto_piso').polygon;
  const wall = elements.get('cuarto_fondo').polygon;
  const floorFar = Math.min(...floor.map(([, v]) => v));
  const wallBottom = Math.max(...wall.map(([, v]) => v));
  assert.equal(floorFar, wallBottom);
  const u = (Math.min(...wall.map(([x]) => x)) + Math.max(...wall.map(([x]) => x))) / 2;
  const onWall = space.intersect(u, wallBottom, planes.get('cuarto_fondo'));
  const onFloor = space.intersect(u, floorFar, planes.get('cuarto_piso'));
  assert.ok(Math.abs(onWall.y) < 0.01, `back wall base floats at ${onWall.y.toFixed(3)} m`);
  assert.ok(onWall.distanceTo(onFloor) < 0.01, `floor and back wall miss by ${onWall.distanceTo(onFloor).toFixed(3)} m`);
});

test('every element lifts all its vertices', () => {
  for (const el of scene.elements) {
    const plane = planes.get(el.id);
    for (const [u, v] of el.modelPolygon ?? el.polygon) {
      assert.ok(space.intersect(u, v, plane), `${el.id}: vertex (${u}, ${v}) misses its plane`);
    }
  }
});
