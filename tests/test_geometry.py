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


class ReadmeGeneratedTest(unittest.TestCase):
    def test_generated_fragments_are_up_to_date(self):
        """README tables and paragraphs between generated markers must match calibration.json."""
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        expected = readme_generated.render(load('public/data/calibration.json'), load('analysis/data/lines.json'))
        found = readme_generated.read_blocks(readme)
        self.assertEqual(set(found), set(expected), 'README is missing a generated marker')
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


class ReportTest(unittest.TestCase):
    def test_report_matches_calibration(self):
        """reporte.md is generated from calibration.json; both must agree on the line counts."""
        report = (ROOT / 'analysis/out/reporte.md').read_text(encoding='utf-8')
        calib = load('public/data/calibration.json')
        self.assertIn(f"| global ampliado | {calib['globalPerspective']['lines']} |", report)
        self.assertIn(f"({calib['linesUsed']} rectas)", report)


if __name__ == '__main__':
    unittest.main()
