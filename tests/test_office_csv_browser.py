"""CSV preview real handlers and accessible entry points."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class CsvBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable')
    def test_csv_preview_handlers(self):
        proc = subprocess.run([shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                'OFFICE_RACE_ONLY': '1', 'OFFICE_RACE_FILTER': 'csv preview'}),
            capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout.splitlines()[-1])
        self.assertEqual(data['tests'], 5)
        self.assertEqual(data['passed'], 5)

    def test_csv_preview_markup(self):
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
        self.assertIn('csv-dialog', parser.ids)
        self.assertEqual(parser.ids['csv-dialog'][0], 'dialog')
        self.assertEqual(parser.ids['csv-status'][1]['role'], 'status')
        self.assertEqual(parser.ids['csv-table'][1]['tabindex'], '0')
