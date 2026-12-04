"""Exact saved report structure is lossless, owned and rebuildable."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from pocketchat.office import OfficeWorkspace
from pocketchat.office_backup import restore, snapshot
from pocketchat.office_service import OfficeConnection, dispatch
from pocketchat.office_store import MAX_REPLY_BYTES, OfficeError
from pocketchat.office_web import create_server
from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd


class ReportDocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.app = OfficeWorkspace(self.base / 'workspace')
        self.addCleanup(lambda: self.app.close())
        self.cid = self.app.store.create('Report structure')['id']
        self.source = self.app.store.add_source(self.cid, 'notes.md', 'Saved evidence')
        self.counter = 0

    def save(self, content, predecessor=None):
        self.counter += 1
        body = dict(prompt='Draft', intent='report', source_ids=[self.source['id']],
                    revision_id=predecessor)
        body['wire'] = dict(body)
        run = self.app.store.begin(self.cid, 'document-%d' % self.counter, body)
        self.app.store.finish(run['id'], 'completed', content, None)
        return self.app.store.get(self.cid)['artifacts'][0]['id']

    def path(self, version, cid=None):
        return '/api/conversations/%s/artifacts/%s/document' % (cid or self.cid, version)

    def read(self, version):
        status, model, mime, _ = dispatch(self.app, self.path(version), 'GET')
        self.assertEqual(status, 200)
        self.assertEqual(mime, 'application/json')
        return model

    def assert_lossless(self, blocks, content):
        self.assertEqual(''.join(b['text'] for b in blocks), content)
        self.assertEqual(len({b['id'] for b in blocks}), len(blocks))
        cursor = 0
        for block in blocks:
            self.assertEqual(block['start'], cursor)
            self.assertEqual(block['text'], content[block['start']:block['end']])
            cursor = block['end']
        self.assertEqual(cursor, len(content))

    def test_lossless_typed_blocks_unicode_whitespace_and_literal_markup(self):
        content = ('# Weekly 周报 👋\r\n\r\nKeep [S1] and <script>inert()</script>.\r\n'
                   'Same paragraph.\r\n\r\n- First\r\n- Second\r\n\r\n'
                   '| Team | Count |\r\n| --- | ---: |\r\n| A | 12 |\r\n\r\n'
                   '````md\r\n# Not a heading\r\n```\r\n````\r\n  \r\nLast line')
        version = self.save(content)
        model = self.read(version)
        self.assertEqual(model['schema_version'], 'pocketchat-report-document.v1')
        self.assertEqual(model['conversation_id'], self.cid)
        self.assertEqual(model['version_id'], version)
        self.assertIsNone(model['predecessor'])
        self.assertIsNone(model['comparison'])
        self.assertEqual(model['content_sha256'], hashlib.sha256(content.encode()).hexdigest())
        self.assertEqual(model['sources'], self.app.store.artifact(self.cid, version)['sources'])
        self.assert_lossless(model['blocks'], content)
        self.assertEqual([b['kind'] for b in model['blocks']], [
            'heading', 'separator', 'paragraph', 'separator', 'list', 'separator',
            'table', 'separator', 'code', 'separator', 'paragraph'])

    def test_stable_unique_paragraph_table_ids_across_insertion_move_and_noop(self):
        table = '| Item | Value |\n| --- | --- |\n| A | 12 |\n'
        first = '# Heading\n\nKeep [S1].\n\n' + table
        v1 = self.save(first)
        one = self.read(v1)
        second = table + '\nNew paragraph.\n\nKeep [S1].\n\n# Heading\n'
        v2 = self.save(second, v1)
        two = self.read(v2)
        old = {b['text']: b['id'] for b in one['blocks'] if b['kind'] != 'separator'}
        for block in two['blocks']:
            if block['text'] in old:
                self.assertEqual(block['id'], old[block['text']])
        self.assert_lossless(two['blocks'], second)
        v3 = self.save(second, v2)
        three = self.read(v3)
        self.assertEqual(three['blocks'], two['blocks'])
        self.assertTrue(all(c['kind'] == 'equal' for c in three['comparison']['changes']))

    def test_limited_markdown_opaque_cases_and_unclosed_code_are_lossless(self):
        cases = [('####### Opaque\n', ['paragraph']),
                 ('| Escaped \\| pipe | Value |\n| --- | --- |\n', ['paragraph']),
                 ('~~~text\n# Opaque\n~~~\n\nTail', ['code', 'separator', 'paragraph']),
                 ('```text\n# Unclosed\n\n| A | B |\n| --- | --- |', ['code']),
                 ('   \n\t\n中文 👋', ['separator', 'paragraph'])]
        for text, kinds in cases:
            with self.subTest(text=text):
                model = self.read(self.save(text))
                self.assert_lossless(model['blocks'], text)
                self.assertEqual([b['kind'] for b in model['blocks']], kinds)

    def test_ambiguous_duplicates_are_not_guessed_and_deleted_ids_do_not_resurrect(self):
        v1 = self.save('Repeated.\n\nRepeated.\n\nUnique.\n')
        one = self.read(v1)
        v2 = self.save('Repeated.\n\nRepeated.\n\nAdded.\n', v1)
        two = self.read(v2)
        old = {b['id'] for b in one['blocks'] if b['text'] == 'Repeated.\n'}
        new = {b['id'] for b in two['blocks'] if b['text'] == 'Repeated.\n'}
        self.assertTrue(old.isdisjoint(new))
        self.assertEqual(two['comparison']['changes'][0]['kind'], 'equal')
        v3 = self.save('Repeated.\n\nRepeated.\n\nUnique.\n', v2)
        three = self.read(v3)
        old_unique = next(b['id'] for b in one['blocks'] if b['text'] == 'Unique.\n')
        self.assertNotEqual(next(b['id'] for b in three['blocks'] if b['text'] == 'Unique.\n'), old_unique)

    def test_actual_diff_reconstructs_both_versions_with_all_change_kinds(self):
        cases = [('Keep.\n', 'Keep.\n\nAdded.\n', 'insert'),
                 ('Delete.\n\nKeep.\n', 'Keep.\n', 'delete'),
                 ('# Title\n\nOld [S1].\n', '# Title\n\nNew [S1].\n', 'replace'),
                 ('x\r\n', 'x\n', 'replace'),
                 ('Unchanged.\n', 'Unchanged.\n', 'equal')]
        previous = None
        for before, after, kind in cases:
            with self.subTest(kind=kind, before=before):
                v1 = self.save(before, previous)
                v2 = self.save(after, v1)
                model = self.read(v2)
                comparison = model['comparison']
                self.assertEqual(comparison['base_version_id'], v1)
                self.assertEqual(model['predecessor'], v1)
                changes = comparison['changes']
                self.assertIn(kind, [c['kind'] for c in changes])
                self.assertEqual(''.join(b['text'] for c in changes for b in c['before']), before)
                self.assertEqual(''.join(b['text'] for c in changes for b in c['after']), after)
                for change in changes:
                    if change['kind'] == 'equal':
                        self.assertEqual([b['text'] for b in change['before']], [b['text'] for b in change['after']])
                previous = v2

    def test_historical_identity_archive_restart_and_legacy_schema_are_read_only(self):
        v1 = self.save('# First\n\nKeep.\n')
        v2 = self.save('# Second\n\nKeep.\n', v1)
        expected = self.read(v2)
        historical = self.read(v1)
        self.app.store.archive(self.cid, True)
        before = snapshot(self.app.store)
        self.assertEqual(self.read(v2), expected)
        self.assertEqual(snapshot(self.app.store), before)
        self.app.close()
        self.app = OfficeWorkspace(self.base / 'workspace')
        self.assertEqual(self.read(v2), expected)
        self.assertEqual(self.read(v1), historical)
        self.app.store.db.execute('PRAGMA user_version=4')
        self.assertEqual(self.read(v2), expected)
        self.assertEqual(self.app.store.db.execute('PRAGMA user_version').fetchone()[0], 4)

    @unittest.skipUnless(SECURE_IO, 'requires no-follow descriptor I/O')
    def test_backup_restore_rebuilds_identical_structure_without_new_tables(self):
        v1 = self.save('# Version\n\nSame [S1].\n')
        v2 = self.save('# Revision\n\nSame [S1].\n', v1)
        expected = self.read(v2)
        raw = snapshot(self.app.store)
        restore(raw, self.base / 'restored')
        restored = OfficeWorkspace(self.base / 'restored')
        try:
            self.assertEqual(dispatch(restored, self.path(v2), 'GET')[1], expected)
            self.assertEqual(snapshot(restored.store), raw)
        finally:
            restored.close()

    def test_foreign_missing_and_corrupt_ancestry_refuse_without_disclosing_body(self):
        version = self.save('PRIVATE-BODY [S1]')
        foreign = self.app.store.create('Other')['id']
        for path in (self.path(version, foreign), self.path('f'*32)):
            with self.subTest(path=path), self.assertRaises(OfficeError) as error:
                dispatch(self.app, path, 'GET')
            self.assertEqual(error.exception.status, 404)
            self.assertNotIn('PRIVATE-BODY', str(error.exception))
        for prior in (version, 'f'*32):
            with self.app.store.db:
                self.app.store.db.execute('UPDATE artifacts SET predecessor=? WHERE id=?', (prior, version))
            with self.subTest(prior=prior), self.assertRaises(OfficeError) as error:
                self.read(version)
            self.assertNotIn('PRIVATE-BODY', str(error.exception))
        run = self.app.store.begin(foreign, 'foreign-document', dict(
            prompt='Draft', intent='report', source_ids=[], revision_id=None))
        self.app.store.finish(run['id'], 'completed', 'PRIVATE-FOREIGN', None)
        foreign_version = self.app.store.get(foreign)['artifacts'][0]['id']
        with self.app.store.db:
            self.app.store.db.execute('UPDATE artifacts SET predecessor=? WHERE id=?', (foreign_version, version))
        with self.assertRaises(OfficeError) as error:
            self.read(version)
        self.assertEqual(error.exception.status, 404)
        self.assertNotIn('PRIVATE-FOREIGN', str(error.exception))

    def test_block_limit_refuses_without_truncating_original_preview_or_export(self):
        version = self.save('Paragraph.\n\n'*1025)
        with self.assertRaises(OfficeError) as error:
            self.read(version)
        self.assertEqual(error.exception.status, 413)
        self.assertIn('budget', str(error.exception).lower())
        original = self.app.store.artifact(self.cid, version)
        self.assertEqual(dispatch(self.app, self.path(version).replace('/document', '/view'), 'GET')[1], original)
        self.assertIn(original['content'].encode(), dispatch(self.app, self.path(version).replace('/document', '/md'), 'GET')[1])

    def test_ancestry_and_cumulative_byte_budgets_are_bounded(self):
        version = self.save('Saved')
        template = self.app.store.artifact(self.cid, version)
        for count, size in [(257, 1), (65, MAX_REPLY_BYTES)]:
            with self.subTest(count=count, size=size):
                def ancestor(cid, aid):
                    index = int(aid)
                    return dict(template, id=aid, predecessor=str(index-1) if index else None, content='x'*size)
                with patch.object(self.app.store, 'artifact', side_effect=ancestor):
                    with self.assertRaises(OfficeError) as error:
                        self.read(str(count-1))
                self.assertEqual(error.exception.status, 413)
                self.assertIn('budget', str(error.exception).lower())

    def test_exact_budget_boundaries_are_inclusive(self):
        version = self.save('Paragraph.\n\n'*1024)
        self.assertEqual(len(self.read(version)['blocks']), 2048)
        template = self.app.store.artifact(self.cid, version)
        for count, size in [(256, 1), (64, MAX_REPLY_BYTES)]:
            with self.subTest(count=count, size=size):
                def ancestor(cid, aid):
                    index = int(aid)
                    return dict(template, id=aid, predecessor=str(index-1) if index else None, content='x'*size)
                with patch.object(self.app.store, 'artifact', side_effect=ancestor):
                    self.assertEqual(self.read(str(count-1))['version_id'], str(count-1))

    def test_pending_and_failed_attempts_cannot_be_inspected_as_saved_versions(self):
        version = self.save('Keep saved draft.')
        expected = self.read(version)
        body = dict(prompt='Revise', intent='report', source_ids=[], revision_id=version)
        run = self.app.store.begin(self.cid, 'pending-document', body)
        self.assertEqual(self.read(version), expected)
        with self.assertRaises(OfficeError):
            self.read(run['id'])
        self.app.store.finish(run['id'], 'failed', '', 'Owned fixture failure')
        with self.assertRaises(OfficeError):
            self.read(run['id'])
        self.assertEqual(self.read(version), expected)

    def cli(self, *args, root=None):
        proc = subprocess.run([sys.executable, '-m', 'pocketchat', 'office', '--data-dir',
                               str(root or self.base / 'workspace'), '--json', *args],
                              cwd=self.base, env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                  'PYTHONPATH': str(ROOT)}), capture_output=True, text=True, timeout=12)
        self.assertEqual(proc.stderr, '', proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result['schema_version'], 'pocketchat-office-cli.v1')
        return proc.returncode, result

    def test_cli_inspect_without_model_config_reopens_exact_version_and_refuses_foreign(self):
        v1 = self.save('# Draft\n\nKeep [S1].\n')
        v2 = self.save('# Changed\n\nKeep [S1].\n', v1)
        expected = self.read(v2)
        foreign = self.app.store.create('Foreign')['id']
        self.app.close()
        for _ in range(2):
            code, result = self.cli('report', 'inspect', '--conversation', self.cid, '--version', v2)
            self.assertEqual(code, 0, result)
            self.assertEqual(result['result'], expected)
        code, rejected = self.cli('report', 'inspect', '--conversation', foreign, '--version', v2)
        self.assertEqual(code, 2)
        self.assertFalse(rejected['ok'])
        self.assertNotIn('Keep [S1]', json.dumps(rejected))

    @unittest.skipUnless(SECURE_IO, 'requires native discovery no-follow I/O')
    def test_shared_http_and_cli_reads_use_same_owner_and_add_no_run(self):
        version = self.save('# Saved\n\nRead without sending.\n')
        expected = self.read(version)
        before = self.app.store.get(self.cid)
        server = create_server(self.app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with OfficeConnection(self.app.root) as client:
                self.assertTrue(client.remote)
                self.assertEqual(client.request(self.path(version)), expected)
                with self.assertRaises(OfficeError):
                    client.request(self.path(version, self.app.store.create('Other')['id']))
            code, result = self.cli('report', 'inspect', '--conversation', self.cid, '--version', version)
            self.assertEqual(code, 0, result)
            self.assertEqual(result['result'], expected)
            self.assertEqual(self.app.store.get(self.cid), before)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
