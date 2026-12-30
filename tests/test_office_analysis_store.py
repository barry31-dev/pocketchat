"""Immutable local analyses, content-bound recovery and safe export boundaries."""
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pocketchat.office import OfficeWorkspace
from pocketchat.office_backup import restore, snapshot, validate
from pocketchat.office_service import dispatch
from pocketchat.office_store import OfficeError, encoded
from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = (hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY') and
             all(fn in os.supports_dir_fd for fn in (os.open, os.mkdir, os.unlink, os.rmdir)))
T01 = 'Group,Amount\nA,10.10\nA,20.20\nB,5.00\nB,\nA,10.10\nB,15.00\n'


@unittest.skipUnless(SECURE_IO, 'requires durable no-follow backup and restore I/O')
class AnalysisStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / 'office'
        self.app = OfficeWorkspace(self.root)
        self.addCleanup(lambda: self.app.close())
        self.cid = self.app.store.create('Known answer')['id']
        self.source = self.app.store.add_source(self.cid, 'numbers.csv', T01)

    def call(self, suffix, body=None, cid=None):
        path = '/api/conversations/' + (cid or self.cid) + suffix
        return dispatch(self.app, path, 'GET' if body is None else 'POST', body)[1]

    def upgrade(self):
        return dispatch(self.app, '/api/analysis-upgrade', 'POST', {})[1]

    def body(self, **changes):
        value = dict(request_id='analysis-known-answer', source_id=self.source['id'],
            selection=dict(source_sha256=self.source['sha256'], columns=[0, 1], row_start=1, row_end=6),
            types=['text', 'decimal'], steps=[dict(op='deduplicate', columns=[0, 1]),
                dict(op='group', columns=[0], value_column=1)],
            chart=dict(kind='bar', x=0, y=3, unit='USD'))
        value.update(changes)
        return value

    def test_schema_five_requires_explicit_upgrade_without_model_or_result(self):
        before = snapshot(self.app.store)
        with self.assertRaisesRegex(OfficeError, 'upgrade|Upgrade') as caught:
            self.call('/analyses', self.body())
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(snapshot(self.app.store), before)

    def test_upgrade_validates_durable_backup_and_is_idempotent(self):
        before = snapshot(self.app.store)
        result = self.upgrade()
        self.assertEqual((result['database_version'], result['upgraded']), (7, True))
        backup = self.root / result['backup']
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual(hashlib.sha256(before).hexdigest(), result['sha256'])
        self.assertEqual(validate(backup.read_bytes())['database_version'], 5)
        self.assertEqual(self.upgrade(), dict(database_version=7, upgraded=False))
        self.assertEqual(dispatch(self.app, '/api/report-upgrade', 'POST', {})[1],
                         dict(database_version=7, upgraded=False))

    def test_upgrade_io_failure_and_active_run_leave_original_schema(self):
        before = snapshot(self.app.store)
        with patch('pocketchat.office_backup.os.supports_dir_fd', set()):
            with self.assertRaisesRegex(OfficeError, 'no-follow'):
                self.upgrade()
        self.assertEqual(snapshot(self.app.store), before)
        payload = dict(prompt='Do not send', intent='chat', source_ids=[], revision_id=None)
        run = self.app.store.begin(self.cid, 'active-before-upgrade', payload)
        with self.assertRaisesRegex(OfficeError, 'active|running|Wait'):
            self.upgrade()
        self.assertEqual(self.app.store.db.execute('PRAGMA user_version').fetchone()[0], 5)
        self.app.store.finish(run['id'], 'cancelled', '', 'Synthetic stop')

    def test_known_answer_is_saved_without_model_and_exact_replay_reads_original(self):
        self.upgrade()
        record = self.call('/analyses', self.body())
        doc = record['document']
        self.assertEqual(record['conversation_id'], self.cid)
        self.assertEqual(doc['table']['headers'], ['Group: Group', 'Rows', 'Valid numbers', 'Sum', 'Mean'])
        self.assertEqual([row['values'] for row in doc['table']['rows']],
                         [['A', '2', '2', '30.30', '15.150000'], ['B', '3', '2', '20.00', '10.000000']])
        self.assertEqual(doc['input']['source']['sha256'], self.source['sha256'])
        self.assertEqual(self.call('/analyses', self.body()), record)
        self.assertEqual(self.call('/analysis-requests/' + record['request_id']), record)
        self.assertEqual(self.call('/analyses/' + record['id']), record)
        self.assertEqual(self.app.store.get(self.cid)['runs'], [])
        self.assertEqual(self.app.store.source(self.cid, self.source['id'])['text'], T01)
        self.assertEqual(len(self.app.store.get(self.cid)['analyses']), 1)
        with self.assertRaisesRegex(OfficeError, 'bound|different') as caught:
            self.call('/analyses', self.body(chart=None))
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(self.call('/analyses/' + record['id']), record)

    def test_failures_and_interruption_do_not_save_partial_results(self):
        self.upgrade()
        before = snapshot(self.app.store)
        for body in [self.body(sql='SELECT'), self.body(types=['decimal']),
                     self.body(selection=dict(self.body()['selection'], source_sha256='0'*64)),
                     self.body(steps=[dict(op='filter', column=1, comparison='eq', value='PRIVATE invalid')])]:
            with self.subTest(body=body), self.assertRaises(OfficeError):
                self.call('/analyses', body)
        with patch('pocketchat.office_analysis.analyze', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.call('/analyses', self.body())
        self.assertEqual(snapshot(self.app.store), before)
        with self.assertRaises(OfficeError) as caught:
            self.call('/analysis-requests/analysis-known-answer')
        self.assertEqual(caught.exception.status, 404)

    def test_archive_foreign_identity_and_restart_recovery(self):
        self.upgrade()
        record = self.call('/analyses', self.body())
        foreign = self.app.store.create('Foreign')['id']
        for suffix in ('/analyses/' + record['id'], '/analysis-requests/' + record['request_id']):
            with self.assertRaises(OfficeError) as caught:
                self.call(suffix, cid=foreign)
            self.assertEqual(caught.exception.status, 404)
        with self.assertRaises(OfficeError):
            self.call('/analyses', self.body(request_id='foreign-source'), cid=foreign)
        self.app.store.archive(self.cid, True)
        self.assertEqual(self.call('/analyses', self.body()), record)
        with self.assertRaisesRegex(OfficeError, 'archived|Archived'):
            self.call('/analyses', self.body(request_id='archived-write'))
        self.app.close()
        self.app = OfficeWorkspace(self.root)
        self.assertEqual(self.call('/analysis-requests/' + record['request_id']), record)
        self.app.store.archive(self.cid, False)
        newer = self.call('/analyses', self.body(request_id='explicit-new-result', chart=None))
        self.assertNotEqual(newer['id'], record['id'])
        self.assertEqual(self.call('/analyses/' + record['id']), record)

    def test_backup_new_directory_restore_and_recomputed_integrity(self):
        self.upgrade()
        record = self.call('/analyses', self.body())
        raw = snapshot(self.app.store)
        data = validate(raw)
        self.assertEqual(data['database_version'], 7)
        restore(raw, self.base / 'restored')
        restored = OfficeWorkspace(self.base / 'restored')
        try:
            path = '/api/conversations/' + self.cid + '/analyses/' + record['id']
            self.assertEqual(dispatch(restored, path, 'GET')[1], record)
            self.assertEqual(snapshot(restored.store), raw)
        finally:
            restored.close()
        with self.assertRaisesRegex(OfficeError, 'already exists'):
            restore(raw, self.base / 'restored')
        forged = json.loads(raw)
        row = forged['data']['tables']['analyses'][0]
        doc = json.loads(row['document'])
        doc['table']['rows'][0]['values'][3] = '999.99'
        doc['output_sha256'] = hashlib.sha256(encoded(dict(table=doc['table'], summary=doc['summary'])).encode()).hexdigest()
        row['document'] = encoded(doc)
        forged['sha256'] = hashlib.sha256(encoded(forged['data']).encode()).hexdigest()
        with self.assertRaises(OfficeError):
            validate(encoded(forged).encode())

    def test_safe_export_previews_exact_affected_text_and_retains_negative_decimal(self):
        self.upgrade()
        text = '+Text,Amount,Note\n=1+2,-5,plain\n  @SUM(A1),2,"\tvalue"\n-9,0,normal\n'
        source = self.app.store.add_source(self.cid, 'formula-like.csv', text)
        body = dict(request_id='safe-export', source_id=source['id'],
            selection=dict(source_sha256=source['sha256'], columns=[0, 1, 2], row_start=1, row_end=3),
            types=['text', 'decimal', 'text'], steps=[], chart=None)
        record = self.call('/analyses', body)
        path = '/analyses/' + record['id']
        before = snapshot(self.app.store)
        preview = self.call(path + '/export-preview')
        self.assertEqual(preview['policy'], 'office-safe-csv.v1')
        self.assertEqual(preview['escaped_cells'], 5)
        self.assertEqual([(c['row'], c['column']) for c in preview['affected']],
                         [(1, 1), (2, 1), (3, 1), (3, 3), (4, 1)])
        with self.assertRaisesRegex(OfficeError, 'confirmation|Confirmation'):
            self.call(path + '/csv', dict(confirmation='0'*64))
        raw = self.call(path + '/csv', dict(confirmation=preview['confirmation']))
        cells = list(csv.reader(io.StringIO(raw.decode('utf-8'), newline='')))
        self.assertEqual(cells[0], ["'+Text", 'Amount', 'Note'])
        self.assertEqual(cells[1], ["'=1+2", '-5', 'plain'])
        self.assertEqual(cells[2], ["'  @SUM(A1)", '2', "'\tvalue"])
        self.assertEqual(cells[3], ["'-9", '0', 'normal'])
        self.assertEqual(snapshot(self.app.store), before)
        self.assertEqual(self.app.store.source(self.cid, source['id'])['text'], text)

    def test_chart_read_uses_saved_result_and_unknown_paths_refuse(self):
        self.upgrade()
        record = self.call('/analyses', self.body())
        path = '/api/conversations/' + self.cid + '/analyses/' + record['id']
        status, raw, mime, headers = dispatch(self.app, path + '/svg', 'GET')
        self.assertEqual((status, mime), (200, 'image/svg+xml; charset=utf-8'))
        self.assertIn(b'<svg', raw)
        self.assertEqual(headers['X-Content-SHA256'], hashlib.sha256(raw).hexdigest())
        with self.assertRaises(OfficeError):
            dispatch(self.app, path + '/delete', 'POST', {})

    def test_real_cli_run_reopens_receipt_and_exports_create_only(self):
        self.app.close()
        def cli(*args):
            return subprocess.run([sys.executable, '-m', 'pocketchat', 'office',
                '--data-dir', str(self.root), '--json', *args], cwd=self.base,
                env=subprocess_environment({'PATH': os.environ.get('PATH', ''), 'PYTHONPATH': str(ROOT)}),
                capture_output=True, text=True, timeout=15)
        upgraded = cli('upgrade', '--analyses')
        self.assertEqual(upgraded.returncode, 0, upgraded.stdout + upgraded.stderr)
        body = self.body()
        args = ['csv', 'run', '--conversation', self.cid, '--source', self.source['id'],
            '--source-sha256', self.source['sha256'], '--column', '0', '--column', '1',
            '--row-start', '1', '--row-end', '6', '--types', 'text,decimal',
            '--step-json', encoded(body['steps'][0]), '--step-json', encoded(body['steps'][1]),
            '--request-id', body['request_id']]
        process = cli(*args)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        record = json.loads(process.stdout)['result']
        reopened = cli('csv', 'recover', '--conversation', self.cid, '--request-id', body['request_id'])
        self.assertEqual(reopened.returncode, 0, reopened.stdout + reopened.stderr)
        self.assertEqual(json.loads(reopened.stdout)['result'], record)
        preview = cli('csv', 'export-preview', '--conversation', self.cid, '--result', record['id'])
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        confirmation = json.loads(preview.stdout)['result']['confirmation']
        out = self.base / 'result.csv'
        args = ['csv', 'export', '--conversation', self.cid, '--result', record['id'],
                '--format', 'csv', '--confirmation', confirmation, '--out', str(out)]
        exported = cli(*args)
        self.assertEqual(exported.returncode, 0, exported.stdout + exported.stderr)
        original = out.read_bytes()
        self.assertIn(b'30.30', original)
        again = cli(*args)
        self.assertNotEqual(again.returncode, 0)
        self.assertEqual(out.read_bytes(), original)

    def test_saved_request_closed_shape_and_duplicate_json_keys_refuse(self):
        self.upgrade()
        record = self.call('/analyses', self.body())
        original = self.app.store.db.execute('SELECT request FROM analyses WHERE id=?', (record['id'],)).fetchone()[0]
        request = json.loads(original)
        malformed = [encoded(dict(request, request_id=record['request_id'])),
                     original[:-1] + ',"types":["text","decimal"]}']
        for raw in malformed:
            with self.subTest(raw=raw):
                with self.app.store.db:
                    self.app.store.db.execute('UPDATE analyses SET request=? WHERE id=?', (raw, record['id']))
                with self.assertRaises(OfficeError):
                    self.call('/analyses/' + record['id'])
        with self.app.store.db:
            self.app.store.db.execute('UPDATE analyses SET request=? WHERE id=?', (original, record['id']))

    def test_schema_seven_missing_analysis_table_refuses_on_open(self):
        self.upgrade()
        with self.app.store.db:
            self.app.store.db.execute('DROP TABLE analyses')
        self.app.close()
        with self.assertRaisesRegex(OfficeError, 'analysis|analyses|schema'):
            OfficeWorkspace(self.root)

    def test_upgrade_transaction_failure_preserves_version_and_leaves_backup(self):
        from pocketchat.office_analysis_store import create_analysis_schema
        before = snapshot(self.app.store)
        def fail_after_ddl(db):
            create_analysis_schema(db)
            raise RuntimeError('Synthetic upgrade interruption')
        with patch('pocketchat.office_analysis_store.create_analysis_schema', side_effect=fail_after_ddl):
            with self.assertRaises(RuntimeError):
                self.upgrade()
        self.assertEqual(snapshot(self.app.store), before)
        self.assertIsNone(self.app.store.db.execute("SELECT name FROM sqlite_master WHERE name='analyses'").fetchone())
        backups = list(self.root.glob('office-v5-before-csv-analyses-*.json'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), before)
