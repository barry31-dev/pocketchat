"""Explicit immutable CSV result selection and report review in real handlers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class AnalysisReportBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; report references not run')
    def test_explicit_result_drafts_previews_recovery_and_fact_review(self):
        proc = subprocess.run(
            [shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                        'OFFICE_RACE_ONLY': '1',
                                        'OFFICE_RACE_FILTER': 'analysis report'}),
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertGreaterEqual(result['tests'], 12)
        self.assertEqual(result['passed'], result['tests'])
        self.assertEqual(result['failed'], 0)

    def test_accessible_reference_controls(self):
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
        for key in ('report-analyses', 'report-analysis-selection',
                    'report-analysis-status', 'analysis-report-upgrade',
                    'analysis-use-report', 'context-analyses', 'report-preview-analyses'):
            self.assertIn(key, parser.ids)
        for key in ('analysis-use-report', 'analysis-report-upgrade'):
            self.assertEqual(parser.ids[key][0], 'button')
            self.assertEqual(parser.ids[key][1]['type'], 'button')
        self.assertEqual(parser.ids['report-analysis-status'][1]['role'], 'status')
        self.assertIn('aria-labelledby', parser.ids['report-analyses'][1])
