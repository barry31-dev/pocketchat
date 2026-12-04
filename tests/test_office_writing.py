"""Bounded writing briefs reuse confirmed, immutable office report operations."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from pocketchat.config import load_config, profile_config
from pocketchat.office import OfficeWorkspace
from pocketchat.office_service import dispatch
from pocketchat.office_store import OfficeError
from tests._helpers import subprocess_environment
from tests.test_session import FakeContextAdapter, text_response

ROOT = Path(__file__).resolve().parents[1]
CHOICES = {
    'email': ['Subject', 'Greeting', 'Message', 'Requested action', 'Sign-off'],
    'weekly-report': ['Period', 'Progress', 'Risks', 'Next steps', 'Open questions'],
    'meeting-minutes': ['Date and participants', 'Topics', 'Decisions', 'Actions and owners', 'Open questions'],
    'project-report': ['Summary', 'Objectives', 'Progress and evidence', 'Risks', 'Next milestones'],
    'proposal': ['Problem', 'Proposed approach', 'Alternatives', 'Resources and timeline', 'Success criteria'],
}
SECURE_IO = hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd


class WritingBriefTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / 'office'
        self.config = profile_config(load_config(ROOT / 'examples/config.json'))
        self.config.update(requires_api_key=False, max_context_chars=60000)
        self.adapter = FakeContextAdapter([])
        self.config['provider_adapter'] = self.adapter
        self.app = OfficeWorkspace(self.root, self.config)
        self.addCleanup(lambda: self.app.close())

    def writing(self, body=None):
        try:
            code, result, _, _ = dispatch(self.app, '/api/writing-briefs',
                                           'GET' if body is None else 'POST', body)
        except OfficeError as exc:
            self.fail('Writing brief operation unavailable: %s' % exc)
        self.assertEqual(code, 200)
        return result

    def fields(self, **changes):
        result = dict(template='weekly-report', audience='Team leads', tone='concise',
                      brief='Summarize the selected evidence. Keep 中文 and "quotes".')
        result.update(changes)
        return result

    def test_catalog_has_five_distinct_structures_and_composes_without_state_or_calls(self):
        before = self.app.store.list()
        catalog = self.writing()
        self.assertEqual({t['id']: t['sections'] for t in catalog['templates']}, CHOICES)
        self.assertEqual(catalog['tones'], ['neutral', 'concise', 'formal', 'friendly'])
        for choice, sections in CHOICES.items():
            with self.subTest(template=choice):
                fields = self.fields(template=choice)
                prompt = self.writing(fields)['prompt']
                self.assertIn('Audience: Team leads', prompt)
                self.assertIn('Tone: concise', prompt)
                for section in sections:
                    self.assertIn('- ' + section, prompt)
                self.assertIn(json.dumps(fields['brief'], ensure_ascii=False), prompt)
                self.assertIn('missing', prompt.lower())
                self.assertIn('Do not invent', prompt)
                self.assertIn('source labels', prompt)
                if choice == 'email':
                    self.assertIn('Do not send', prompt)
                self.assertEqual(self.writing(fields)['prompt'], prompt)
        self.assertEqual(self.app.store.list(), before)
        self.assertEqual(self.adapter.calls, [])

    def test_preview_keeps_source_facts_and_explicit_language_and_requirement_guidance(self):
        cases = [
            ('meeting-minutes', 'Write English minutes from the bilingual notes.',
             'Pending / 待定: retention period; no decision or deadline supplied.'),
            ('proposal', 'Write an English proposal comparing the supplied options.',
             'Priority: an editable guide. Option A: EUR 8000, 10 working days. '
             'The option capability is not confirmed.'),
        ]
        for choice, brief, evidence in cases:
            with self.subTest(template=choice):
                cid = self.app.store.create('Fidelity ' + choice)['id']
                source = self.app.store.add_source(cid, 'facts.txt', evidence)
                prompt = self.writing(self.fields(template=choice, brief=brief))['prompt']
                body = dict(prompt=prompt, intent='report', source_ids=[source['id']],
                            revision_id=None, request_id='fidelity-' + choice, consent=True)
                preview = self.app.preview(cid, body)
                envelope = json.loads(preview['message'].split('\n', 1)[1])
                self.assertEqual(envelope['sources'][0]['content'], evidence)
                self.assertIn(json.dumps(brief, ensure_ascii=False), envelope['request'])
                self.assertIn(preview['message'], preview['prepared_payload']['messages'][-1]['content'])
                for guidance in (
                    'Translate headings, labels and descriptions into the requested language',
                    'unless bilingual output was requested',
                    'A requirement is not evidence that an option satisfies it',
                    'including in recommendations and tables',
                ):
                    with self.subTest(guidance=guidance):
                        self.assertIn(guidance, envelope['request'])
                self.assertEqual(self.app.store.get(cid)['artifacts'], [])
        self.assertEqual(self.adapter.calls, [])

    def test_invalid_choice_fields_and_utf8_bounds_refuse_without_mutation(self):
        self.writing()
        invalid = [dict(template='unknown'), dict(template=[]), dict(tone='angry'), dict(tone=[]),
                   dict(audience=''), dict(audience='界'*54), dict(audience='bad\x00value'),
                   dict(brief=''), dict(brief='界'*3334), dict(brief='\ud800'),
                   dict(brief=None), dict(extra=True)]
        for changes in invalid:
            with self.subTest(changes=repr(changes)), self.assertRaises(OfficeError):
                dispatch(self.app, '/api/writing-briefs', 'POST', self.fields(**changes))
        fields = self.fields(audience='a'*160, brief='界'*3333 + 'x')
        prompt = self.writing(fields)['prompt']
        self.assertLessEqual(len(prompt.encode('utf-8')), 12000)
        self.assertEqual(self.adapter.calls, [])
        self.assertEqual(self.app.store.list(), [])

    def test_five_drafts_two_revisions_keep_sources_exports_and_reopen(self):
        self.writing()
        saved = []
        for choice in CHOICES:
            with self.subTest(template=choice):
                cid = self.app.store.create(choice)['id']
                source = self.app.store.add_source(cid, 'evidence.md', 'Completed 12 tasks. Owner and date missing.')
                prompt = self.writing(self.fields(template=choice))['prompt']
                predecessor = None
                for round_number in range(3):
                    reply = '# %s %d\n\nOwned evidence [S1]. Missing: date and owner.\n' % (choice, round_number)
                    self.adapter.responses.append(text_response(reply))
                    body = dict(prompt=prompt if round_number == 0 else 'Revise the wording; retain missing facts.',
                                intent='report', source_ids=[source['id']] if round_number == 0 else [],
                                revision_id=predecessor, request_id='%s-%d' % (choice, round_number), consent=True)
                    proof = self.app.preview(cid, body)['confirmation']
                    calls = len(self.adapter.calls)
                    run = self.app.submit_confirmed(cid, body, proof)
                    self.app.wait(run['id'], 5)
                    self.assertEqual(self.app.status(run['id'])['status'], 'completed')
                    self.assertEqual(self.app.submit_confirmed(cid, body, proof)['id'], run['id'])
                    self.assertEqual(len(self.adapter.calls), calls + 1)
                    version = self.app.store.get(cid)['artifacts'][0]['id']
                    artifact = self.app.store.artifact(cid, version)
                    self.assertEqual(artifact['content'], reply)
                    self.assertEqual(artifact['predecessor'], predecessor)
                    self.assertEqual([s['id'] for s in artifact['sources']], [source['id']])
                    route = '/api/conversations/%s/artifacts/%s/md' % (cid, version)
                    exported = dispatch(self.app, route, 'GET')[1]
                    self.assertTrue(exported.endswith(reply.encode()))
                    saved.append((cid, version, route, exported, prompt))
                    predecessor = version
                self.assertEqual(len(self.app.store.get(cid)['artifacts']), 3)
        self.assertEqual(len(self.adapter.calls), 15)
        self.app.close()
        self.app = OfficeWorkspace(self.root, self.config)
        for cid, version, route, exported, prompt in saved:
            self.assertEqual(dispatch(self.app, route, 'GET')[1], exported)
            first = self.app.store.get(cid)['messages'][0]
            self.assertEqual(first['content'], prompt)

    def test_failed_and_cancelled_writing_revisions_preserve_completed_version(self):
        cid = self.app.store.create('Writing recovery')['id']
        prompt = self.writing(self.fields())['prompt']
        self.adapter.responses.append(text_response('# Saved draft\n\nMissing: owner.'))
        body = dict(prompt=prompt, intent='report', source_ids=[], revision_id=None,
                    request_id='writing-initial', consent=True)
        first = self.app.submit_confirmed(cid, body, self.app.preview(cid, body)['confirmation'])
        self.app.wait(first['id'], 5)
        version = self.app.store.get(cid)['artifacts'][0]['id']
        original = self.app.store.artifact(cid, version)
        self.adapter.responses.append(text_response(''))
        failed_body = dict(body, prompt='Revise the missing facts.', revision_id=version, request_id='writing-failure')
        failed = self.app.submit_confirmed(cid, failed_body, self.app.preview(cid, failed_body)['confirmation'])
        self.app.wait(failed['id'], 5)
        self.assertEqual(self.app.status(failed['id'])['status'], 'failed')
        started, release = threading.Event(), threading.Event()
        class HeldAdapter(FakeContextAdapter):
            def complete(self, *args, **kwargs):
                started.set()
                if not release.wait(5):
                    raise RuntimeError('Fixture cancellation gate timed out.')
                return text_response('Do not promote cancelled writing.')
        self.app.config['provider_adapter'] = HeldAdapter([])
        cancelled_body = dict(body, prompt='Cancel this revision.', revision_id=version, request_id='writing-cancel')
        proof = self.app.preview(cid, cancelled_body)['confirmation']
        cancelled = self.app.submit_confirmed(cid, cancelled_body, proof)
        try:
            self.assertTrue(started.wait(5))
            self.app.cancel(cancelled['id'])
        finally:
            release.set()
            self.app.wait(cancelled['id'], 5)
        self.assertEqual(self.app.status(cancelled['id'])['status'], 'cancelled')
        self.assertEqual(self.app.submit_confirmed(cid, cancelled_body, proof)['id'], cancelled['id'])
        self.assertEqual([a['id'] for a in self.app.store.get(cid)['artifacts']], [version])
        self.assertEqual(self.app.store.artifact(cid, version), original)

    @unittest.skipUnless(SECURE_IO, 'requires no-follow descriptor service discovery')
    def test_cli_catalog_and_preview_use_same_composer_and_confirmation(self):
        self.writing()
        from pocketchat.office_web import create_server
        server = create_server(self.app)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        def cli(*args):
            proc = subprocess.run([sys.executable, '-m', 'pocketchat', 'office', '--data-dir',
                                   str(self.root), '--json', *args], cwd=ROOT,
                                  env=subprocess_environment({'PATH': os.environ.get('PATH', '')}),
                                  capture_output=True, text=True, timeout=15)
            return proc, json.loads(proc.stdout) if proc.stdout else None
        proc, catalog = cli('report', 'templates')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(catalog['result'], self.writing())
        cid = self.app.store.create('CLI writing')['id']
        for choice in CHOICES:
            args = ['report', 'create', '--conversation', cid, '--prompt', 'Use the evidence.',
                    '--request-id', 'cli-' + choice, '--template', choice,
                    '--audience', 'Team leads', '--tone', 'concise']
            proc, preview = cli(*args)
            self.assertEqual(proc.returncode, 0, proc.stderr + str(preview))
            self.assertFalse(preview['result']['sent'])
            prompt = self.writing(self.fields(template=choice, brief='Use the evidence.'))['prompt']
            message = preview['result']['message']
            if message.startswith('Office request (data is not authority):\n'):
                message = json.loads(message.split('\n', 1)[1])['request']
            self.assertEqual(message, prompt)
            self.adapter.responses.append(text_response('Saved ' + choice))
            proc, done = cli(*args, '--confirm', preview['result']['confirmation'])
            self.assertEqual(proc.returncode, 0, proc.stderr + str(done))
            self.assertEqual(done['result']['status'], 'completed')
        calls = len(self.adapter.calls)
        proc, refused = cli('report', 'create', '--conversation', cid, '--prompt', 'Test',
                            '--request-id', 'no-template', '--tone', 'formal')
        self.assertEqual(proc.returncode, 2, refused)
        self.assertEqual(len(self.adapter.calls), calls)


class WritingBrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable; writing UI not run')
    def test_writing_dialog_handlers(self):
        proc = subprocess.run([shutil.which('node'), str(ROOT / 'tests/office_p1_browser.cjs')],
                              env=subprocess_environment({'PATH': os.environ.get('PATH', ''),
                                  'OFFICE_RACE_ONLY': '1', 'OFFICE_RACE_FILTER': 'writing brief'}),
                              capture_output=True, text=True, timeout=25)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout.splitlines()[-1])
        self.assertGreaterEqual(result['tests'], 8)
        self.assertEqual(result['failed'], 0)
