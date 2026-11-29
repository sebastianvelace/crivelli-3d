"""Regression tests for the geometric analysis.

Run with:  .venv/bin/python -m unittest discover -s tests
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'analysis'))

import geometry  # noqa: E402
import readme_generated  # noqa: E402


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


class CalibrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load('analysis/data/lines.json')
        calib, _ = geometry.calibrate(cls.data)
        # JSON round trip so tuples, numpy floats and lists compare the same way.
        cls.computed = json.loads(json.dumps(calib))
        cls.committed = load('public/data/calibration.json')

    def test_committed_calibration_is_up_to_date(self):
        """calibration.json must be exactly what geometry.py produces from lines.json."""
        self.assertEqual(
            self.computed, self.committed,
            'calibration.json is stale: run `python analysis/geometry.py`',
        )

    def test_extended_fit_uses_every_marked_line(self):
        self.assertEqual(self.computed['globalPerspective']['lines'], len(self.data['orthogonals']))
        zones = self.data['orthogonalZones']
        for zone, stats in self.computed['zones'].items():
            self.assertEqual(stats['lines'], zones.count(zone), zone)

    def test_viewer_uses_baseline_orthogonals(self):
        self.assertEqual(self.computed['linesUsed'], self.data['calibrationOrthogonalCount'])

    def test_eye_height_is_mean_of_figure_estimates(self):
        samples = self.computed['eyeHeightSamples']
        self.assertAlmostEqual(self.computed['eyeHeightM'], sum(samples) / len(samples), delta=0.001)

    def test_viewing_distance_matches_focal_and_panel_width(self):
        c = self.computed
        expected = c['focalPx'] * c['panelWidthCm'] / c['imageWidth']
        self.assertAlmostEqual(c['viewingDistanceCm'], expected, delta=0.05)


class LoggiaTest(unittest.TestCase):
    def test_loggia_depth(self):
        result = geometry.measure_loggia(load('analysis/data/lines.json'), load('public/data/calibration.json'))
        self.assertAlmostEqual(result['depth'], 0.709, delta=0.001)
        self.assertAlmostEqual(result['ceilingY'], 3.637, delta=0.001)
        self.assertAlmostEqual(result['backDepth'], 2.845, delta=0.001)


class LoggiaPlanesTest(unittest.TestCase):
    """Some loggia planes are stored as fixed numbers in scene.json; they must match the measurement."""

    def test_fixed_loggia_planes_follow_the_calibration(self):
        loggia = geometry.measure_loggia(load('analysis/data/lines.json'), load('public/data/calibration.json'))
        planes = {el['id']: el['plane'] for el in load('public/data/scene.json')['elements']}
        self.assertAlmostEqual(planes['logia_fondo']['depth'], loggia['backDepth'], delta=0.001)
        self.assertAlmostEqual(planes['logia_casetones']['y'], loggia['ceilingY'], delta=0.001)
        # The cage, pots and bar are placed relative to the facade edge.
        for element in ('logia_barra', 'logia_jaula', 'logia_maceta_izquierda', 'logia_maceta_derecha'):
            offset = planes[element]['depth'] - loggia['frontDepth']
            self.assertLess(abs(offset), 0.15, f'{element} is {offset:.3f} m from the facade')
            self.assertAlmostEqual(offset * 1000, round(offset * 1000), delta=1e-6,
                                   msg=f'{element} is not a whole-millimetre offset from the facade')


class ReadmeGeneratedTest(unittest.TestCase):
    def test_generated_fragments_are_up_to_date(self):
        """README tables and paragraphs between generated markers must match calibration.json."""
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        expected = readme_generated.render(load('public/data/calibration.json'), load('analysis/data/lines.json'))
        found = readme_generated.read_blocks(readme)
        missing = set(expected) - set(found)
        self.assertFalse(missing, f'README is missing generated markers: {missing}')
        for name, table in expected.items():
            self.assertEqual(found[name], table, f'README fragment "{name}" is stale: run `python analysis/geometry.py`')


class ReadmeProseTest(unittest.TestCase):
    """Figures quoted in README prose that come from the baked textures and the scene."""

    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / 'README.md').read_text(encoding='utf-8')

    def assertQuoted(self, text):
        self.assertIn(text, self.readme, f'README should contain «{text}»')

    def test_projection_backdrop_share(self):
        import numpy as np
        from PIL import Image
        owners = np.asarray(Image.open(ROOT / 'public/data/proyeccion.png'))
        share = float((owners == 255).mean()) * 100  # 255 is reserved for the painting backdrop
        self.assertQuoted(f'cubre el {share:.1f} %'.replace('.', ','))

    def test_seen_fractions(self):
        textures = load('public/data/textures.json')
        street = round(textures['piso_calle']['seenFraction'] * 100)
        facade = round(textures['fachada_maria']['seenFraction'] * 100)
        self.assertQuoted(f'es del {street} % para el piso de la calle y del {facade} % para la fachada de María')

    def test_manual_silhouettes(self):
        figures = [el for el in load('public/data/scene.json')['elements']
                   if el.get('kind') == 'figure' and el.get('silhouette') == 'manual' and not el['id'].startswith('logia_')]
        sizes = [len(el['polygon']) for el in figures]
        words = {10: 'diez', 11: 'once', 12: 'doce'}
        self.assertQuoted(f'Las {words.get(len(sizes), len(sizes))} siluetas de base')
        self.assertQuoted(f'(entre {min(sizes)} y {max(sizes)} vértices por figura)')


class ResenaTest(unittest.TestCase):
    """Figures and data claims in RESENA.md must follow the calibration."""

    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / 'RESENA.md').read_text(encoding='utf-8')
        cls.calib = load('public/data/calibration.json')
        cls.data = load('analysis/data/lines.json')
        count = cls.calib['linesUsed']
        cls.segments = cls.data['orthogonals'][:count]
        cls.zones = cls.data['orthogonalZones'][:count]
        distances, angles = geometry.vanishing_errors(cls.segments, cls.calib['vanishingPoint'])
        cls.distances, cls.angles = distances, angles

    def assertQuoted(self, text):
        self.assertIn(text, self.text, f'RESENA should contain «{text}»')

    def test_calibration_lines_and_angle(self):
        count = self.calib['linesUsed']
        self.assertQuoted(f'Se marcaron {count} líneas')
        mean = readme_generated.num(self.calib['perspectiveErrorMeanDeg'], 2)
        self.assertQuoted(f'En las {count} líneas de la calibración, la desviación angular media es de {mean}°')

    def test_worst_line_is_a_floor_joint(self):
        """«Algunas juntas de las baldosas ... pasan hasta a N px del punto de fuga»."""
        worst = int(self.distances.argmax())
        self.assertEqual(self.zones[worst], 'piso', 'the line farthest from the vanishing point is not a floor joint')
        self.assertQuoted(f'pasan hasta a {self.calib["perspectiveErrorMaxPx"]:.0f} px del punto de fuga')

    def test_architecture_is_more_consistent_than_floor(self):
        floor = [a for a, zone in zip(self.angles, self.zones) if zone == 'piso']
        architecture = [a for a, zone in zip(self.angles, self.zones) if zone != 'piso']
        self.assertGreater(sum(floor) / len(floor), sum(architecture) / len(architecture))
        self.assertQuoted('Las rectas arquitectónicas de esa muestra son más consistentes que las del piso')

    def test_viewing_distance_and_eye_height(self):
        self.assertQuoted(f'pararse a unos {self.calib["viewingDistanceCm"]:.0f} cm del panel')
        figures = readme_generated.word(len(self.data['figures']))
        height = readme_generated.num(self.calib['eyeHeightM'], 1)
        self.assertQuoted(f'Con alturas supuestas para {figures} figuras se estimó que el ojo está a unos {height} m')


class ReportTest(unittest.TestCase):
    def test_report_matches_calibration(self):
        """reporte.md is generated from calibration.json; both must agree on the line counts."""
        report = (ROOT / 'analysis/out/reporte.md').read_text(encoding='utf-8')
        calib = load('public/data/calibration.json')
        self.assertIn(f"| global ampliado | {calib['globalPerspective']['lines']} |", report)
        self.assertIn(f"({calib['linesUsed']} rectas)", report)


if __name__ == '__main__':
    unittest.main()
