"""Shared agent configuration, readiness and recovery boundaries."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pocketchat.agent import AgentState
from pocketchat.config import load_config
from pocketchat.tui import AgentTUI, TUIUnavailable
from tests import _helpers as hp
from pocketchat import config as cfg

try:
    import curses as _available_curses
except ImportError:
    _available_curses = None


TRANSACTIONS_AVAILABLE = (os.name == "posix" and cfg._SAFE_DIR_FD
                          and getattr(os, "O_NOFOLLOW", 0)
                          and getattr(os, "O_DIRECTORY", 0))
requires_transactions = unittest.skipUnless(
    TRANSACTIONS_AVAILABLE, "requires protected config transaction capabilities")


class FirstUseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'pocketchat.json'

    def write(self):
        self.path.write_text(json.dumps({'schema_version': '2', 'default_profile': 'a',
            'profiles': {n: {'model': n, 'base_url': 'http://localhost:1/v1',
                            'requires_api_key': False} for n in ('a', 'b')}}))

    def controller(self):
        self.write()
        config = load_config(self.path)
        tui = AgentTUI(AgentState('a', 'a', 'main'), config['profiles'],
                       {n: p['model'] for n, p in config['profiles'].items()},
                       config=config, workspace=self.root, trusted_input=True)
        # Assignment preserves construction compatibility for existing callers.
        tui.config_path = self.path
        tui.config_provenance = 'explicit --config'
        self.addCleanup(tui.close)
        return tui

    def test_missing_agent_config_offers_explicit_setup_without_creating_files(self):
        result = hp.run_cli(['--config', str(self.path)], self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn('pocketchat setup', result.stderr)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_setup_quiet_refuses_without_prompt(self):
        result = hp.run_cli(['setup', '--quiet', '--config', str(self.path)], self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn('interactive', result.stderr)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invalid_local_config_does_not_fall_back_to_user_config(self):
        self.path.write_text('{invalid')
        result = hp.run_cli([], self.root)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.path.read_text(), '{invalid')

    def test_status_is_offline_and_reports_authority_and_credential(self):
        tui = self.controller()
        with mock.patch('socket.create_connection', side_effect=AssertionError('network')):
            reply = tui.run_command('/status')
        for expected in ('explicit --config', 'Startup default: a', 'not required', 'not tested', 'same as loaded'):
            self.assertIn(expected, reply)
        self.assertEqual([p.name for p in self.root.iterdir()], ['pocketchat.json'])

    def test_manual_model_is_effective_in_prepared_session_without_config_write(self):
        tui = self.controller()
        before = self.path.read_bytes()
        tui.run_command('/model --id manual')
        self.assertEqual(tui._prepare_session(), '')
        self.assertEqual(tui._session.config['model'], 'manual')
        self.assertEqual(self.path.read_bytes(), before)

    @requires_transactions
    def test_manager_save_does_not_apply_until_explicit(self):
        tui = self.controller()
        method = getattr(tui, 'manage_configuration', None)
        self.assertTrue(callable(method), 'shared configuration manager is missing')
        method(reader=io.StringIO('edit\na\n\n\nchanged\ny\nn\n'), output=io.StringIO())
        self.assertEqual(tui.state.model, 'a')
        self.assertEqual(tui.config['profiles']['a']['model'], 'a')
        self.assertIn('changed;', tui.run_command('/status'))
        method(reader=io.StringIO('use\na\n'), output=io.StringIO())
        self.assertEqual(tui.state.model, 'changed')
        self.assertEqual(tui.config['profiles']['a']['model'], 'changed')

    def test_still_alive_worker_blocks_manager_and_manual_selection(self):
        tui = self.controller()
        worker = mock.Mock()
        worker.is_alive.return_value = True
        tui._worker = worker
        self.addCleanup(setattr, tui, '_worker', None)
        with mock.patch('pocketchat.cli_setup.run_setup', side_effect=AssertionError('must not open')):
            self.assertIn('already running', tui.run_command('/config'))
            self.assertIn('already running', tui.run_command('/model --id changed'))
        self.assertEqual(tui.state.model, 'a')
        tui._worker = None

    def test_missing_key_before_send_has_no_session_or_trace(self):
        tui = self.controller()
        p = tui.config['profiles']['a']
        p['requires_api_key'] = True
        p['api_key_env'] = 'ABSENT_SETUP_TEST_KEY'
        with mock.patch.dict('os.environ', {}, clear=True):
            reply = tui.send('hello')
        self.assertIn('restart', reply)
        self.assertIn('ABSENT_SETUP_TEST_KEY', reply)
        self.assertFalse((self.root / 'sessions').exists())
        self.assertFalse((self.root / 'traces').exists())

    @requires_transactions
    def test_missing_config_trusted_line_entry_runs_setup_then_returns(self):
        with mock.patch('pocketchat.cli._trusted_terminal', return_value=True, create=True):
            result = hp.run_cli(['--config', str(self.path)], self.root,
                stdin='y\n2\nhttp://localhost:1/v1\nnone\na\na\ny\nn\n', stdin_isatty=True,
                run_tui=mock.Mock(side_effect=TUIUnavailable('fallback')))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.path.exists())
        self.assertFalse((self.root / 'sessions').exists())

    def test_line_manual_selection_and_status_do_not_send(self):
        self.write()
        before = self.path.read_bytes()
        result = hp.run_cli(['--config', str(self.path)], self.root,
                            stdin='/model --id manual\n/status\n/exit\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Effective model: manual', result.stdout)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((self.root / 'sessions').exists())

    def test_line_config_rejects_untrusted_pipe(self):
        self.write()
        result = hp.run_cli(['--config', str(self.path)], self.root, stdin='/config\n/exit\n')
        self.assertIn('trusted interactive', result.stdout)

    @unittest.skipUnless(_available_curses is not None, "requires curses renderer")
    def test_curses_manager_suspends_and_restores_terminal(self):
        from pocketchat import curses_ui
        tui = self.controller()
        screen = mock.Mock()
        helper = getattr(curses_ui, 'terminal_configuration', None)
        self.assertTrue(callable(helper), 'curses configuration suspension is missing')
        with mock.patch.object(curses_ui.curses, 'def_prog_mode') as save, \
                mock.patch.object(curses_ui.curses, 'endwin') as end, \
                mock.patch.object(curses_ui.curses, 'reset_prog_mode') as restore, \
                mock.patch.object(tui, 'manage_configuration', return_value='returned') as manage:
            helper(screen, tui)
        save.assert_called_once()
        end.assert_called_once()
        restore.assert_called_once()
        manage.assert_called_once()


    def test_ready_banner_discloses_sample_and_paths_before_send(self):
        self.write()
        result = hp.run_cli(['--config', str(self.path)], self.root, stdin='/exit\n')
        self.assertEqual(result.returncode, 0)
        self.assertIn('Example question (not sent)', result.stdout)
        self.assertIn(str(self.root / 'sessions'), result.stdout)
        self.assertIn(str(self.root / 'traces'), result.stdout)

    @unittest.skipUnless(_available_curses is not None, "requires curses renderer")
    def test_manual_picker_prefills_unambiguous_command(self):
        from pocketchat.curses_ui import InputState, apply_key
        tui = self.controller()
        tui.open_model_picker()
        tui.move_picker(2)
        state = InputState()
        apply_key(tui, state, '\n')
        self.assertEqual(state.text, '/model --id ')
        self.assertEqual(tui.state.model, 'a')

    def test_unsupported_manager_keeps_loaded_runtime_and_configuration(self):
        tui = self.controller()
        before = self.path.read_bytes()
        loaded = tui.config
        output = io.StringIO()
        with mock.patch.object(cfg, '_SAFE_DIR_FD', False), \
                mock.patch('socket.create_connection', side_effect=AssertionError('network')):
            tui.manage_configuration(reader=io.StringIO('edit\na\n'), output=output)
        self.assertIs(tui.config, loaded)
        self.assertEqual(tui.state.model, 'a')
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn('unsupported safe write', output.getvalue())
        self.assertEqual([p.name for p in self.root.iterdir()], ['pocketchat.json'])
