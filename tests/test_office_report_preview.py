"""Run actual report-card handlers with controlled asynchronous responses."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class ReportPreviewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; report preview races not run')
    def test_saved_report_preview_identity_and_async_lifecycle(self):
        proc = subprocess.run(
            [shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                        'OFFICE_RACE_ONLY': '1',
                                        'OFFICE_RACE_FILTER': 'report preview'}),
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertEqual(result['tests'], 12)
        self.assertEqual(result['passed'], 12)
        self.assertEqual(result['failed'], 0)
