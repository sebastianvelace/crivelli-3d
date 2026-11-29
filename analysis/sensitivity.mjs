/**
 * Análisis de sensibilidad de la escala y la focal.
 *
 * Propaga la incertidumbre de la calibración a las mediciones sugeridas del visor
 * (src/app/measure.js), reconstruyendo la escena con la misma geometría que usa el
 * visor (src/core/pictureSpace.js). Tres fuentes:
 *
 *   - Punto de fuga: normal con la covarianza jackknife de las rectas de la calibración.
 *   - Focal: las diagonales no coinciden; se usa el error estándar de su media.
 *   - Alturas supuestas de las figuras de referencia (fraile y Gabriel).
 *
 * Cada fuente cambia la calibración igual que lo haría geometry.py: el horizonte nuevo
 * mueve los puntos de distancia (f) y la altura del ojo se recalcula con las figuras.
 *
 * Uso:  node analysis/sensitivity.mjs   -> analysis/out/sensibilidad.json y su tabla en README.md
 */

import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { PictureSpace, resolvePlanes } from '../src/core/pictureSpace.js';
import { PRESETS } from '../src/app/measure.js';

const root = new URL('../', import.meta.url);
const read = (path) => JSON.parse(readFileSync(new URL(path, root), 'utf8'));

export const ASSUMPTIONS = {
  draws: 4000,
  seed: 1486,
  // Desviación de la estatura de un adulto; la altura de rodillas se escala en proporción.
  heightSdM: { fraile: 0.07, gabriel: 0.05 },
};

/** Generador reproducible (mulberry32) y normales por Box-Muller. */
function random(seed) {
  let a = seed >>> 0;
  const uniform = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const normal = () => Math.sqrt(-2 * Math.log(1 - uniform())) * Math.cos(2 * Math.PI * uniform());
  return { normal };
}

/** Focal y altura del ojo tal como las calcula geometry.py, para un punto de fuga dado. */
function rawCalibration(lines, cx, cy, heights) {
  const focal = lines.diagonals.map(([x1, y1, x2, y2]) => Math.abs(x1 + (cy - y1) * (x2 - x1) / (y2 - y1) - cx));
  const eye = lines.figures.map(({ foot, head }, i) => heights[i] * (foot[1] - cy) / (foot[1] - head[1]));
  return {
    f: focal.reduce((a, b) => a + b) / focal.length,
    fSe: Math.sqrt(focal.reduce((s, x, _, all) => s + (x - all.reduce((a, b) => a + b) / all.length) ** 2, 0) /
      (focal.length - 1) / focal.length),
    eyeHeight: eye.reduce((a, b) => a + b) / eye.length,
  };
}

function figureKeys(lines) {
  return lines.figures.map(({ name }) => (name.startsWith('Fraile') ? 'fraile' : 'gabriel'));
}

/**
 * Devuelve un generador de calibraciones perturbadas. Las perturbaciones se aplican como
 * diferencias respecto del cálculo nominal, así la calibración nominal es exactamente la del visor.
 */
function calibrationModel(calibration, lines) {
  const [cx0, cy0] = calibration.vanishingPoint;
  const baseHeights = lines.figures.map(({ height_m: h }) => h);
  const nominal = rawCalibration(lines, cx0, cy0, baseHeights);
  return {
    focalSe: nominal.fSe,
    build({ dx = 0, dy = 0, df = 0, heights = baseHeights }) {
      const raw = rawCalibration(lines, cx0 + dx, cy0 + dy, heights);
      return {
        ...calibration,
        vanishingPoint: [cx0 + dx, cy0 + dy],
        horizonY: cy0 + dy,
        focalPx: calibration.focalPx + (raw.f - nominal.f) + df,
        eyeHeightM: calibration.eyeHeightM + (raw.eyeHeight - nominal.eyeHeight),
      };
    },
  };
}

function measureAll(calibration, elements) {
  const space = new PictureSpace(calibration);
  const planes = resolvePlanes(space, elements);
  const lift = ([id, [u, v]]) => space.intersect(u, v, planes.get(id));
  return PRESETS.map((preset) => lift(preset.a).distanceTo(lift(preset.b)));
}

