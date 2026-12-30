"""Human review is a read of one saved version, never a fact verdict."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

from pocketchat.office import OfficeWorkspace
from pocketchat.office_backup import restore, snapshot
from pocketchat.office_service import OfficeConnection, dispatch
from pocketchat.office_store import OfficeError
from pocketchat.office_web import create_server
from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd


class ReportReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.app = OfficeWorkspace(self.base / 'workspace')
        self.addCleanup(lambda: self.app.close())
        self.cid = self.app.store.create('Human review')['id']
        self.source = self.app.store.add_source(
            self.cid, 'notes.md', '2026-12-11: Ada; 12 pending. <script>inert</script>')
        self.counter = 0

    def save(self, text, prior=None, sources=None):
        self.counter += 1
        run = self.app.store.begin(self.cid, 'review-%d' % self.counter, dict(
            prompt='Draft', intent='report', revision_id=prior,
            source_ids=[self.source['id']] if sources is None else sources))
        self.app.store.finish(run['id'], 'completed', text, None)
        return self.app.store.get(self.cid)['artifacts'][0]['id']

    def path(self, version, cid=None):
        return '/api/conversations/%s/artifacts/%s/review' % (cid or self.cid, version)

    def read(self, version):
        status, data, mime, _ = dispatch(self.app, self.path(version), 'GET')
        self.assertEqual((status, mime), (200, 'application/json'))
        return data

    def test_review_pins_exact_version_and_owned_sources_without_writes(self):
        text = '# Weekly report\n\n12 completed [S1].'
        version = self.save(text)
        self.app.store.add_source(self.cid, 'unused.txt', 'Never selected')
        before = snapshot(self.app.store)
        data = self.read(version)
        self.assertEqual(data['schema_version'], 'pocketchat-report-review.v1')
        self.assertEqual((data['conversation_id'], data['version_id']), (self.cid, version))
        self.assertEqual(data['content_sha256'], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(data['sources'], self.app.store.artifact(self.cid, version)['sources'])
        self.assertEqual(data['materials'], [dict(data['sources'][0],
            text='2026-12-11: Ada; 12 pending. <script>inert</script>')])
        self.assertEqual([c['id'] for c in data['checks']],
                         ['dates', 'owners', 'numbers', 'conclusions', 'requirements'])
        self.assertIn('not', data['notice'])
        self.assertIn('manual', data['notice'].lower())
        self.assertNotIn('verified', data)
        self.assertEqual(snapshot(self.app.store), before)

    def test_no_sources_is_explicit_and_no_generated_fact_verdict(self):
        data = self.read(self.save('Unsupported statement.', sources=[]))
        self.assertEqual(data['sources'], [])
        self.assertEqual(data['materials'], [])
        self.assertIn('missing', ' '.join(c['guidance'] for c in data['checks']))
        self.assertFalse(any('checked' in c or 'status' in c for c in data['checks']))

    @unittest.skipUnless(SECURE_IO, 'requires no-follow backup I/O')
    def test_history_archive_restart_and_new_directory_restore_keep_identity(self):
        old = self.save('Original [S1].')
        first = self.read(old)
        new = self.save('Revised [S1].', old)
        second = self.read(new)
        self.assertNotEqual(first['content_sha256'], second['content_sha256'])
        self.assertEqual(self.read(old), first)
        self.app.store.archive(self.cid, True)
        raw = snapshot(self.app.store)
        self.app.close()
        self.app = OfficeWorkspace(self.base / 'workspace')
        self.assertEqual(self.read(old), first)
        self.assertEqual(self.read(new), second)
        restore(raw, self.base / 'restored')
        restored = OfficeWorkspace(self.base / 'restored')
        try:
            self.assertEqual(dispatch(restored, self.path(old), 'GET')[1], first)
            self.assertEqual(snapshot(restored.store), raw)
        finally:
            restored.close()

    def test_foreign_missing_and_mismatched_material_refuse_without_content(self):
        version = self.save('PRIVATE report')
        foreign = self.app.store.create('Other')['id']
        for path in (self.path(version, foreign), self.path('f' * 32)):
            with self.subTest(path=path), self.assertRaises(OfficeError) as caught:
                dispatch(self.app, path, 'GET')
            self.assertEqual(caught.exception.status, 404)
            self.assertNotIn('PRIVATE', str(caught.exception))
        with self.app.store.db:
            self.app.store.db.execute('UPDATE sources SET text=? WHERE id=?',
                                      ('PRIVATE corrupt material', self.source['id']))
        with self.assertRaises(OfficeError) as caught:
            self.read(version)
        self.assertEqual(caught.exception.status, 409)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def cli(self, version, cid=None):
        proc = subprocess.run([sys.executable, '-m', 'pocketchat', 'office',
            '--data-dir', str(self.base / 'workspace'), '--json', 'report', 'review',
            '--conversation', cid or self.cid, '--version', version], cwd=self.base,
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''), 'PYTHONPATH': str(ROOT)}),
            capture_output=True, text=True, timeout=12)
        self.assertEqual(proc.stderr, '')
        return proc.returncode, json.loads(proc.stdout)

    def test_process_cli_without_model_reopens_saved_review(self):
        version = self.save('Saved [S1].')
        expected = self.read(version)
        foreign = self.app.store.create('Foreign')['id']
        self.app.close()
        code, data = self.cli(version)
        self.assertEqual(code, 0, data)
        self.assertEqual(data['result'], expected)
        code, data = self.cli(version, foreign)
        self.assertEqual(code, 2)
        self.assertNotIn('Saved [S1]', json.dumps(data))

    @unittest.skipUnless(SECURE_IO, 'requires native no-follow discovery')
    def test_shared_http_cli_read_has_no_new_run_and_post_is_refused(self):
        version = self.save('Saved [S1].')
        expected = self.read(version)
        before = snapshot(self.app.store)
        server = create_server(self.app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with OfficeConnection(self.app.root) as client:
                self.assertTrue(client.remote)
                self.assertEqual(client.request(self.path(version)), expected)
                with self.assertRaises(OfficeError):
                    client.request(self.path(version), {})
            code, data = self.cli(version)
            self.assertEqual(code, 0, data)
            self.assertEqual(data['result'], expected)
            self.assertEqual(snapshot(self.app.store), before)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
