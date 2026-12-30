"""Text-only Responses wire boundary, through real loopback and product entry points."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler

from pocketchat.config import ConfigError, load_config, profile_config
from pocketchat.office import OfficeWorkspace
from pocketchat.provider import ProviderError, build_payload, complete
from pocketchat.request_admission import AdmissionError, admit_for_config
from tests._helpers import StubHTTPServer, subprocess_environment

ROOT = Path(__file__).resolve().parents[1]


def response(text='CEDAR-47, 12.', **changes):
    value = dict(id='resp_fixture', model='reported-model', status='completed',
        output=[dict(type='message', role='assistant', status='completed',
                     content=[dict(type='output_text', text=text)])],
        usage=dict(input_tokens=31, output_tokens=12,
                   input_tokens_details=dict(cached_tokens=7),
                   output_tokens_details=dict(reasoning_tokens=2)))
    return dict(value, **changes)


class ResponsesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.requests = []
        self.events = [dict(type='response.output_text.delta', delta='CEDAR-47, 12.'),
                       dict(type='response.completed', response=response())]
        self.reply = None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                owner.requests.append((self.path, json.loads(
                    self.rfile.read(int(self.headers['Content-Length'])))))
                body = (json.dumps(owner.reply).encode() if owner.reply is not None else
                        ''.join('event: %s\ndata: %s\n\n' % (e['type'], json.dumps(e))
                                for e in owner.events).encode())
                self.send_response(200)
                self.send_header('Content-Type', 'application/json' if owner.reply is not None
                                 else 'text/event-stream')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.origin = StubHTTPServer(Handler)
        self.addCleanup(self.origin.close)
        self.raw = dict(schema_version='2', default_profile='xingchigpt',
            profiles=dict(xingchigpt=dict(base_url='http://127.0.0.1:%d/v1' % self.origin.port,
                model='group/xingchi-gpt', wire_api='responses', requires_api_key=False,
                timeout_seconds=5, max_context_chars=60000)))
        self.config = dict(self.raw['profiles']['xingchigpt'], api_key_env='',
                           summary_prefix_chars=100)
        self.messages = [dict(role='system', content='Use supplied facts.'),
                         dict(role='user', content='CEDAR-47; 12 completed.')]

    def test_opt_in_config_and_unchanged_default(self):
        path = self.root / 'config.json'
        path.write_text(json.dumps(self.raw))
        self.assertEqual(profile_config(load_config(path))['wire_api'], 'responses')
        del self.raw['profiles']['xingchigpt']['wire_api']
        path.write_text(json.dumps(self.raw))
        self.assertEqual(profile_config(load_config(path))['wire_api'], 'chat')
        for invalid in ('auto', '', None, True, []):
            self.raw['profiles']['xingchigpt']['wire_api'] = invalid
            path.write_text(json.dumps(self.raw))
            with self.subTest(value=invalid), self.assertRaises(ConfigError):
                load_config(path)

    def test_payload_and_admission_count_every_text_without_server_storage(self):
        payload = build_payload(self.messages, self.config)
        self.assertEqual(payload, dict(model='group/xingchi-gpt', input=self.messages,
                                       instructions='', stream=True, store=False))
        admitted = admit_for_config(payload, self.config)
        self.assertEqual(admitted['message_chars'], sum(len(m['content']) for m in self.messages))
        with self.assertRaises(AdmissionError):
            admit_for_config(payload, dict(self.config, max_context_chars=5))
        with self.assertRaises(AdmissionError):
            admit_for_config(payload, dict(self.config, max_input_tokens=1))
        with self.assertRaises(ProviderError):
            build_payload(self.messages, dict(self.config, tool_read_enabled=True))
        self.assertEqual(self.requests, [])

    def test_complete_uses_responses_and_terminal_usage_and_identity(self):
        deltas = []
        sent = build_payload(self.messages, self.config)
        result = complete(self.messages, self.config, 'synthetic-secret',
                          on_delta=lambda kind, text: deltas.append((kind, text)),
                          prepared_payload=sent)
        self.assertEqual(self.requests, [('/v1/responses', sent)])
        self.assertEqual(deltas, [('content', 'CEDAR-47, 12.')])
        self.assertEqual(result['content'], 'CEDAR-47, 12.')
        self.assertEqual(result['response_model'], 'reported-model')
        self.assertEqual(result['response_id'], 'resp_fixture')
        self.assertTrue(result['usage_reported'])
        self.assertEqual(result['usage'], dict(input_tokens=31, output_tokens=12,
            cache_read_tokens=7, cache_write_tokens=0, reasoning_tokens=2))

    def test_nonstream_cli_still_consumes_stream_without_exposing_deltas(self):
        result = complete(self.messages, self.config, '')
        self.assertEqual(result['content'], 'CEDAR-47, 12.')
        self.assertTrue(self.requests[0][1]['stream'])

    def test_office_transport_cancel_after_delta_never_returns_completed_text(self):
        from pocketchat.office import OfficeTransportGuard
        from pocketchat.provider import DEFAULT_PROVIDER_ADAPTER
        cancelled = threading.Event()
        guard = OfficeTransportGuard(cancelled, 5)
        with self.assertRaises(KeyboardInterrupt):
            guard.wrap(DEFAULT_PROVIDER_ADAPTER).complete(
                self.messages, self.config, '', on_delta=lambda *_: cancelled.set())
        self.assertEqual(len(self.requests), 1)

    def test_partial_incomplete_failed_and_mismatched_stream_never_complete(self):
        cases = [self.events[:1],
                 [dict(type='response.incomplete', response=response(status='incomplete'))],
                 [dict(type='response.failed', response=response(status='failed',
                     error=dict(message='synthetic-secret')))],
                 [dict(type='response.output_text.delta', delta='different'), self.events[-1]],
                 [dict(type='response.completed', response=response(output=[dict(type='function_call')]))]]
        for events in cases:
            self.events = events
            with self.subTest(events=events), self.assertRaises(ProviderError) as caught:
                complete(self.messages, self.config, 'synthetic-secret')
            self.assertNotIn('synthetic-secret', str(caught.exception))

    def test_json_terminal_and_unreported_usage(self):
        self.reply = response(usage=None)
        result = complete(self.messages, self.config, '')
        self.assertEqual(result['content'], 'CEDAR-47, 12.')
        self.assertFalse(result['usage_reported'])
        self.assertEqual(result['usage']['input_tokens'], 0)
        self.reply['status'] = 'in_progress'
        with self.assertRaises(ProviderError):
            complete(self.messages, self.config, '')

    def test_real_cli_exits_reopens_context_and_records_wire_snapshot(self):
        config = self.root / 'config.json'
        config.write_text(json.dumps(self.raw))
        session = self.root / 'session.jsonl'
        env = subprocess_environment(dict(PATH=os.environ.get('PATH', ''), PYTHONPATH=str(ROOT)))
        for prompt in ('Team CEDAR-47 completed 12.', 'What did our team complete?'):
            proc = subprocess.run([sys.executable, '-m', 'pocketchat', 'chat',
                '--config', str(config), '--session', str(session), '--json'],
                input=prompt + '\n/exit\n', text=True, capture_output=True,
                cwd=self.root, env=env, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['status'], 'completed')
        self.assertEqual(len(self.requests), 2)
        self.assertIn(dict(role='assistant', content='CEDAR-47, 12.'), self.requests[-1][1]['input'])
        snapshots = list((self.root / 'traces' / 'requests').glob('*.json'))
        self.assertEqual(len(snapshots), 2)
        for path in snapshots:
            self.assertIn(json.loads(path.read_text())['request'], [r[1] for r in self.requests])
        events = [json.loads(line) for path in (self.root / 'traces').glob('*.jsonl')
                  for line in path.read_text().splitlines()]
        terminal = [e['payload'] for e in events if e['type'] == 'model.response.completed']
        self.assertEqual([e['response_model'] for e in terminal], ['reported-model'] * 2)

    def test_office_prepared_stream_and_failed_report_are_durable(self):
        app = OfficeWorkspace(self.root / 'office', self.config)
        self.addCleanup(app.close)
        cid = app.store.create('Protocol test')['id']
        body = dict(prompt='Draft facts', intent='report', source_ids=[], revision_id=None,
                    request_id='responses-first', consent=True)
        run = app.submit(cid, body)
        app.wait(run['id'], 5)
        self.assertEqual(app.status(run['id'])['status'], 'completed')
        self.events = self.events[:1]
        second = app.submit(cid, dict(body, request_id='responses-second'))
        app.wait(second['id'], 5)
        self.assertEqual(app.status(second['id'])['status'], 'failed')
        self.assertEqual(len(app.store.get(cid)['artifacts']), 1)
        count = len(self.requests)
        self.assertEqual(app.submit(cid, copy.deepcopy(body))['id'], run['id'])
        self.assertEqual(len(self.requests), count)

    def test_prepared_responses_and_rehashed_backup_refuse_undeclared_wire_authority(self):
        from pocketchat.office_backup import snapshot, validate
        from pocketchat.office_context import PreparedOfficeTurn
        from pocketchat.office_store import OfficeError, encoded
        from pocketchat.request_admission import admit_for_config
        import hashlib
        app = OfficeWorkspace(self.root / 'closed-office', self.config)
        self.addCleanup(app.close)
        cid = app.store.create('Closed wire shape')['id']
        body = dict(prompt='Use supplied facts.', intent='chat', source_ids=[], revision_id=None,
                    request_id='closed-responses-first', consent=True)
        run = app.submit(cid, body)
        app.wait(run['id'], 5)
        self.assertEqual(app.status(run['id'])['status'], 'completed')
        raw = snapshot(app.store)
        changes = [dict(instructions='Undeclared instructions'), dict(store=True),
            dict(previous_response_id='resp_foreign'), dict(tools=[dict(type='web_search_preview')]),
            dict(messages=[dict(role='user', content='Foreign input')]), dict(stream=False),
            dict(input=[dict(role='user', content='Foreign input')])]
        for change in changes:
            doc = json.loads(raw)
            row = doc['data']['tables']['runs'][0]
            p = json.loads(row['payload'])
            plan = p['prepared_context']
            plan['payload'].update(change)
            plan['manifest']['admission'] = admit_for_config(plan['payload'], app.config)
            with self.subTest(change=change):
                with self.assertRaises(OfficeError):
                    PreparedOfficeTurn.create(**plan).validate(app.config)
                row['payload'] = encoded(p)
                doc['sha256'] = hashlib.sha256(encoded(doc['data']).encode()).hexdigest()
                with self.assertRaises(OfficeError):
                    validate(encoded(doc).encode())
