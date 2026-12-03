"""Bounded targeted-report browser handler and markup regressions."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class ReportRevisionBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; target UI not run')
    def test_report_target_handlers_and_recovery(self):
        proc = subprocess.run(
            [shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                        'OFFICE_RACE_ONLY': '1',
                                        'OFFICE_RACE_FILTER': 'report target'}),
            capture_output=True, text=True, timeout=25,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertGreaterEqual(result['tests'], 10)
        self.assertEqual(result['passed'], result['tests'])
        self.assertEqual(result['failed'], 0)

    def test_report_target_accessible_deliberate_controls(self):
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
        for key in ('report-target', 'report-target-text', 'report-target-meta',
                    'report-target-status', 'leave-report-target', 'report-upgrade'):
            self.assertIn(key, parser.ids)
        self.assertIn('hidden', parser.ids['report-target'][1])
        self.assertIn('aria-labelledby', parser.ids['report-target'][1])
        self.assertEqual(parser.ids['report-target-status'][1]['role'], 'status')
        self.assertEqual(parser.ids['leave-report-target'][0], 'button')
        self.assertEqual(parser.ids['report-upgrade'][0], 'button')
