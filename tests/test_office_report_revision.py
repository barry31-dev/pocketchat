"""Targeted model fragments assemble immutable reports with exact untouched spans."""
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

from pocketchat.config import load_config, profile_config
from pocketchat.office import OfficeWorkspace
from pocketchat.office_report import report_document
from pocketchat.office_service import dispatch
from pocketchat.office_store import MAX_REPLY_BYTES, OfficeError
from tests._helpers import subprocess_environment
from tests.test_session import FakeContextAdapter, text_response

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = (hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY') and
             all(fn in os.supports_dir_fd for fn in (os.open, os.mkdir, os.unlink, os.rmdir)))


class ReportRevisionTests(unittest.TestCase):
    def setUp(self):
        evidence = os.environ.get('OFFICE_REPORT_TARGET_OUTPUT')
        if evidence:
            Path(evidence).mkdir(parents=True, exist_ok=True)
            self.base = Path(tempfile.mkdtemp(prefix=self._testMethodName + '-', dir=evidence)).resolve()
        else:
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.base = Path(temporary.name).resolve()
        self.root = self.base / 'office'
        self.config = profile_config(load_config(ROOT / 'examples/config.json'))
        self.config.update(requires_api_key=False, api_key_env='OFFICE_TARGET_UNUSED_KEY')
        self.adapter = FakeContextAdapter([text_response('Replacement [S1]\r\n')])
        self.config['provider_adapter'] = self.adapter
        self.app = OfficeWorkspace(self.root, self.config)
        self.addCleanup(lambda: self.app.close())
        self.cid = self.app.store.create('Scoped writing')['id']
        self.source = self.app.store.add_source(self.cid, 'evidence.md', 'Retain original evidence.')
        self.original = '# Original 周报\r\n\r\nKeep 👋 [S1].\r\n\r\nChange this block.\r\n\r\nKeep the final citation [S1].\r\n'
        self.version = self.save(self.original, 'target-original')
        self.block = next(b for b in report_document(self.app.store, self.cid, self.version)['blocks']
                          if b['text'].startswith('Change'))
        self.target = dict(schema_version='pocketchat-report-target.v1', version_id=self.version,
                           block_id=self.block['id'], content_sha256=hashlib.sha256(self.original.encode()).hexdigest(),
                           block_sha256=hashlib.sha256(self.block['text'].encode()).hexdigest())
        self.cli_calls = 0

    def save(self, content, request_id, predecessor=None):
        payload = dict(prompt='Report', intent='report', source_ids=[self.source['id']], revision_id=predecessor)
        payload['wire'] = dict(payload)
        run = self.app.store.begin(self.cid, request_id, payload)
        self.app.store.finish(run['id'], 'completed', content, None)
        return self.app.store.get(self.cid)['artifacts'][0]['id']

    def body(self, request_id='target-request', **changes):
        body = dict(prompt='Revise only the selected block.', intent='report', source_ids=[],
                    revision_id=self.version, report_target=dict(self.target), request_id=request_id, consent=True)
        body.update(changes)
        return body

    def upgrade(self):
        if not SECURE_IO:
            self.skipTest('requires no-follow directory descriptors for durable upgrade')
        status, result, _, _ = dispatch(self.app, '/api/report-upgrade', 'POST', {})
        self.assertEqual(status, 200)
        self.assertEqual(result['database_version'], 6)
        return result

    def complete(self, body=None):
        body = body or self.body()
        proof = self.app.preview(self.cid, body)['confirmation']
        run = self.app.submit_confirmed(self.cid, body, proof)
        self.app.wait(run['id'], 5)
        return self.app.status(run['id']), proof

    def artifact_for(self, run):
        saved = next(a for a in self.app.store.get(self.cid)['artifacts'] if a['run_id'] == run['id'])
        return self.app.store.artifact(self.cid, saved['id'])

    def test_schema_five_target_write_names_explicit_upgrade_without_sending(self):
        with self.assertRaises(OfficeError) as caught:
            self.app.preview(self.cid, self.body())
        self.assertEqual(caught.exception.status, 409)
        self.assertRegex(str(caught.exception), 'upgrade|Upgrade')
        self.assertEqual(self.adapter.calls, [])
        self.assertEqual(len(self.app.store.get(self.cid)['runs']), 1)

    def test_unsupported_upgrade_refuses_without_changing_workspace_or_sending(self):
        from pocketchat.office_backup import snapshot
        before = snapshot(self.app.store)
        with patch('pocketchat.office_backup.os.supports_dir_fd', set()):
            with self.assertRaisesRegex(OfficeError, 'no-follow'):
                dispatch(self.app, '/api/report-upgrade', 'POST', {})
        self.assertEqual(snapshot(self.app.store), before)
        self.assertEqual(self.app.store.db.execute('PRAGMA user_version').fetchone()[0], 5)
        self.assertEqual(self.adapter.calls, [])

    def test_unconfirmed_target_cannot_send_on_plain_run_route(self):
        self.upgrade()
        with self.assertRaisesRegex(OfficeError, 'preview|confirmation|confirm'):
            self.app.submit(self.cid, self.body())
        self.assertEqual(self.adapter.calls, [])
        self.assertEqual(len(self.app.store.get(self.cid)['runs']), 1)

    def test_preview_binds_exact_fragment_operation_and_project_context(self):
        from pocketchat.office_context import read_project_metadata, update_project_metadata
        self.upgrade()
        project = read_project_metadata(self.app.store)
        update_project_metadata(self.app.store, project['project_id'],
                                instruction_revision=project['instruction_revision'],
                                instructions='Preserve the evidence labels.')
        body = self.body()
        preview = self.app.preview(self.cid, body)
        envelope = json.loads(preview['message'].split(chr(10), 1)[1])
        self.assertEqual(envelope['report_target'], dict(descriptor=self.target, block=self.block['text']))
        self.assertEqual(envelope['previous_report']['content'], self.original)
        self.assertEqual(preview['source_ids'], [self.source['id']])
        self.assertIn('Preserve the evidence labels.', json.dumps(preview['prepared_payload']))
        self.assertIn('return only replacement text', json.dumps(preview['prepared_payload']))
        self.assertEqual(self.adapter.calls, [])
        for changed in (dict(self.target, block_sha256='0'*64),
                        dict(self.target, content_sha256='0'*64),
                        dict(self.target, version_id='f'*32),
                        dict(self.target, block_id='b_' + 'f'*64),
                        dict(self.target, start=0), None):
            with self.subTest(target=changed), self.assertRaises(OfficeError):
                self.app.preview(self.cid, dict(body, report_target=changed))
        separator = next(b for b in report_document(self.app.store, self.cid, self.version)['blocks']
                         if b['kind'] == 'separator')
        with self.assertRaises(OfficeError):
            self.app.preview(self.cid, dict(body, report_target=dict(self.target,
                block_id=separator['id'], block_sha256=hashlib.sha256(separator['text'].encode()).hexdigest())))
        for changed in (dict(intent='chat'), dict(revision_id=None), dict(branch_from='a'*32)):
            with self.subTest(fields=changed), self.assertRaises(OfficeError):
                self.app.preview(self.cid, dict(body, **changed))
        self.app.config['model'] = 'changed-model'
        with self.assertRaisesRegex(OfficeError, 'changed'):
            self.app.submit_confirmed(self.cid, body, preview['confirmation'])
        self.assertEqual(self.adapter.calls, [])

    def test_fragment_receipt_and_exact_full_report_survive_restart_and_backup(self):
        from pocketchat.office_backup import snapshot, restore
        self.upgrade()
        body = self.body()
        run, proof = self.complete(body)
        self.assertEqual(run['status'], 'completed', run)
        self.assertEqual(run['reply'], 'Replacement [S1]\r\n')
        artifact = self.artifact_for(run)
        expected = self.original[:self.block['start']] + run['reply'] + self.original[self.block['end']:]
        self.assertEqual(artifact['content'].encode('utf-8'), expected.encode('utf-8'))
        self.assertNotEqual(artifact['content'], run['reply'])
        self.assertEqual(artifact['sources'], self.app.store.artifact(self.cid, self.version)['sources'])
        self.assertEqual(self.app.store.artifact(self.cid, self.version)['content'], self.original)
        messages = self.app.store.get(self.cid)['messages']
        self.assertEqual(messages[-1]['content'], run['reply'])
        self.assertEqual(self.app.store.history(self.cid)[-1]['content'], run['reply'])
        self.assertEqual(self.adapter.calls[0], run['request']['prepared_context']['messages'])
        document = report_document(self.app.store, self.cid, artifact['id'])
        self.assertEqual(document['predecessor'], self.version)
        self.assertIn('replace', [change['kind'] for change in document['comparison']['changes']])
        raw = snapshot(self.app.store)
        self.assertEqual(json.loads(raw)['schema_version'], 'pocketchat-office-backup.v3')
        self.app.close()
        self.app = OfficeWorkspace(self.root, self.config)
        self.app.config['model'] = 'different-after-restart'
        recovered = self.app.submit_confirmed(self.cid, body, proof)
        self.assertEqual(recovered['id'], run['id'])
        self.assertEqual(recovered['reply'], run['reply'])
        self.assertEqual(snapshot(self.app.store), raw)
        self.assertEqual(len(self.adapter.calls), 1)
        restore(raw, self.base / 'restored')
        restored = OfficeWorkspace(self.base / 'restored')
        try:
            self.assertEqual(restored.store.artifact(self.cid, artifact['id'])['content'], expected)
            self.assertEqual(restored.submit_confirmed(self.cid, body, proof)['id'], run['id'])
            self.assertEqual(snapshot(restored.store), raw)
        finally:
            restored.close()

    @unittest.skipUnless(SECURE_IO, 'requires secure memory writes and durable upgrade')
    def test_v6_prepared_context_preserves_memory_summary_and_instruction_binding(self):
        from pocketchat.office_backup import snapshot, restore
        from pocketchat.office_context import (read_project_metadata, update_project_metadata,
            office_memory_action, office_memory_view, office_summary_view, save_office_summary)
        project = read_project_metadata(self.app.store)
        pid = project['project_id']
        proposed = office_memory_action(self.app.store, 'propose', pid,
            office_memory_view(self.app.store)['store_sha256'], content='Prefer concise writing.',
            category='user_preference', personal_guidance=True)
        record = proposed['record']
        office_memory_action(self.app.store, 'accept', pid, proposed['store_sha256'],
            memory_id=record['memory_id'], revision=record['revision'], personal_guidance=True)
        update_project_metadata(self.app.store, pid, memory_revision=1, memory_enabled=True)
        original = office_summary_view(self.app.store, self.cid)['original_messages'][0]
        refs = [dict(message_id=original['id'], run_id=original['run_id'], start=0,
            end=len(original['content']), sha256=hashlib.sha256(original['content'].encode()).hexdigest())]
        summary = save_office_summary(self.app.store, self.cid, pid, revision=0,
            content='Retain original report evidence.', refs=refs, accept=True)['summary']
        self.upgrade()
        body = self.body(prompt='Prefer concise writing. Revise only this block.')
        first = self.app.preview(self.cid, body)
        manifest = first['context_manifest']
        self.assertEqual(manifest['project_id'], pid)
        self.assertEqual(manifest['summary'], summary)
        self.assertEqual(manifest['memory_selected'][0]['memory_id'], record['memory_id'])
        update_project_metadata(self.app.store, pid, instruction_revision=1, instructions='Keep source labels.')
        with self.assertRaisesRegex(OfficeError, 'changed'):
            self.app.submit_confirmed(self.cid, body, first['confirmation'])
        self.assertEqual(self.adapter.calls, [])
        run, _ = self.complete(body)
        self.assertEqual(run['status'], 'completed', run)
        raw = snapshot(self.app.store)
        restore(raw, self.base / 'restored-context')
        restored = OfficeWorkspace(self.base / 'restored-context', self.config)
        try:
            self.assertEqual(snapshot(restored.store), raw)
            self.assertEqual(office_summary_view(restored.store, self.cid)['summary'], summary)
            self.assertEqual(office_memory_view(restored.store, 'concise')['selected'][0]['memory_id'], record['memory_id'])
            self.assertEqual(read_project_metadata(restored.store)['instructions'], 'Keep source labels.')
        finally:
            restored.close()

    def test_replay_precedes_latest_check_and_new_stale_operation_never_sends(self):
        self.upgrade()
        body = self.body()
        run, proof = self.complete(body)
        self.assertEqual(run['status'], 'completed', run)
        latest = self.artifact_for(run)['id']
        self.assertEqual(self.app.submit_confirmed(self.cid, body, proof)['id'], run['id'])
        self.assertEqual(self.app.submit(self.cid, body)['id'], run['id'])
        self.assertEqual(len(self.adapter.calls), 1)
        with self.assertRaisesRegex(OfficeError, 'different content'):
            self.app.submit_confirmed(self.cid, dict(body, prompt='Different'), proof)
        with self.assertRaisesRegex(OfficeError, 'no longer current') as stale:
            self.app.preview(self.cid, self.body(request_id='target-stale'))
        self.assertTrue(stale.exception.request_not_accepted)
        self.assertEqual(self.app.store.get(self.cid)['artifacts'][0]['id'], latest)
        self.assertEqual(len(self.adapter.calls), 1)

    def test_identical_fragment_creates_immutable_no_change_version(self):
        self.upgrade()
        self.adapter.responses = [text_response(self.block['text'])]
        run, _ = self.complete()
        self.assertEqual(run['status'], 'completed', run)
        artifact = self.artifact_for(run)
        self.assertNotEqual(artifact['id'], self.version)
        self.assertEqual(artifact['content'], self.original)
        self.assertEqual([change['kind'] for change in
            report_document(self.app.store, self.cid, artifact['id'])['comparison']['changes']], ['equal'])

    def test_failed_or_empty_or_truncated_fragment_never_promotes(self):
        self.upgrade()
        for index, response in enumerate((text_response(''),
                                          dict(text_response('Partial'), finish_reason='length'),
                                          text_response('x' * (MAX_REPLY_BYTES + 1)))):
            self.adapter.responses = [response]
            run, _ = self.complete(self.body(request_id='target-failure-%d' % index))
            self.assertEqual(run['status'], 'failed', run)
            self.assertEqual([a['id'] for a in self.app.store.get(self.cid)['artifacts']], [self.version])
            self.assertEqual(len(self.app.store.get(self.cid)['messages']), 2)

    def test_oversized_assembled_result_never_promotes_valid_small_fragment(self):
        from pocketchat.office_report_revision import target_for
        large = '# Large\r\n\r\n' + ('Keep [S1]. ' * 10500) + '\r\n\r\nSmall.\r\n'
        self.version = self.save(large, 'target-large', self.version)
        block = report_document(self.app.store, self.cid, self.version)['blocks'][-1]
        self.target = target_for(self.app.store, self.cid, self.version, block['id'])
        self.upgrade()
        self.app.config['max_context_chars'] = 1000000
        self.adapter.responses = [text_response('x' * 20000)]
        run, _ = self.complete()
        self.assertEqual(run['status'], 'failed', run)
        self.assertEqual(self.app.store.get(self.cid)['artifacts'][0]['id'], self.version)
        self.assertEqual(self.app.store.artifact(self.cid, self.version)['content'], large)
        self.assertEqual(len(self.adapter.calls), 1)

    def test_cancelled_target_never_promotes_and_can_be_recovered(self):
        entered, release = threading.Event(), threading.Event()
        original_complete = self.adapter.complete
        def blocked(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(5))
            return original_complete(*args, **kwargs)
        self.adapter.complete = blocked
        self.addCleanup(release.set)
        self.upgrade()
        body = self.body()
        proof = self.app.preview(self.cid, body)['confirmation']
        run = self.app.submit_confirmed(self.cid, body, proof)
        self.assertTrue(entered.wait(5))
        self.app.cancel(run['id'])
        release.set()
        self.app.wait(run['id'], 5)
        self.assertEqual(self.app.status(run['id'])['status'], 'cancelled')
        self.assertEqual(self.app.submit_confirmed(self.cid, body, proof)['status'], 'cancelled')
        self.assertEqual(len(self.app.store.get(self.cid)['artifacts']), 1)

    def cli(self, *args, workspace=None):
        result = subprocess.run([sys.executable, '-m', 'pocketchat', 'office', '--data-dir',
            str(workspace or self.root), '--json', *args], cwd=self.base,
            env=subprocess_environment({'PYTHONPATH': str(ROOT)}),
            capture_output=True, text=True, timeout=15)
        self.cli_calls += 1
        (self.base / ('cli-%02d.json' % self.cli_calls)).write_text(json.dumps(dict(
            args=args, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr), indent=2))
        self.assertEqual(result.stderr, '')
        payload = json.loads(result.stdout)
        self.assertEqual(payload['schema_version'], 'pocketchat-office-cli.v1')
        return result.returncode, payload

    @unittest.skipUnless(SECURE_IO, 'requires no-follow descriptor I/O')
    def test_real_cli_http_preview_confirm_recover_inspect_export_and_restore(self):
        from pocketchat.office_web import create_server
        server = create_server(self.app)
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()
        def stop_server():
            server.shutdown()
            server.server_close()
            thread.join(3)
        self.addCleanup(stop_server)
        args = ('report', 'revise', '--conversation', self.cid, '--version', self.version,
                '--block', self.block['id'], '--prompt', 'Revise this block.', '--request-id', 'cli-target')
        code, rejected = self.cli(*args)
        self.assertEqual(code, 2, rejected)
        self.assertEqual(self.adapter.calls, [])
        code, upgraded = self.cli('upgrade', '--report-revisions')
        self.assertEqual(code, 0, upgraded)
        self.assertEqual(upgraded['result']['database_version'], 6)
        code, preview = self.cli(*args)
        self.assertEqual(code, 0, preview)
        self.assertFalse(preview['result']['sent'])
        self.assertEqual(self.adapter.calls, [])
        proof = preview['result']['confirmation']
        code, sent = self.cli(*args, '--confirm', proof)
        self.assertEqual(code, 0, sent)
        self.assertEqual(sent['result']['reply'], 'Replacement [S1]\r\n')
        artifact = self.artifact_for(sent['result'])
        self.assertEqual(artifact['predecessor'], self.version)
        code, recovered = self.cli(*args, '--confirm', proof)
        self.assertEqual(code, 0, recovered)
        self.assertEqual(recovered['result']['id'], sent['result']['id'])
        self.assertEqual(len(self.adapter.calls), 1)
        code, inspected = self.cli('report', 'inspect', '--conversation', self.cid, '--version', artifact['id'])
        self.assertEqual(code, 0, inspected)
        self.assertIn('replace', [change['kind'] for change in inspected['result']['comparison']['changes']])
        self.app.store.archive(self.cid, True)
        out = self.base / 'report.md'
        code, exported = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                  '--format', 'md', '--out', str(out))
        self.assertEqual(code, 0, exported)
        self.assertTrue(out.read_bytes().endswith(artifact['content'].encode()))
        raw = self.base / 'backup.json'
        code, backup = self.cli('backup', '--out', str(raw))
        self.assertEqual(code, 0, backup)
        self.assertEqual(json.loads(raw.read_bytes())['schema_version'], 'pocketchat-office-backup.v3')
        destination = self.base / 'restored'
        code, restored = self.cli('restore', '--from', str(raw), workspace=destination)
        self.assertEqual(code, 0, restored)
        code, replay = self.cli(*args, '--confirm', proof, workspace=destination)
        self.assertEqual(code, 0, replay)
        self.assertEqual(replay['result']['id'], sent['result']['id'])
        self.assertEqual(len(self.adapter.calls), 1)
