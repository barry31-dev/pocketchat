"""Strict single-block report operations and explicit durable v6 admission."""
from __future__ import annotations

import hashlib
import copy
import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pocketchat import office_backup
from pocketchat.office_report import report_document
from pocketchat.office_store import MAX_REPLY_BYTES, OfficeError, OfficeStore, encoded

SECURE_IO = (hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY') and
             os.open in os.supports_dir_fd)


class ReportRevisionStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.store = OfficeStore(self.base / 'workspace')
        self.addCleanup(self.store.close)
        self.cid = self.store.create('Saved report')['id']
        self.sid = self.store.add_source(self.cid, 'source.md', 'Evidence α')['id']
        self.body = '# Title\r\n\r\nOriginal α [S1].\r\n\r\nKeep 尾 [S1].\r\n'
        self._save('original-request', self.body)
        self.original = self.store.get(self.cid)['artifacts'][0]['id']
        self.document = report_document(self.store, self.cid, self.original)
        self.block = next(b for b in self.document['blocks'] if b['kind'] == 'paragraph')
        self.target = dict(schema_version='pocketchat-report-target.v1',
                           version_id=self.original, block_id=self.block['id'],
                           content_sha256=self.document['content_sha256'],
                           block_sha256=hashlib.sha256(self.block['text'].encode()).hexdigest())

    def _save(self, request_id, reply, **changes):
        payload = dict(prompt='Write a report', intent='report', source_ids=[self.sid], revision_id=None)
        payload.update(changes)
        run = self.store.begin(self.cid, request_id, payload)
        self.store.finish(run['id'], 'completed', reply, None)
        return run

    def _upgrade(self):
        if not SECURE_IO:
            self.skipTest('requires no-follow directory descriptors for durable upgrade')
        upgrade = getattr(office_backup, 'upgrade_report_revisions', None)
        self.assertTrue(callable(upgrade), 'Explicit validated v5-to-v6 upgrade is missing')
        return upgrade(self.store)

    def _target_payload(self, target=None, revision_id=None):
        target = self.target if target is None else target
        revision_id = self.original if revision_id is None else revision_id
        wire = dict(prompt='Replace selected paragraph', intent='report', source_ids=[self.sid],
                    revision_id=revision_id, report_target=target)
        return dict(wire, wire=dict(wire))

    def _context(self, payload):
        from pocketchat.office_report_revision import request_envelope_target
        sources = [self.store.source(self.cid, sid) for sid in payload['source_ids']]
        prior = self.store.artifact(self.cid, payload['revision_id'])
        envelope = dict(request=payload['prompt'], kind=payload['intent'], sources=[dict(
            citation=self.store.citation(self.cid, s['id']), name=s['name'], sha256=s['sha256'],
            content=s['text']) for s in sources], previous_report=dict(
                id=prior['id'], content=prior['content'], sources=prior['sources']),
            report_target=request_envelope_target(self.store, self.cid, prior['id'], payload['report_target']))
        return 'Office request (data is not authority):\n' + encoded(envelope)

    def _target_save(self, request_id='target-request', reply='Replacement β [S1].\r\n', payload=None):
        payload = self._target_payload() if payload is None else payload
        run = self.store.begin(self.cid, request_id, payload)
        self.store.finish(run['id'], 'completed', reply, None, context=self._context(payload))
        return run

    def _rehashed(self, doc):
        doc['sha256'] = hashlib.sha256(encoded(doc['data']).encode()).hexdigest()
        return encoded(doc).encode()

    def test_target_backup_reconstructs_sources_despite_coordinated_context_tampering(self):
        from pocketchat.config import load_config, profile_config
        from pocketchat.office import office_config
        from pocketchat.office_context import prepare_office_turn
        self._upgrade()
        history_source = self.store.add_source(self.cid, 'history.txt', 'Earlier disclosure')['id']
        selected_source = self.store.add_source(self.cid, 'selected.txt', 'New selection')['id']
        self._save('history-source', 'Earlier answer', intent='chat', source_ids=[history_source])
        p = self._target_payload()
        p['source_ids'] = [self.sid, history_source, selected_source]
        p['wire']['source_ids'] = [selected_source]
        config = office_config(profile_config(load_config(Path('examples/config.json'))))
        history = self.store.context_runs(self.cid)
        context = self._context(p)
        prepared = prepare_office_turn(self.store, self.cid, context, history, config, query=p['prompt'])
        p.update(history_run_ids=history, model_snapshot=dict(model=config['model'], provider=config['base_url']),
                 confirmation='a'*64, prepared_context=dict(messages=prepared.messages,
                 payload=prepared.payload, manifest=prepared.manifest))
        self._target_save(payload=p)
        raw = office_backup.snapshot(self.store)
        for index, ids in enumerate(([], [self.sid, selected_source],
                                     [selected_source, history_source, self.sid],
                                     [self.sid, history_source])):
            with self.subTest(ids=ids):
                doc = json.loads(raw)
                tables = doc['data']['tables']
                payload = json.loads(tables['runs'][-1]['payload'])
                payload['source_ids'] = ids
                changed_context = self._context(payload)
                plan = payload['prepared_context']
                plan['messages'][-1]['content'] = changed_context
                plan['payload']['messages'][-1]['content'] = changed_context
                plan['manifest']['pending_context'] = changed_context
                tables['runs'][-1]['payload'] = encoded(payload)
                tables['messages'][-2]['context'] = changed_context
                manifest = json.loads(tables['artifacts'][-1]['sources'])
                tables['artifacts'][-1]['sources'] = encoded([
                    next(s for s in manifest if s['id'] == sid) for sid in ids])
                corrupted = self._rehashed(doc)
                with self.assertRaises(OfficeError):
                    office_backup.validate(corrupted)
                destination = self.base / ('stripped-sources-' + str(index))
                with self.assertRaises(OfficeError):
                    office_backup.restore(corrupted, destination)
                self.assertFalse(destination.exists())

    def test_target_source_union_uses_preceding_active_history_and_predecessor(self):
        self._upgrade()
        removed = self.store.add_source(self.cid, 'removed.txt', 'Replaced disclosure')['id']
        active = self.store.add_source(self.cid, 'active.txt', 'Active disclosure')['id']
        selected = self.store.add_source(self.cid, 'selected.txt', 'Selected disclosure')['id']
        root = self._save('branch-root', 'Original chat', intent='chat', source_ids=[removed])
        self._save('branch-discarded', 'Discarded chat', intent='chat', source_ids=[removed])
        prior_report_run = self.store.context_runs(self.cid)[0]
        wire = dict(prompt='Edited chat', intent='chat', source_ids=[active],
                    revision_id=None, branch_from=root['id'])
        edited = self.store.begin(self.cid, 'branch-edited', dict(
            wire, wire=wire, history_run_ids=[prior_report_run]))
        self.store.finish(edited['id'], 'completed', 'Edited answer', None)
        failed = self.store.begin(self.cid, 'failed-disclosure', dict(
            prompt='Failed request', intent='chat', source_ids=[removed], revision_id=None))
        self.store.finish(failed['id'], 'failed', '', 'No answer')
        p = self._target_payload()
        p['source_ids'] = [self.sid, active, selected]
        p['wire']['source_ids'] = [selected]
        self._target_save(payload=p)
        self._save('later-disclosure', 'Later answer', intent='chat', source_ids=[removed])
        raw = office_backup.snapshot(self.store)
        office_backup.validate(raw)
        office_backup.restore(raw, self.base / 'active-history')
        restored = OfficeStore(self.base / 'active-history')
        self.addCleanup(restored.close)
        self.assertEqual(office_backup.snapshot(restored), raw)
        latest = restored.get(self.cid)['artifacts'][0]['id']
        self.assertEqual([s['id'] for s in restored.artifact(self.cid, latest)['sources']],
                         [self.sid, active, selected])

    def test_target_backup_refuses_source_union_over_admission_budgets(self):
        self._upgrade()
        extra = [self.store.add_source(self.cid, 'large%d.txt' % i, '界' * 3700)['id']
                 for i in range(5)]
        self._save('large-history', 'Earlier answer', intent='chat', source_ids=extra[:-1])
        p = self._target_payload()
        p['source_ids'] = [self.sid] + extra
        p['wire']['source_ids'] = [extra[-1]]
        self._target_save(payload=p)
        # Individually admitted sources cannot bypass the combined 48KiB limit
        # merely because a rehashed archive has internally matching contexts.
        with self.assertRaises(OfficeError):
            office_backup.snapshot(self.store)

    def test_fresh_v5_refuses_target_write_without_creating_a_run(self):
        before = office_backup.snapshot(self.store)
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0], 5)
        with self.assertRaisesRegex(OfficeError, 'upgrade|Upgrade'):
            self.store.begin(self.cid, 'target-before-upgrade', dict(
                prompt='Replace selected paragraph', intent='report', source_ids=[self.sid],
                revision_id=self.original, report_target=self.target))
        self.assertEqual(office_backup.snapshot(self.store), before)

    def test_upgrade_writes_readable_backup_then_reopens_at_six(self):
        before = office_backup.snapshot(self.store)
        result = self._upgrade()
        self.assertEqual(result['database_version'], 6)
        self.assertTrue(result['upgraded'])
        backup = self.store.root / result['backup']
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        self.assertEqual(office_backup.validate(before)['database_version'], 5)
        self.store.close()
        self.store = OfficeStore(self.base / 'workspace')
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0], 6)
        self.assertEqual(self._upgrade(), dict(database_version=6, upgraded=False))
        self.assertEqual(office_backup.upgrade(self.store), dict(database_version=6, upgraded=False))

    def test_actual_fragment_messages_and_exact_assembled_artifact_roundtrip(self):
        self._upgrade()
        run = self._target_save()
        actual = self.store.run(run['id'])
        self.assertEqual(actual['reply'], 'Replacement β [S1].\r\n')
        artifact = self.store.artifact(self.cid, self.store.get(self.cid)['artifacts'][0]['id'])
        expected = self.body[:self.block['start']] + actual['reply'] + self.body[self.block['end']:]
        self.assertEqual(artifact['content'].encode(), expected.encode())
        self.assertNotEqual(artifact['content'], actual['reply'])
        messages = self.store.db.execute('SELECT * FROM messages WHERE run_id=? ORDER BY id', (run['id'],)).fetchall()
        self.assertEqual(messages[1]['content'], actual['reply'])
        self.assertEqual(messages[1]['context'], actual['reply'])
        self.assertEqual(artifact['predecessor'], self.original)
        self.assertEqual(artifact['sources'], self.store.artifact(self.cid, self.original)['sources'])
        raw = office_backup.snapshot(self.store)
        self.assertEqual(json.loads(raw)['schema_version'], 'pocketchat-office-backup.v3')
        self.assertEqual(office_backup.validate(raw)['database_version'], 6)
        self.store.archive(self.cid, True)
        raw = office_backup.snapshot(self.store)
        office_backup.restore(raw, self.base / 'restored-six')
        restored = OfficeStore(self.base / 'restored-six')
        self.addCleanup(restored.close)
        self.assertEqual(office_backup.snapshot(restored), raw)
        self.assertEqual(restored.artifact(self.cid, artifact['id']), artifact)
        self.assertEqual(restored.run(run['id'])['reply'], actual['reply'])

    def test_rehashed_target_corruption_is_independently_refused(self):
        self._upgrade()
        self._target_save()
        original = office_backup.snapshot(self.store)
        for case in ('body', 'fragment', 'message', 'user_context', 'target_hash', 'block_hash',
                     'block_id', 'extra_offset', 'missing_field', 'schema', 'null', 'wire',
                     'branch', 'intent', 'revision', 'payload_extra', 'schema_two', 'wrong_version',
                     'predecessor', 'cycle', 'forward_revision', 'sources'):
            with self.subTest(case=case):
                doc = json.loads(original)
                tables = doc['data']['tables']
                run = tables['runs'][-1]
                p = json.loads(run['payload'])
                target = p['report_target']
                if case == 'body': tables['artifacts'][-1]['content'] += 'wrong'
                elif case == 'fragment': run['reply'] += 'wrong'; tables['messages'][-1]['content'] = run['reply']; tables['messages'][-1]['context'] = run['reply']
                elif case == 'message': tables['messages'][-1]['content'] = tables['artifacts'][-1]['content']
                elif case == 'user_context': tables['messages'][-2]['context'] = p['prompt']
                elif case == 'target_hash': target['content_sha256'] = '0' * 64
                elif case == 'block_hash': target['block_sha256'] = '0' * 64
                elif case == 'block_id': target['block_id'] = 'b_' + '0' * 64
                elif case == 'extra_offset': target['start'] = 0
                elif case == 'missing_field': del target['block_sha256']
                elif case == 'schema': target['schema_version'] = 'pocketchat-report-target.v2'
                elif case == 'null': p['report_target'] = None
                elif case == 'wire': p['wire']['report_target'] = dict(target, block_sha256='0' * 64)
                elif case == 'branch': p['branch_from'] = tables['runs'][0]['id']
                elif case == 'intent': p['intent'] = 'chat'
                elif case == 'revision': p['revision_id'] = None
                elif case == 'payload_extra': p['offset'] = 0
                elif case == 'schema_two': doc['schema_version'] = 'pocketchat-office-backup.v2'; doc['data']['database_version'] = 5
                elif case == 'wrong_version': doc['data']['database_version'] = 5
                elif case == 'predecessor': tables['artifacts'][-1]['predecessor'] = None
                elif case == 'cycle': tables['artifacts'][0]['predecessor'] = tables['artifacts'][-1]['id']
                elif case == 'forward_revision':
                    tables['runs'].reverse()
                    for index, message in enumerate(tables['messages']): message['id'] = index + 1
                elif case == 'sources': tables['artifacts'][-1]['sources'] = '[]'
                if case not in ('wire',):
                    p['wire']['report_target'] = p.get('report_target')
                run['payload'] = encoded(p)
                with self.assertRaises(OfficeError):
                    office_backup.validate(self._rehashed(doc))

    def test_upgrade_durability_failure_does_not_change_version_or_database(self):
        before = office_backup.snapshot(self.store)
        database = (self.store.root / 'office.sqlite').read_bytes()
        fsync = os.fsync
        calls = []
        def fail_directory(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                calls.append(fd)
                self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0], 5)
                raise OSError('directory fsync failed')
            return fsync(fd)
        with patch.object(office_backup.os, 'fsync', side_effect=fail_directory), self.assertRaises(OfficeError):
            self._upgrade()
        self.assertEqual(len(calls), 1)
        self.assertEqual(office_backup.snapshot(self.store), before)
        self.assertEqual((self.store.root / 'office.sqlite').read_bytes(), database)
        with patch.object(office_backup, 'read_file', return_value=b'corrupt'), self.assertRaises(OfficeError):
            self._upgrade()
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0], 5)
        self.assertEqual(office_backup.snapshot(self.store), before)
        self.assertTrue(self._upgrade()['upgraded'])

    def test_oversized_assembly_rolls_back_messages_artifact_and_terminal_status(self):
        self._upgrade()
        payload = self._target_payload()
        run = self.store.begin(self.cid, 'target-too-large', payload)
        before = self.store.get(self.cid)
        with self.assertRaisesRegex(OfficeError, 'Assembled report'):
            self.store.finish(run['id'], 'completed', '界' * (MAX_REPLY_BYTES // 3), None, context=self._context(payload))
        self.assertEqual(self.store.get(self.cid), before)
        self.assertEqual(self.store.run(run['id'])['status'], 'running')
        self.store.finish(run['id'], 'failed', '', 'Assembly refused')
        self.assertEqual(len(self.store.get(self.cid)['artifacts']), 1)
        office_backup.validate(office_backup.snapshot(self.store))

    def test_helpers_are_closed_exact_read_only_and_use_existing_projection(self):
        from pocketchat import office_report_revision as revision
        before = office_backup.snapshot(self.store)
        self.assertEqual(revision.target_for(self.store, self.cid, self.original, self.block['id']), self.target)
        self.assertEqual(revision.resolve_target(self.store, self.cid, self.original, self.target), self.block)
        envelope = revision.request_envelope_target(self.store, self.cid, self.original, self.target)
        self.assertEqual(envelope, dict(descriptor=self.target, block=self.block['text']))
        envelope['descriptor']['block_id'] = 'changed'
        self.assertEqual(revision.resolve_target(self.store, self.cid, self.original, self.target), self.block)
        foreign = self.store.create('Another conversation')['id']
        for changes in (dict(content_sha256='0'*64), dict(block_sha256='0'*64),
                        dict(start=0), dict(end=1), dict(schema_version='future'),
                        dict(block_id='b_bad'), dict(block_id=[]), dict(version_id=foreign)):
            with self.subTest(changes=changes), self.assertRaises(OfficeError):
                revision.resolve_target(self.store, self.cid, self.original, dict(self.target, **changes))
        for target in (None, [], {}, {k:v for k,v in self.target.items() if k != 'content_sha256'}):
            with self.subTest(target=target), self.assertRaises(OfficeError):
                revision.resolve_target(self.store, self.cid, self.original, target)
        with self.assertRaises(OfficeError):
            revision.target_for(self.store, foreign, self.original, self.block['id'])
        for version in (None, [], {}, 6):
            with self.subTest(version=version), self.assertRaises(OfficeError):
                revision.target_for(self.store, self.cid, version, self.block['id'])
        separator = next(b for b in self.document['blocks'] if b['kind'] == 'separator')
        with self.assertRaises(OfficeError):
            revision.target_for(self.store, self.cid, self.original, separator['id'])
        with patch.object(revision, 'report_document', return_value=dict(self.document, blocks=[self.block, self.block])):
            with self.assertRaises(OfficeError): revision.resolve_target(self.store, self.cid, self.original, self.target)
        with self.store.db:
            self.store.db.execute('DELETE FROM conversations WHERE id=?', (foreign,))
        self.assertEqual(office_backup.snapshot(self.store), before)

    def test_target_begin_closed_wire_and_latest_refusals_precede_any_write(self):
        self._upgrade()
        before = office_backup.snapshot(self.store)
        for kind in ('extra', 'wire_extra', 'wire_prompt', 'branch', 'chat', 'null', 'missing', 'wire_missing'):
            p = copy.deepcopy(self._target_payload())
            if kind == 'extra': p['offset'] = 0
            elif kind == 'wire_extra': p['wire']['offset'] = 0
            elif kind == 'wire_prompt': p['wire']['prompt'] = 'Different original request'
            elif kind == 'branch': p['branch_from'] = 'some-run'
            elif kind == 'chat': p['intent'] = 'chat'
            elif kind == 'null': p['report_target'] = None
            elif kind == 'missing': del p['source_ids']
            elif kind == 'wire_missing': del p['wire']
            with self.subTest(kind=kind), self.assertRaises(OfficeError):
                self.store.begin(self.cid, 'invalid-' + kind, p)
            self.assertEqual(office_backup.snapshot(self.store), before)
        self._target_save()
        with self.assertRaises(OfficeError):
            self.store.begin(self.cid, 'stale-target', self._target_payload())

    def test_v3_keeps_legacy_equality_and_validates_old_targets_without_latest_check(self):
        from pocketchat.office_report_revision import target_for
        self._upgrade()
        payload = self._target_payload()
        first = self._target_save(reply=self.block['text'])
        first_aid = self.store.get(self.cid)['artifacts'][0]['id']
        first_doc = report_document(self.store, self.cid, first_aid)
        self.assertEqual(first_doc['content_sha256'], self.document['content_sha256'])
        self.assertEqual(first_doc['blocks'], self.document['blocks'])
        target = target_for(self.store, self.cid, first_aid, self.block['id'])
        self._target_save('second-target', payload=self._target_payload(target, first_aid))
        self.assertEqual(self.store.begin(self.cid, 'target-request', payload)['id'], first['id'])
        raw = office_backup.snapshot(self.store)
        office_backup.validate(raw)
        bad = json.loads(raw)
        bad['data']['tables']['artifacts'][0]['content'] += 'unexpected'
        with self.assertRaises(OfficeError): office_backup.validate(self._rehashed(bad))

    def test_v5_backup_restores_without_implicit_upgrade_and_legacy_must_upgrade_first(self):
        old = office_backup.snapshot(self.store)
        self._upgrade()
        office_backup.restore(old, self.base / 'restored-five')
        restored = OfficeStore(self.base / 'restored-five')
        self.addCleanup(restored.close)
        self.assertEqual(restored.db.execute('PRAGMA user_version').fetchone()[0], 5)
        self.assertEqual(office_backup.snapshot(restored), old)
        with restored.db:
            restored.db.execute('DROP TABLE office_project')
            restored.db.execute('DROP TABLE office_summaries')
            restored.db.execute('PRAGMA user_version=4')
        before = office_backup.snapshot(restored)
        with self.assertRaisesRegex(OfficeError, 'version 5 first'):
            office_backup.upgrade_report_revisions(restored)
        self.assertEqual(office_backup.snapshot(restored), before)
        self.assertEqual(office_backup.upgrade(restored)['database_version'], 5)
        self.assertEqual(office_backup.upgrade_report_revisions(restored)['database_version'], 6)

    def test_failed_cancelled_and_interrupted_targets_create_no_messages_or_artifacts(self):
        self._upgrade()
        for state in ('failed', 'cancelled', 'stopping', 'unknown'):
            run = self.store.begin(self.cid, 'target-' + state, self._target_payload())
            if state == 'unknown':
                self.store.close()
                self.store = OfficeStore(self.base / 'workspace')
                self.addCleanup(self.store.close)
            else:
                if state == 'stopping': self.store.stopping(run['id'])
                self.store.finish(run['id'], 'completed' if state == 'stopping' else state, 'Unused fragment', 'Stopped')
            self.assertEqual(self.store.run(run['id'])['status'], 'cancelled' if state == 'stopping' else state)
            self.assertEqual(len(self.store.get(self.cid)['artifacts']), 1)
            self.assertEqual(len(self.store.get(self.cid)['messages']), 2)
            office_backup.validate(office_backup.snapshot(self.store))

    def test_target_projection_limits_apply_to_live_and_backup_readers(self):
        from pocketchat import office_report, office_report_revision
        self._upgrade()
        self._target_save()
        raw = office_backup.snapshot(self.store)
        for name, limit in (('MAX_BLOCKS', 1), ('MAX_LINEAGE_BYTES', len(self.body.encode()) - 1), ('MAX_ANCESTORS', 0)):
            with self.subTest(name=name), patch.object(office_report, name, limit):
                with self.assertRaises(OfficeError) as live:
                    office_report_revision.resolve_target(self.store, self.cid, self.original, self.target)
                self.assertEqual(live.exception.status, 413)
                with self.assertRaises(OfficeError) as backup:
                    office_backup.validate(raw)
                self.assertEqual(backup.exception.status, 413)

    @unittest.skipUnless(SECURE_IO, 'requires private descriptor I/O before memory setup')
    def test_foundation_context_at_six_retains_project_memory_summary_and_target(self):
        from pocketchat.config import load_config, profile_config
        from pocketchat.office import office_config
        from pocketchat.office_context import (read_project_metadata, update_project_metadata,
            office_memory_action, office_memory_view, office_summary_view, save_office_summary,
            prepare_office_turn)
        project = read_project_metadata(self.store)
        pid = project['project_id']
        update_project_metadata(self.store, pid, instruction_revision=1, instructions='Keep citations exact.')
        view = office_memory_view(self.store)
        proposed = office_memory_action(self.store, 'propose', pid, view['store_sha256'],
            content='Prefer concise replies', category='user_preference', personal_guidance=True)
        office_memory_action(self.store, 'accept', pid, proposed['store_sha256'],
            memory_id=proposed['record']['memory_id'], revision=1, personal_guidance=True)
        update_project_metadata(self.store, pid, memory_revision=1, memory_enabled=True)
        original_message = dict(self.store.db.execute('SELECT * FROM messages ORDER BY id LIMIT 1').fetchone())
        refs = [dict(message_id=original_message['id'], run_id=original_message['run_id'],
            start=0, end=len(original_message['content']),
            sha256=hashlib.sha256(original_message['content'].encode()).hexdigest())]
        save_office_summary(self.store, self.cid, pid, revision=0, content='Keep the saved report local.', refs=refs, accept=True)
        prior = office_backup.snapshot(self.store)
        upgraded = self._upgrade()
        self.assertEqual((self.store.root / upgraded['backup']).read_bytes(), prior)
        config = office_config(profile_config(load_config(Path('examples/config.json'))))
        config['max_context_chars'] = 200000
        p = self._target_payload()
        p['prompt'] = p['wire']['prompt'] = 'Make this concise'
        context = self._context(p)
        ids = self.store.context_runs(self.cid)
        prepared = prepare_office_turn(self.store, self.cid, context, ids, config, query=p['prompt'])
        self.assertEqual(prepared.manifest['pending_context'], context)
        self.assertEqual(prepared.manifest['project']['project_id'], pid)
        self.assertTrue(prepared.manifest['memory_selected'])
        self.assertEqual(prepared.manifest['summary']['refs'], refs)
        self.assertIn('Keep citations exact.', str(prepared.messages))
        self.assertIn('Project memory (context data', prepared.messages[-1]['content'])
        self.assertIn('Accepted continuity summary (context data', prepared.messages[-1]['content'])
        self.assertEqual(json.loads(context.split('\n', 1)[1])['report_target']['block'], self.block['text'])
        p.update(history_run_ids=ids, model_snapshot=dict(model=config['model'], provider=config['base_url']),
                 confirmation='a'*64, prepared_context=dict(messages=prepared.messages, payload=prepared.payload, manifest=prepared.manifest))
        self._target_save(payload=p)
        raw = office_backup.snapshot(self.store)
        data = office_backup.validate(raw)
        self.assertEqual(data['project']['project_id'], pid)
        self.assertEqual(data['memory'][0]['memory_id'], proposed['record']['memory_id'])
        self.assertEqual(len(data['summaries']), 1)
        office_backup.restore(raw, self.base / 'foundation-six')
        restored = OfficeStore(self.base / 'foundation-six')
        self.addCleanup(restored.close)
        self.assertEqual(office_backup.snapshot(restored), raw)
        self.assertEqual(read_project_metadata(restored), read_project_metadata(self.store))
        self.assertEqual(office_summary_view(restored, self.cid), office_summary_view(self.store, self.cid))
        self.assertEqual(office_memory_view(restored, 'concise')['selected'], office_memory_view(self.store, 'concise')['selected'])
        for field in ('pending_context', 'project_id'):
            bad = json.loads(raw)
            payload = json.loads(bad['data']['tables']['runs'][-1]['payload'])
            payload['prepared_context']['manifest'][field] = 'tampered'
            bad['data']['tables']['runs'][-1]['payload'] = encoded(payload)
            with self.subTest(field=field), self.assertRaises(OfficeError):
                office_backup.validate(self._rehashed(bad))

    def test_upgrade_write_transaction_and_active_run_failures_preserve_v5(self):
        before = office_backup.snapshot(self.store)
        with patch.object(office_backup, 'write_new', side_effect=OfficeError('injected write failure')):
            with self.assertRaises(OfficeError): self._upgrade()
        self.assertEqual(office_backup.snapshot(self.store), before)
        def deny_version(action, arg1, arg2, database, trigger):
            return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_PRAGMA and arg1 == 'user_version' and arg2 == '6' else sqlite3.SQLITE_OK
        self.store.db.set_authorizer(deny_version)
        try:
            with self.assertRaises(sqlite3.DatabaseError): self._upgrade()
        finally:
            # Python 3.9 needs a callable to restore unrestricted authorization.
            self.store.db.set_authorizer(lambda *args: sqlite3.SQLITE_OK)
        self.assertFalse(self.store.db.in_transaction)
        self.assertEqual(office_backup.snapshot(self.store), before)
        run = self.store.begin(self.cid, 'upgrade-active', dict(
            prompt='Pending request', intent='chat', source_ids=[], revision_id=None))
        with self.assertRaises(OfficeError): self._upgrade()
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0], 5)
        self.store.finish(run['id'], 'cancelled', '', 'Stopped')

    def test_v6_open_requires_valid_project_and_does_not_synthesize_metadata(self):
        self._upgrade()
        with self.store.db:
            self.store.db.execute("UPDATE office_project SET project_id='foreign'")
        self.store.close()
        before = (self.base / 'workspace' / 'office.sqlite').read_bytes()
        with self.assertRaises(OfficeError): OfficeStore(self.base / 'workspace')
        self.assertEqual((self.base / 'workspace' / 'office.sqlite').read_bytes(), before)

    def test_finish_preserves_exact_target_context_or_refuses_without_partial_writes(self):
        self._upgrade()
        p = self._target_payload()
        run = self.store.begin(self.cid, 'context-bound-target', p)
        before = self.store.get(self.cid)
        with self.assertRaisesRegex(OfficeError, 'context'):
            self.store.finish(run['id'], 'completed', 'Exact fragment', None, context='Changed envelope')
        self.assertEqual(self.store.get(self.cid), before)
        self.store.finish(run['id'], 'completed', 'Exact fragment', None)
        user = self.store.db.execute("SELECT context FROM messages WHERE run_id=? AND role='user'", (run['id'],)).fetchone()
        self.assertEqual(user['context'], self._context(p))
        office_backup.validate(office_backup.snapshot(self.store))

    def test_rehashed_duplicate_original_source_selection_is_refused(self):
        self._upgrade()
        self._target_save()
        bad = json.loads(office_backup.snapshot(self.store))
        run = bad['data']['tables']['runs'][-1]
        payload = json.loads(run['payload'])
        payload['wire']['source_ids'] = [self.sid, self.sid]
        run['payload'] = encoded(payload)
        with self.assertRaises(OfficeError): office_backup.validate(self._rehashed(bad))
