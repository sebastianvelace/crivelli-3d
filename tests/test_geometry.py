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
import readme_tables  # noqa: E402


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


class ReadmeTablesTest(unittest.TestCase):
    def test_generated_tables_are_up_to_date(self):
        """The README tables between generated markers must match calibration.json."""
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        expected = readme_tables.render(load('public/data/calibration.json'), load('analysis/data/lines.json'))
        found = readme_tables.read_blocks(readme)
        self.assertEqual(set(found), set(expected), 'README is missing a generated table marker')
        for name, table in expected.items():
            self.assertEqual(found[name], table, f'README table "{name}" is stale: run `python analysis/geometry.py`')


class ReportTest(unittest.TestCase):
    def test_report_matches_calibration(self):
        """reporte.md is generated from calibration.json; both must agree on the line counts."""
        report = (ROOT / 'analysis/out/reporte.md').read_text(encoding='utf-8')
        calib = load('public/data/calibration.json')
        self.assertIn(f"| global ampliado | {calib['globalPerspective']['lines']} |", report)
        self.assertIn(f"({calib['linesUsed']} rectas)", report)


if __name__ == '__main__':
    unittest.main()
