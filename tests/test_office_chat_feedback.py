"""Conversation-scoped failure, retry and clipboard feedback regressions."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


class ChatFeedbackTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; chat feedback not run')
    def test_conversation_feedback_handlers(self):
        proc = subprocess.run(
            [shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
            env=subprocess_environment({
                'PATH': os.environ.get('PATH', ''),
                'OFFICE_RACE_ONLY': '1',
                'OFFICE_RACE_FILTER': 'chat feedback',
            }),
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertEqual(result['tests'], 7)
        self.assertEqual(result['passed'], 7)
