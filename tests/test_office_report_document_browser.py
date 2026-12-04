"""Run bounded report-document UI checks against the actual app handlers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class ReportDocumentBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; document UI not run')
    def test_report_document_identity_literal_text_and_async_lifecycle(self):
        proc = subprocess.run(
            [shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                        'OFFICE_RACE_ONLY': '1',
                                        'OFFICE_RACE_FILTER': 'report document'}),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertGreaterEqual(result['tests'], 9)
        self.assertEqual(result['passed'], result['tests'])
        self.assertEqual(result['failed'], 0)

    def test_report_document_accessible_initial_markup(self):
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
        self.assertIn('report-document-open', parser.ids)
        tag, button = parser.ids['report-document-open']
        self.assertEqual(tag, 'button')
        self.assertIn('hidden', button)
        self.assertIn('disabled', button)
        self.assertEqual(button['aria-controls'], 'report-document')
        self.assertEqual(parser.ids['report-document-status'][1]['role'], 'status')
        self.assertIn('aria-labelledby', parser.ids['report-document'][1])
