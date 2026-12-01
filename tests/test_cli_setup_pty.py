"""Real POSIX terminal journeys; loopback providers verify wiring only."""
import errno
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest
from http.server import BaseHTTPRequestHandler

from tests import _helpers as hp

try:
    import pty
except ImportError:
    pty = None

ROOT = Path(__file__).resolve().parents[1]


class TerminalProcess:
    def __init__(self, cwd, args=(), fallback=True):
        self.master, slave = pty.openpty()
        env = hp.subprocess_environment({'PATH': os.environ.get('PATH', ''),
            'HOME': str(cwd / 'home'), 'USERPROFILE': str(cwd / 'home'),
            'PTY_TEST_KEY': 'PRIVATE_SENTINEL_DO_NOT_ECHO', 'PYTHONPATH': str(ROOT), 'PYTHONUNBUFFERED': '1', 'TERM': 'xterm-256color'})
        command = [sys.executable, '-u']
        if fallback:
            # Exercise the genuine no-curses fallback in a fresh interpreter.
            command += ['-c', "import sys;sys.modules['curses']=None;from pocketchat.cli import main;raise SystemExit(main())"]
        else:
            command += ['-m', 'pocketchat']
        self.process = subprocess.Popen(command + list(args), cwd=cwd, env=env,
            stdin=slave, stdout=slave, stderr=slave, close_fds=True)
        os.close(slave)
        self.output = ''
        self.position = 0

    def send(self, line):
        os.write(self.master, line.encode())

    def until(self, text, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            found = self.output.find(text, self.position)
            if found >= 0:
                self.position = found + len(text)
                return
            if select.select([self.master], [], [], 0.1)[0]:
                try:
                    data = os.read(self.master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                if not data:
                    break
                self.output += data.decode('utf-8', errors='replace')
        raise AssertionError('Missing %r; process=%r; terminal tail=%r' %
                             (text, self.process.poll(), self.output[-5000:]))

    def finish(self):
        deadline = time.monotonic() + 8
        while self.process.poll() is None and time.monotonic() < deadline:
            if select.select([self.master], [], [], 0.1)[0]:
                try:
                    data = os.read(self.master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                self.output += data.decode('utf-8', errors='replace')
        result = self.process.wait(timeout=1)
        self.close()
        return result

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        if self.master is not None:
            os.close(self.master)
            self.master = None


@unittest.skipUnless(pty is not None and os.name == 'posix', 'POSIX PTY required')
class TerminalJourneyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'home').mkdir()
        self.path = self.root / 'custom.json'
        self.requests = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(handler):
                body = json.loads(handler.rfile.read(int(handler.headers['Content-Length'])))
                requests.append((handler.path, body))
                if body['model'] == 'missing':
                    code = 404
                    payload = {'error': {'code': 'model_not_found', 'message': 'PRIVATE_SENTINEL_DO_NOT_ECHO'}}
                else:
                    code = 200
                    payload = {'choices': [{'message': {'content': 'terminal provider reply'}, 'finish_reason': 'stop'}]}
                data = json.dumps(payload).encode()
                handler.send_response(code)
                handler.send_header('Content-Type', 'application/json')
                handler.send_header('Content-Length', str(len(data)))
                handler.end_headers()
                handler.wfile.write(data)

            def log_message(*args):
                pass

        self.server = hp.StubHTTPServer(Handler)
        self.addCleanup(self.server.close)

    def terminal(self, args=(), fallback=True):
        t = TerminalProcess(self.root, args, fallback)
        self.addCleanup(t.close)
        return t

    def configure(self, t, initial_model='first-model', credential='none'):
        t.until('Service:')
        for prompt, answer in [('Base URL', '2'), ('Credential environment',
            'http://127.0.0.1:%d/api/v1' % self.server.port),
            ('Model ID', credential), ('Profile name', initial_model),
            ('Save these settings?', 'local')]:
            t.send(answer + '\n')
            t.until(prompt)
        self.assertEqual(self.requests, [])
        t.send('y\n')
        t.until('Start chat now?')
        self.assertTrue(self.path.exists())
        self.assertEqual(self.requests, [])
        self.assertFalse((self.root / 'sessions').exists())
        t.send('y\n')

    def test_no_config_setup_first_chat_temporary_switch_and_restart_history(self):
        t = self.terminal(['--config', str(self.path)])
        t.until('Run setup now?')
        t.send('y\n')
        self.configure(t)
        t.until('agent> ')
        t.send('first question\n')
        t.until('terminal provider reply')
        t.until('First reply completed.')
        t.until('agent> ')
        t.send('/model --id manual-model\n')
        t.until('agent> ')
        t.send('/status\n')
        t.until('Effective model: manual-model')
        t.until('agent> ')
        self.assertEqual(len(self.requests), 1)
        t.send('/exit\n')
        self.assertEqual(t.finish(), 0)
        self.assertEqual(json.loads(self.path.read_text())['profiles']['local']['model'], 'first-model')
        self.assertFalse((self.root / '.pocketchat').exists())
        t2 = self.terminal(['--config', str(self.path)])
        t2.until('Effective model: first-model')
        t2.until('agent> ')
        t2.send('second question\n')
        t2.until('terminal provider reply')
        t2.until('agent> ')
        t2.send('/exit\n')
        self.assertEqual(t2.finish(), 0)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[0][0], '/api/v1/chat/completions')
        self.assertEqual(self.requests[1][1]['model'], 'first-model')
        self.assertEqual([m['content'] for m in self.requests[1][1]['messages'] if m['role'] == 'user'],
                         ['first question', 'second question'])
        history = [json.loads(line) for line in (self.root / 'sessions/main.jsonl').read_text().splitlines()]
        self.assertEqual(len(history), 5)
        events = [json.loads(line) for path in (self.root / 'traces').glob('*.jsonl') for line in path.read_text().splitlines()]
        self.assertEqual(sum(e['type'] == 'run.finished' and e['payload']['status'] == 'completed' for e in events), 2)

    def test_failed_turn_can_be_corrected_without_replay(self):
        t = self.terminal(['setup', '--config', str(self.path)])
        self.configure(t, 'missing', credential='PTY_TEST_KEY')
        t.until('agent> ')
        t.send('failed question\n')
        t.until('model_not_found')
        t.until('agent> ')
        t.send('/model --id corrected\n')
        t.until('agent> ')
        self.assertEqual(len(self.requests), 1)
        t.send('new explicit question\n')
        t.until('terminal provider reply')
        t.until('agent> ')
        t.send('/exit\n')
        self.assertEqual(t.finish(), 0)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[1][1]['model'], 'corrected')
        self.assertNotIn('PRIVATE_SENTINEL_DO_NOT_ECHO', t.output)
        for path in self.root.rglob('*.jsonl'):
            self.assertNotIn('PRIVATE_SENTINEL_DO_NOT_ECHO', path.read_text())

    def test_real_curses_chat_and_config_revisit(self):
        t = self.terminal(['setup', '--config', str(self.path)], fallback=False)
        self.configure(t)
        t.until('PocketChat')
        t.send('/config\n')
        t.until('Choose: list / add / edit')
        self.assertEqual(self.requests, [])
        t.send('return\n')
        t.until('Configuration returned')
        t.send('curses question\n')
        t.until('terminal provider reply')
        self.assertEqual(len(self.requests), 1)
        t.send('\x04')
        self.assertEqual(t.finish(), 0)

    def test_cancel_at_first_step_has_no_artifacts(self):
        t = self.terminal(['setup', '--config', str(self.path)])
        t.until('Service:')
        t.send('/cancel\n')
        self.assertEqual(t.finish(), 2)
        # HOME is an explicit fixture; cancellation must add no product artifacts.
        self.assertEqual([p.name for p in self.root.iterdir()], ['home'])

    def test_existing_settings_and_declined_save_preserve_draft_through_restart(self):
        raw = {'schema_version': '2', 'default_profile': 'local', 'profiles': {
            'local': {'base_url': 'http://127.0.0.1:%d/api/v1' % self.server.port,
                      'model': 'old-model', 'requires_api_key': False,
                      'max_turn_tokens': 1000}}}
        self.path.write_text(json.dumps(raw))
        before = self.path.read_bytes()
        history = self.root / 'saved-history.jsonl'
        history.write_text('retained history')
        t = self.terminal(['setup', '--config', str(self.path)])
        t.until('Choose: list / add / edit')
        t.send('add\n')
        t.until('Service:')
        t.send('3\n')
        t.until('Choose: list / add / edit')
        self.assertEqual(self.path.read_bytes(), before)
        t.send('add\n')
        t.until('Service:')
        t.send('2\n')
        t.until('Base URL')
        t.send('http://127.0.0.1:%d/api/v1\n' % self.server.port)
        t.until('Credential environment')
        t.send('none\n')
        t.until('Model ID')
        t.send('new-model\n')
        t.until('Profile name')
        t.send('pending\n')
        t.until('Set as startup default?')
        t.send('y\n')
        t.until('Save these settings?')
        t.send('n\n')
        t.until('Profile name [Keep: pending]')
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.requests, [])
        t.send('corrected\n')
        t.until('Set as startup default?')
        t.send('\n')
        t.until('Save these settings?')
        t.send('y\n')
        t.until('Start chat now?')
        t.send('n\n')
        self.assertEqual(t.finish(), 0)
        saved = json.loads(self.path.read_text())
        self.assertEqual(saved['default_profile'], 'corrected')
        self.assertEqual(saved['profiles']['local'], raw['profiles']['local'])
        self.assertEqual(saved['profiles']['corrected']['model'], 'new-model')
        reopened = self.terminal(['setup', '--config', str(self.path)])
        reopened.until('corrected [startup default] model=new-model')
        reopened.until('Choose: list / add / edit')
        reopened.send('return\n')
        self.assertEqual(reopened.finish(), 0)
        self.assertEqual(history.read_text(), 'retained history')
        self.assertFalse((self.root / 'sessions').exists())
        self.assertFalse((self.root / 'traces').exists())
        self.assertEqual(self.requests, [])