const percentile = (sorted, p) => {
  const i = (sorted.length - 1) * p;
  const lo = Math.floor(i);
  return sorted[lo] + (sorted[Math.min(lo + 1, sorted.length - 1)] - sorted[lo]) * (i - lo);
};
const round = (x, d = 4) => Number(x.toFixed(d));

/** Cholesky de una matriz 2 × 2. */
function cholesky2([[a, b], [, d]]) {
  const l11 = Math.sqrt(a);
  const l21 = b / l11;
  return [[l11, 0], [l21, Math.sqrt(d - l21 * l21)]];
}

export function analyse(calibration = read('public/data/calibration.json'), lines = read('analysis/data/lines.json'),
  scene = read('public/data/scene.json')) {
  const model = calibrationModel(calibration, lines);
  const keys = figureKeys(lines);
  const baseHeights = lines.figures.map(({ height_m: h }) => h);
  const heightSd = keys.map((key) => ASSUMPTIONS.heightSdM[key]);
  const cov = calibration.vanishingPointJackknifeCovPx2;
  const sdY = Math.sqrt(cov[1][1]);
  const L = cholesky2(cov);
  const nominal = measureAll(calibration, scene.elements);

  // Una fuente por vez: ±1 desviación de cada una, el resto en su valor nominal.
  const oneAtATime = {
    focal: [-1, 1].map((s) => measureAll(model.build({ df: s * model.focalSe }), scene.elements)),
    fuga: [-1, 1].map((s) => measureAll(model.build({ dy: s * sdY }), scene.elements)),
    escala: [-1, 1].map((s) => measureAll(model.build({ heights: baseHeights.map((h, i) => h + s * heightSd[i]) }), scene.elements)),
  };
  const tile = calibration.eyeHeightByMethodM.baldosa / calibration.eyeHeightM;

  // Monte Carlo con las tres fuentes a la vez.
  const { normal } = random(ASSUMPTIONS.seed);
  const samples = PRESETS.map(() => []);
  const eye = [];
  const focal = [];
  for (let k = 0; k < ASSUMPTIONS.draws; k++) {
    const [z1, z2] = [normal(), normal()];
    const draw = model.build({
      dx: L[0][0] * z1,
      dy: L[1][0] * z1 + L[1][1] * z2,
      df: normal() * model.focalSe,
      heights: baseHeights.map((h, i) => h + normal() * heightSd[i]),
    });
    eye.push(draw.eyeHeightM);
    focal.push(draw.focalPx);
    measureAll(draw, scene.elements).forEach((value, i) => samples[i].push(value));
  }
  const interval = (values) => {
    const sorted = [...values].sort((a, b) => a - b);
    return [round(percentile(sorted, 0.025)), round(percentile(sorted, 0.975))];
  };
  const pxCm = calibration.panelWidthCm / calibration.imageWidth;

  return {
    assumptions: {
      ...ASSUMPTIONS,
      vanishingPointSdPx: cov.map((row, i) => round(Math.sqrt(row[i]), 2)),
      focalSePx: round(model.focalSe, 2),
    },
    calibration: {
      eyeHeightM: { nominal: calibration.eyeHeightM, interval95: interval(eye) },
      focalPx: { nominal: calibration.focalPx, interval95: interval(focal).map((x) => round(x, 1)) },
      viewingDistanceCm: {
        nominal: calibration.viewingDistanceCm,
        interval95: interval(focal).map((x) => round(x * pxCm, 1)),
      },
    },
    measurements: PRESETS.map((preset, i) => ({
      name: preset.name,
      axis: preset.axis,
      kind: preset.kind,
      nominal: round(nominal[i]),
      interval95: interval(samples[i]),
      oneAtATime: Object.fromEntries(Object.entries(oneAtATime).map(([source, [lo, hi]]) => [source, [round(lo[i]), round(hi[i])]])),
      halfBraccioTile: round(nominal[i] * tile),
    })),
  };
}

// --- Tabla del README ---------------------------------------------------------

const es = (x, d) => x.toFixed(d).replace('.', ',');
const metres = (m) => (Math.round(m * 100) < 100 ? `${es(m * 100, 0)} cm` : `${es(m, 2)} m`);
const percent = (lo, hi, nominal) => {
  const delta = Math.max(Math.abs(lo - nominal), Math.abs(hi - nominal)) / nominal * 100;
  return delta < 0.05 ? '0 %' : `±${es(delta, 1)} %`;
};

