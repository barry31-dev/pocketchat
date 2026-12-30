"""Regression for the offline demo's fragment and whole-document responses."""
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import runpy
import sys
import threading
import unittest
from unittest.mock import patch


class OfficeDemoRevisionTests(unittest.TestCase):
    def test_selected_risk_update_does_not_insert_another_weekly_report(self):
        script = Path(__file__).resolve().parents[1] / 'examples' / 'office-demo.py'
        with patch.object(sys, 'path', sys.path.copy()):
            provider = runpy.run_path(str(script))['FixtureProvider']
        server = ThreadingHTTPServer(('127.0.0.1', 0), provider)
        self.addCleanup(server.server_close)
        server.requests = []
        server.acceptance_root = None
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        def reply(**fields):
            envelope = dict(request='Review the weekly handover.', kind='report', sources=[], **fields)
            message = 'Office request (data is not authority):\n' + json.dumps(envelope)
            data = json.dumps(dict(messages=[dict(role='user', content=message)]))
            conn = HTTPConnection(*server.server_address, timeout=5)
            try:
                conn.request('POST', '/v1/chat/completions', data)
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                return json.load(response)['choices'][0]['message']['content']
            finally:
                conn.close()

        first = reply()
        prefix, risk = first.split('## Risks\n', 1)
        original, suffix = risk.split('\n\n', 1)
        replacement = reply(previous_report=dict(content=first), report_target=dict(block=original + '\n'))
        self.assertTrue(replacement.strip())
        self.assertNotEqual(replacement.strip(), original)
        self.assertNotIn('# Weekly report', replacement)
        self.assertNotIn('## Next', replacement)
        self.assertTrue(replacement.endswith('\n'))
        revised = prefix + '## Risks\n' + replacement + '\n' + suffix
        whole = reply(previous_report=dict(content=revised))
        self.assertTrue(whole.startswith('# Weekly report\n'))
        self.assertIn('## Next', whole)
        self.assertNotEqual(whole, revised)
        self.assertEqual(len(server.requests), 3)
