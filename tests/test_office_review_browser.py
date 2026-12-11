"""Real browser-handler contracts for temporary, version-bound human review."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class ReportReviewBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; review handlers not run')
    def test_review_handlers_manual_marks_and_lifecycle(self):
        proc = subprocess.run([shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                'OFFICE_RACE_ONLY': '1', 'OFFICE_RACE_FILTER': 'report review'}),
            capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        data = json.loads(proc.stdout.splitlines()[-1])
        self.assertGreaterEqual(data['tests'], 6)
        self.assertEqual(data['passed'], data['tests'])

    def test_review_accessible_markup_is_hidden_until_a_saved_body_is_loaded(self):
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
        self.assertIn('report-review-open', parser.ids)
        tag, attrs = parser.ids['report-review-open']
        self.assertEqual(tag, 'button')
        self.assertIn('hidden', attrs)
        self.assertIn('disabled', attrs)
        self.assertEqual(attrs['aria-controls'], 'report-review')
        self.assertEqual(parser.ids['report-review-status'][1]['role'], 'status')
        self.assertIn('aria-labelledby', parser.ids['report-review'][1])
