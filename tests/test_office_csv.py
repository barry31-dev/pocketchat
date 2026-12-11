"""Bounded owned CSV reads with exact text and explicit selection."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from pocketchat.office import OfficeWorkspace
from pocketchat.office_backup import restore, snapshot
from pocketchat.office_service import dispatch
from pocketchat.office_store import OfficeError
from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd


class CsvPreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.app = OfficeWorkspace(self.base / 'workspace')
        self.addCleanup(lambda: self.app.close())
        self.cid = self.app.store.create('CSV workbench')['id']

    def source(self, text, name='table.csv'):
        return self.app.store.add_source(self.cid, name, text)

    def read(self, source, body=None, cid=None):
        path = '/api/conversations/%s/sources/%s/csv' % (cid or self.cid, source['id'])
        status, data, mime, _ = dispatch(self.app, path, 'GET' if body is None else 'POST', body)
        self.assertEqual((status, mime), (200, 'application/json'))
        return data

    def test_exact_bom_quotes_newlines_text_and_original_logical_rows(self):
        text = '\ufeffID,Name,Note\r\n001, Ada ,"two\r\nlines"\r\n002,Bob,"a,b and ""quote"""\r\n'
        source = self.source(text)
        before = snapshot(self.app.store)
        data = self.read(source)
        self.assertEqual(data['schema_version'], 'pocketchat-csv-preview.v1')
        self.assertEqual(data['source'], dict(id=source['id'], conversation_id=self.cid,
            name='table.csv', sha256=hashlib.sha256(text.encode()).hexdigest(), citation='S1'))
        self.assertTrue(data['bom'])
        self.assertEqual(data['headers'], ['ID', 'Name', 'Note'])
        self.assertEqual(data['rows'], [dict(row_number=2, values=['001', ' Ada ', 'two\r\nlines']),
            dict(row_number=3, values=['002', 'Bob', 'a,b and "quote"'])])
        self.assertEqual(data['total_rows'], 2)
        self.assertEqual(data['selection'], dict(columns=[0, 1, 2], row_start=1, row_end=2))
        self.assertEqual(data['types'], ['text', 'text', 'text'])
        self.assertEqual(snapshot(self.app.store), before)
        self.assertEqual(self.app.store.get(self.cid)['runs'], [])

    def test_explicit_selection_preserves_column_order_and_source(self):
        source = self.source('ID,Team,Amount\n001,A,10.10\n002,B,\n003,A,-2\n')
        body = dict(source_sha256=source['sha256'], columns=[2, 0], row_start=2, row_end=3)
        data = self.read(source, body)
        self.assertEqual(data['headers'], ['Amount', 'ID'])
        self.assertEqual(data['rows'], [dict(row_number=3, values=['', '002']),
            dict(row_number=4, values=['-2', '003'])])
        self.assertEqual(data['selection'], {k: v for k, v in body.items() if k != 'source_sha256'})
        self.assertEqual(self.app.store.source(self.cid, source['id'])['text'],
                         'ID,Team,Amount\n001,A,10.10\n002,B,\n003,A,-2\n')
        self.assertEqual(self.read(source)['headers'], ['ID', 'Team', 'Amount'])

    def test_empty_table_case_and_space_sensitive_headers(self):
        data = self.read(self.source('ID,id, ID\n'))
        self.assertEqual(data['headers'], ['ID', 'id', ' ID'])
        self.assertEqual(data['rows'], [])
        self.assertEqual(data['selection'], dict(columns=[0, 1, 2], row_start=1, row_end=0))
        self.assertEqual(self.read(self.source('ID,\ufeff\n'))['headers'], ['ID', '\ufeff'])

    def test_invalid_tables_refuse_with_content_free_logical_location(self):
        cases = [
            ('PRIVATE,PRIVATE\n1,2', 'row 1, column 2'),
            ('PRIVATE, \n1,2', 'row 1, column 2'),
            ('A,B\n"PRIVATE\nmultiline",x\nPRIVATE', 'row 3, column 2'),
            ('A,B\nPRIVATE,x,y', 'row 2, column 3'),
            ('A,B\n\n', 'row 2, column 1'),
            ('A\n"PRIVATE', 'row 2'),
            ('A\nPRI"VATE', 'row 2, column 1'),
            (','.join('c%d' % i for i in range(33)), 'column 33'),
            ('A\n' + 'x' * 2049, 'row 2, column 1'),
            ('A\n' + 'x\n' * 2001, 'row 2002'),
        ]
        for text, location in cases:
            with self.subTest(location=location):
                source = self.source(text)
                with self.assertRaises(OfficeError) as caught:
                    self.read(source)
                self.assertIn(location, str(caught.exception))
                self.assertNotIn('PRIVATE', str(caught.exception))

    def test_exact_limits_and_source_integrity(self):
        for text, count, width in [('A\n' + 'x\n' * 2000, 2000, 1),
                (','.join('c%d' % i for i in range(32)) + '\n' + ','.join(['x'] * 32), 1, 32),
                ('A\n' + '\U0001f642' * 2048, 1, 1)]:
            data = self.read(self.source(text))
            self.assertEqual((data['total_rows'], data['total_columns']), (count, width))
        source = self.source('A\nx')
        with self.app.store.db:
            self.app.store.db.execute('UPDATE sources SET text=? WHERE id=?', ('PRIVATE corrupt', source['id']))
        with self.assertRaises(OfficeError) as caught:
            self.read(source)
        self.assertEqual(caught.exception.status, 409)
        self.assertNotIn('PRIVATE', str(caught.exception))

    def test_selection_and_ownership_refusal(self):
        source = self.source('A,B\nx,y\n')
        body = dict(source_sha256=source['sha256'], columns=[0], row_start=1, row_end=1)
        bad = [dict(body, source_sha256='0' * 64), dict(body, columns=[]),
            dict(body, columns=[0, 0]), dict(body, columns=[True]), dict(body, columns=[2]),
            dict(body, row_start=0), dict(body, row_end=2), dict(body, row_start=True),
            dict(body, sql='SELECT *'), {'columns': [0]}]
        before = snapshot(self.app.store)
        for invalid in bad:
            with self.subTest(invalid=invalid), self.assertRaises(OfficeError):
                self.read(source, invalid)
        self.assertEqual(snapshot(self.app.store), before)
        foreign = self.app.store.create('Foreign')['id']
        with self.assertRaises(OfficeError) as caught:
            self.read(source, cid=foreign)
        self.assertEqual(caught.exception.status, 404)
        with self.assertRaises(OfficeError):
            self.read(self.source('A\nx', 'plain.txt'))

    @unittest.skipUnless(SECURE_IO, 'requires no-follow backup restore I/O')
    def test_archive_restart_and_new_directory_restore_keep_selection(self):
        source = self.source('A,B\nx,y\nz,w')
        body = dict(source_sha256=source['sha256'], columns=[1], row_start=2, row_end=2)
        expected = self.read(source, body)
        self.app.store.archive(self.cid, True)
        raw = snapshot(self.app.store)
        self.app.close()
        self.app = OfficeWorkspace(self.base / 'workspace')
        self.assertEqual(self.read(source, body), expected)
        restore(raw, self.base / 'restored')
        restored = OfficeWorkspace(self.base / 'restored')
        try:
            path = '/api/conversations/%s/sources/%s/csv' % (self.cid, source['id'])
            self.assertEqual(dispatch(restored, path, 'POST', body)[1], expected)
            self.assertEqual(snapshot(restored.store), raw)
        finally:
            restored.close()

    def test_real_cli_selects_saved_source_without_model(self):
        source = self.source('ID,Amount\n001,10.10\n002,-5')
        expected = self.read(source, dict(source_sha256=source['sha256'],
            columns=[1], row_start=2, row_end=2))
        self.app.close()
        proc = subprocess.run([sys.executable, '-m', 'pocketchat', 'office',
            '--data-dir', str(self.base / 'workspace'), '--json', 'csv', 'preview',
            '--conversation', self.cid, '--source', source['id'], '--source-sha256', source['sha256'],
            '--column', '1', '--row-start', '2', '--row-end', '2'], cwd=self.base,
            env=subprocess_environment({'PATH': os.environ.get('PATH', ''), 'PYTHONPATH': str(ROOT)}),
            capture_output=True, text=True, timeout=12)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, '')
        self.assertEqual(json.loads(proc.stdout)['result'], expected)
