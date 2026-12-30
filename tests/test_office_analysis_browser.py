"""Deterministic CSV workbench handlers and deliberate accessible controls."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class AnalysisBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; workbench UI not run')
    def test_workbench_ownership_review_recovery_and_exports(self):
        proc = subprocess.run(
            [shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                        'OFFICE_RACE_ONLY': '1',
                                        'OFFICE_RACE_FILTER': 'csv workbench'}),
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertGreaterEqual(result['tests'], 12)
        self.assertEqual(result['passed'], result['tests'])
        self.assertEqual(result['failed'], 0)

    def test_workbench_accessible_explicit_review_controls(self):
        from html.parser import HTMLParser

        class Elements(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids = {}

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if 'id' in attrs:
                    self.ids[attrs['id']] = (tag, attrs)

        parser = Elements()
        parser.feed((ROOT / 'pocketchat/office_static/index.html').read_text())
        for key in ('csv-types', 'csv-op', 'csv-add-step', 'csv-steps',
                    'csv-chart-kind', 'csv-review-open', 'csv-review', 'csv-run',
                    'analysis-upgrade', 'analyses', 'analysis-pending',
                    'analysis-recover', 'analysis-recalculate', 'analysis-dialog',
                    'analysis-status', 'analysis-table', 'analysis-chart',
                    'analysis-export-preview', 'analysis-export-affected',
                    'analysis-export-download'):
            self.assertIn(key, parser.ids)
        self.assertEqual(parser.ids['analysis-dialog'][0], 'dialog')
        self.assertIn('aria-labelledby', parser.ids['analysis-dialog'][1])
        self.assertEqual(parser.ids['analysis-status'][1]['role'], 'status')
        self.assertEqual(parser.ids['analysis-table'][1]['tabindex'], '0')
        self.assertEqual(parser.ids['analysis-chart'][0], 'img')
        self.assertIn('alt', parser.ids['analysis-chart'][1])
        self.assertEqual(parser.ids['csv-op'][0], 'select')
        self.assertEqual(parser.ids['csv-run'][0], 'button')
        self.assertIn('disabled', parser.ids['csv-run'][1])
        self.assertIn('disabled', parser.ids['analysis-export-download'][1])