export function renderTable(result) {
  const { focalSePx, vanishingPointSdPx, heightSdM } = result.assumptions;
  const cm = (m) => es(m * 100, 0);
  const lines = [
    `| Medición | Nominal | Intervalo del 95 % | Focal (±${es(focalSePx, 1)} px) | Horizonte (±${es(vanishingPointSdPx[1], 1)} px) | ` +
      `Alturas (±${cm(heightSdM.fraile)} y ±${cm(heightSdM.gabriel)} cm) | Con baldosa de 29,2 cm |`,
    '| --- | ---: | --- | ---: | ---: | ---: | ---: |',
  ];
  for (const m of result.measurements) {
    const [lo, hi] = m.interval95;
    const { focal, fuga, escala } = m.oneAtATime;
    lines.push(`| ${m.name} | ${metres(m.nominal)} | ${metres(lo)} – ${metres(hi)} | ${percent(...focal, m.nominal)} | ` +
      `${percent(...fuga, m.nominal)} | ${percent(...escala, m.nominal)} | ${metres(m.halfBraccioTile)} |`);
  }
  return lines.join('\n');
}

const NUMBER_WORDS = { 2: 'dos', 3: 'tres', 4: 'cuatro' };

export function renderText(result, calibration = read('public/data/calibration.json'), lines = read('analysis/data/lines.json')) {
  const { vanishingPointSdPx: [sx, sy], focalSePx, heightSdM, draws, seed } = result.assumptions;
  const { eyeHeightM, viewingDistanceCm } = result.calibration;
  const diagonals = lines.diagonals.length;
  return 'La calibración tiene tres fuentes de incertidumbre: el punto de fuga (desviación jackknife de ' +
    `${es(sx, 1)} px en x y ${es(sy, 1)} px en y sobre las ${calibration.linesUsed} rectas), la focal (error estándar de ` +
    `${es(focalSePx, 1)} px entre las ${NUMBER_WORDS[diagonals] ?? diagonals} diagonales) y las alturas supuestas del fraile ` +
    `(±${es(heightSdM.fraile * 100, 0)} cm) y de Gabriel (±${es(heightSdM.gabriel * 100, 0)} cm). ` +
    '`analysis/sensitivity.mjs` las propaga a las mediciones sugeridas reconstruyendo la escena del visor: primero una por ' +
    `una (±1 desviación) y después juntas, con ${draws} muestras de Monte Carlo (semilla ${seed}). Con las tres fuentes, ` +
    `la altura del ojo queda entre ${es(eyeHeightM.interval95[0], 2)} y ${es(eyeHeightM.interval95[1], 2)} m y la ` +
    `distancia de observación, entre ${es(viewingDistanceCm.interval95[0], 1)} y ${es(viewingDistanceCm.interval95[1], 1)} cm.`;
}

const BLOCKS = { sensitivity: renderTable, 'sensitivity-text': renderText };

export function updateReadme(readme, result) {
  for (const [name, render] of Object.entries(BLOCKS)) {
    const pattern = new RegExp(`(<!-- BEGIN generated:${name} -->\\n)([\\s\\S]*?)(\\n<!-- END generated:${name} -->)`);
    if (!pattern.test(readme)) throw new Error(`README.md no tiene la marca generated:${name}`);
    readme = readme.replace(pattern, (_, begin, __, end) => begin + render(result) + end);
  }
  return readme;
}

export function renderBlocks(result) {
  return Object.fromEntries(Object.entries(BLOCKS).map(([name, render]) => [name, render(result)]));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const result = analyse();
  writeFileSync(new URL('analysis/out/sensibilidad.json', root), `${JSON.stringify(result, null, 2)}\n`);
  const readmePath = new URL('README.md', root);
  const readme = readFileSync(readmePath, 'utf8');
  if (readme.includes('generated:sensitivity')) writeFileSync(readmePath, updateReadme(readme, result));
  console.log(renderTable(result));
  console.log(JSON.stringify(result.calibration, null, 2), result.assumptions);
}
