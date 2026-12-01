"""CLI O1 terminal setup and shared manager contract."""
import importlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import _helpers as hp
from pocketchat import config as cfg


TRANSACTIONS_AVAILABLE = (os.name == "posix" and cfg._SAFE_DIR_FD
                          and getattr(os, "O_NOFOLLOW", 0)
                          and getattr(os, "O_DIRECTORY", 0))
requires_transactions = unittest.skipUnless(
    TRANSACTIONS_AVAILABLE, "requires protected config transaction capabilities")


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'pocketchat.json'

    def flow(self, answers, **kwargs):
        try:
            module = importlib.import_module('pocketchat.cli_setup')
        except ModuleNotFoundError:
            module = None
        self.assertIsNotNone(module, 'the shared terminal setup module is missing')
        stream = io.StringIO(answers)
        out = io.StringIO()
        result = module.run_setup(self.path, 'explicit --config',
                                  reader=stream, output=out, **kwargs)
        return result, out.getvalue()

    def test_setup_pipe_refuses_with_actionable_message_and_no_artifacts(self):
        result = hp.run_cli(['setup', '--config', str(self.path)], self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn('interactive', result.stderr)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_cancel_and_eof_leave_no_artifacts(self):
        for answers in ('/cancel\n', '', '2\nhttp://localhost:1234/v1\n/back\n/cancel\n'):
            with self.subTest(answers=answers):
                result, output = self.flow(answers)
                self.assertTrue(result.cancelled)
                self.assertEqual(list(self.root.iterdir()), [])
                self.assertIn('explicit --config', output)

    @requires_transactions
    def test_create_local_profile_without_key_or_network(self):
        with mock.patch('socket.create_connection', side_effect=AssertionError('network')):
            result, output = self.flow('2\nhttp://127.0.0.1:1234/api/v1\nnone\nmy-model\nlocal\ny\nn\n')
        self.assertTrue(result.saved, output)
        self.assertFalse(result.start_chat)
        raw = json.loads(self.path.read_text())
        self.assertEqual(list(raw['profiles']), ['local'])
        self.assertEqual(raw['default_profile'], 'local')
        self.assertFalse(raw['profiles']['local']['requires_api_key'])
        self.assertEqual(raw['profiles']['local']['base_url'], 'http://127.0.0.1:1234/api/v1')
        self.assertEqual([p.name for p in self.root.iterdir()], ['pocketchat.json'])
        self.assertIn('not required', output)

    @requires_transactions
    def test_missing_key_saves_name_only_and_explains_restart(self):
        with mock.patch.dict('os.environ', {}, clear=True):
            result, output = self.flow('1\nhttps://example.invalid/v1\nMISSING_KEY\nmanual-model\napi\ny\ny\n')
        self.assertTrue(result.saved, output)
        self.assertFalse(result.start_chat)
        self.assertIn('restart', output.lower())
        self.assertIn('PowerShell', output)
        self.assertIn('MISSING_KEY', self.path.read_text())

    @requires_transactions
    def test_editor_rejects_sensitive_url_and_reprompts(self):
        result, output = self.flow('1\nhttps://name:secret@example.invalid/v1?key=secret\nhttps://example.invalid/v1\nnone\nm\np\ny\nn\n')
        self.assertTrue(result.saved, output)
        self.assertNotIn('secret', output)
        self.assertNotIn('secret', self.path.read_text())

    @requires_transactions
    def test_edit_preserves_advanced_other_profiles_and_root(self):
        raw = {'schema_version': '2', 'name': 'custom', 'system_prompt': 'Keep me',
               'default_profile': 'a', 'profiles': {
                   'a': {'base_url': 'https://example.invalid/v1', 'model': 'old',
                         'requires_api_key': False, 'retry_max_attempts': 3,
                         'max_turn_tokens': 1000},
                   'b': {'base_url': 'http://localhost:1234/v1', 'model': 'b',
                         'requires_api_key': False}}}
        self.path.write_text(json.dumps(raw))
        result, output = self.flow('edit\na\n\n\nnew-model\ny\nn\n', current_profile='a', live=True)
        self.assertTrue(result.saved, output)
        saved = json.loads(self.path.read_text())
        raw['profiles']['a']['model'] = 'new-model'
        self.assertEqual(saved, raw)
        self.assertIsNone(result.applied_config)

    @requires_transactions
    def test_remove_current_and_default_preserves_history(self):
        self.path.write_text(json.dumps({'schema_version': '2', 'default_profile': 'a',
            'profiles': {'a': {'base_url': 'http://localhost/v1', 'model': 'a',
                               'requires_api_key': False}}}))
        history = self.root / 'history.jsonl'
        history.write_text('retained')
        before = self.path.read_bytes()
        result, output = self.flow('remove\na\nreturn\n', current_profile='a', live=True)
        self.assertFalse(result.saved)
        self.assertIn('cannot remove', output.lower())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(history.read_text(), 'retained')

    @requires_transactions
    def test_keep_preserves_credential_names_matching_none_sentinel(self):
        for env_name in ('NONE', 'None', 'none'):
            with self.subTest(env_name=env_name):
                raw = {'schema_version': '2', 'default_profile': 'a', 'profiles': {
                    'a': {'base_url': 'https://example.invalid/v1', 'model': 'm',
                          'api_key_env': env_name, 'requires_api_key': True}}}
                self.path.write_text(json.dumps(raw))
                with mock.patch.dict('os.environ', {}, clear=True), mock.patch(
                        'socket.create_connection', side_effect=AssertionError('network')):
                    result, output = self.flow('edit\na\n\n\n\ny\nn\n',
                                               current_profile='a', live=True)
                self.assertTrue(result.saved, output)
                self.assertEqual(json.loads(self.path.read_text()), raw)
                self.assertIsNone(result.applied_config)

    @requires_transactions
    def test_explicit_none_disables_a_sentinel_named_credential(self):
        for env_name in ('NONE', 'None', 'none'):
            for model_answers in ('\n', '/back\n\n\n'):
                with self.subTest(env_name=env_name, model_answers=model_answers):
                    raw = {'schema_version': '2', 'default_profile': 'a', 'profiles': {
                        'a': {'base_url': 'https://example.invalid/v1', 'model': 'm',
                              'api_key_env': env_name, 'requires_api_key': True}}}
                    self.path.write_text(json.dumps(raw))
                    with mock.patch.dict('os.environ', {}, clear=True), mock.patch(
                            'socket.create_connection', side_effect=AssertionError('network')):
                        result, output = self.flow(
                            'edit\na\n\nnone\n' + model_answers + 'y\nn\n',
                            current_profile='a', live=True)
                    self.assertTrue(result.saved, output)
                    raw['profiles']['a'].pop('api_key_env')
                    raw['profiles']['a']['requires_api_key'] = False
                    self.assertEqual(json.loads(self.path.read_text()), raw)
                    self.assertIsNone(result.applied_config)

    @requires_transactions
    def test_legacy_schema_is_read_only(self):
        self.path.write_text(json.dumps({'schema_version': '1', 'name': 'old',
            'provider': {'base_url': 'http://localhost/v1', 'model': 'a',
                         'requires_api_key': False}}))
        before = self.path.read_bytes()
        result, output = self.flow('edit\n')
        self.assertTrue(result.cancelled)
        self.assertIn('separate', output)
        self.assertEqual(self.path.read_bytes(), before)


    @requires_transactions
    def test_back_from_review_keeps_draft_and_returns_to_last_field(self):
        result, output = self.flow('2\nhttp://localhost:1234/v1\nnone\nm\nold-name\n/back\nnew-name\ny\nn\n')
        self.assertTrue(result.saved, output)
        self.assertEqual(list(json.loads(self.path.read_text())['profiles']), ['new-name'])

    @requires_transactions
    def test_back_after_save_returns_without_applying(self):
        result, output = self.flow('2\nhttp://localhost:1234/v1\nnone\nm\np\ny\n/back\n')
        self.assertTrue(result.saved, output)
        self.assertFalse(result.cancelled)
        self.assertFalse(result.start_chat)
        self.assertTrue(self.path.exists())


    @requires_transactions
    def test_legacy_sensitive_endpoint_is_not_echoed_as_edit_default(self):
        self.path.write_text(json.dumps({'schema_version': '2', 'default_profile': 'a',
            'profiles': {'a': {'base_url': 'https://u:PRIVATE_ENDPOINT_TOKEN@example.invalid/v1?key=PRIVATE_ENDPOINT_TOKEN',
                               'model': 'm', 'requires_api_key': False}}}))
        result, output = self.flow('edit\na\n/cancel\n', current_profile='a', live=True)
        self.assertTrue(result.cancelled)
        self.assertNotIn('PRIVATE_ENDPOINT_TOKEN', output)


    @requires_transactions
    def test_add_remove_and_default_are_explicit_and_retain_history(self):
        self.flow('2\nhttp://localhost:1234/v1\nnone\nm\na\ny\nn\n')
        history = self.root / 'preserved-history.jsonl'
        history.write_text('history stays')
        result, output = self.flow('add\n1\nhttps://example.invalid/v1\nnone\nother-model\nb\nn\ny\nn\n', current_profile='a', live=True)
        self.assertTrue(result.saved, output)
        raw = json.loads(self.path.read_text())
        self.assertEqual(raw['default_profile'], 'a')
        self.assertEqual(set(raw['profiles']), {'a', 'b'})
        result, output = self.flow('default\nb\ny\nn\n', current_profile='a', live=True)
        self.assertTrue(result.saved, output)
        self.assertIsNone(result.applied_config)
        self.assertEqual(json.loads(self.path.read_text())['default_profile'], 'b')
        self.flow('default\na\ny\nn\n', current_profile='a', live=True)
        result, output = self.flow('remove\nb\ny\nn\n', current_profile='a', live=True)
        self.assertTrue(result.saved, output)
        self.assertEqual(list(json.loads(self.path.read_text())['profiles']), ['a'])
        self.assertEqual(history.read_text(), 'history stays')

    @requires_transactions
    def test_present_credential_value_never_enters_output_or_configuration(self):
        with mock.patch.dict('os.environ', {'ONLY_ENV_NAME': 'PRIVATE_CREDENTIAL_SENTINEL'}):
            result, output = self.flow('1\nhttps://example.invalid/v1\nONLY_ENV_NAME\nm\np\ny\nn\n')
        self.assertTrue(result.saved, output)
        self.assertIn('present', output)
        self.assertNotIn('PRIVATE_CREDENTIAL_SENTINEL', output + self.path.read_text())

    @requires_transactions
    def test_save_readback_uncertainty_blocks_apply_and_returns_refusal(self):
        from pocketchat.config import ConfigWriteError
        with mock.patch('pocketchat.config.write_config_document', side_effect=ConfigWriteError(
                'save outcome unknown', 'may have changed')):
            result, output = self.flow('2\nhttp://localhost:1234/v1\nnone\nm\np\ny\n')
        self.assertTrue(result.cancelled)
        self.assertIsNone(result.applied_config)
        self.assertIn('save outcome unknown', output)

    def test_plain_picker_accepts_manual_id_without_saving(self):
        from pocketchat.cli_setup import choose_model
        from pocketchat.agent import AgentState
        from pocketchat.tui import AgentTUI
        tui = AgentTUI(AgentState('a', 'a', 'main'), {'a': {'model': 'a'}}, {'a': 'a'})
        choose_model(tui, reader=io.StringIO('2\nmanual\n'), output=io.StringIO())
        self.assertEqual(tui.state.model, 'manual')
        self.assertEqual(list(self.root.iterdir()), [])

    @requires_transactions
    def test_existing_choice_returns_to_pinned_manager_without_writes_or_network(self):
        self.flow('2\nhttp://localhost:1234/v1\nnone\nm\na\ny\nn\n')
        before = self.path.read_bytes()
        with mock.patch('socket.create_connection', side_effect=AssertionError('network')):
            result, output = self.flow('add\n3\nuse\na\n', current_profile='a', live=True)
        self.assertIsNotNone(result.applied_config, output)
        self.assertEqual(result.profile, 'a')
        self.assertFalse(result.saved)
        self.assertFalse(result.cancelled)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.root.iterdir()], ['pocketchat.json'])

    @requires_transactions
    def test_existing_choice_with_missing_target_explains_explicit_config_route(self):
        result, output = self.flow('3\n/cancel\n')
        self.assertTrue(result.cancelled)
        self.assertIn('No configuration exists at this target', output)
        self.assertIn('pocketchat setup --config FILE', output)
        self.assertEqual(list(self.root.iterdir()), [])

    @requires_transactions
    def test_declined_first_save_keeps_draft_until_explicit_save(self):
        with mock.patch('socket.create_connection', side_effect=AssertionError('network')):
            result, output = self.flow(
                '2\nhttp://localhost:1234/api/v1\nnone\noriginal-model\noriginal\n'
                'n\ncorrected\ny\nn\n')
        self.assertTrue(result.saved, output)
        raw = json.loads(self.path.read_text())
        self.assertEqual(raw['default_profile'], 'corrected')
        self.assertEqual(raw['profiles'], {'corrected': {
            'base_url': 'http://localhost:1234/api/v1', 'requires_api_key': False,
            'model': 'original-model'}})
        self.assertFalse(result.start_chat)
        self.assertEqual(output.count('Service:'), 1)

    @requires_transactions
    def test_declined_add_save_keeps_default_choice_and_other_profiles(self):
        self.flow('2\nhttp://localhost:1234/v1\nnone\nm\na\ny\nn\n')
        before = json.loads(self.path.read_text())
        history = self.root / 'history.jsonl'
        history.write_text('retained')
        result, output = self.flow(
            'add\n2\nhttp://localhost:1234/api/v1\nnone\nnew-model\nb\n'
            'y\nn\ncorrected\n\ny\nn\n', current_profile='a', live=True)
        self.assertTrue(result.saved, output)
        saved = json.loads(self.path.read_text())
        self.assertEqual(saved['default_profile'], 'corrected')
        self.assertEqual(saved['profiles']['a'], before['profiles']['a'])
        self.assertEqual(saved['profiles']['corrected']['model'], 'new-model')
        self.assertIsNone(result.applied_config)
        self.assertEqual(history.read_text(), 'retained')

    @requires_transactions
    def test_declined_edit_save_keeps_draft_and_untouched_advanced_fields(self):
        raw = {'schema_version': '2', 'default_profile': 'a', 'profiles': {
            'a': {'base_url': 'http://localhost:1234/v1', 'model': 'old',
                  'requires_api_key': False, 'max_turn_tokens': 1000}}}
        self.path.write_text(json.dumps(raw))
        result, output = self.flow(
            'edit\na\nhttp://localhost:1234/api/v1\n\nfirst-edit\nn\ncorrected\ny\nn\n',
            current_profile='a', live=True)
        self.assertTrue(result.saved, output)
        raw['profiles']['a'].update(base_url='http://localhost:1234/api/v1', model='corrected')
        self.assertEqual(json.loads(self.path.read_text()), raw)
        self.assertIsNone(result.applied_config)

    @requires_transactions
    def test_cancel_after_declined_save_preserves_original_or_absent_file(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.flow('2\nhttp://localhost:1234/v1\nnone\nm\na\ny\nn\n')
                before = self.path.read_bytes() if existing else None
                answers = ('add\n' if existing else '') + (
                    '2\nhttp://localhost:1234/api/v1\nnone\nnew-model\nb\n'
                    + ('n\n' if existing else '') + 'n\n/cancel\n')
                result, output = self.flow(answers, current_profile='a' if existing else None, live=existing)
                self.assertTrue(result.cancelled, output)
                self.assertFalse(result.saved)
                self.assertIsNone(result.applied_config)
                self.assertEqual(self.path.read_bytes() if self.path.exists() else None, before)

    @requires_transactions
    def test_back_at_first_new_profile_field_returns_to_manager(self):
        self.flow('2\nhttp://localhost:1234/v1\nnone\nm\na\ny\nn\n')
        before = self.path.read_bytes()
        result, output = self.flow('add\n/back\nreturn\n', current_profile='a', live=True)
        self.assertFalse(result.saved, output)
        self.assertFalse(result.cancelled)
        self.assertIsNone(result.applied_config)
        self.assertEqual(self.path.read_bytes(), before)


class UnsupportedSetupHostTests(unittest.TestCase):
    def test_setup_refuses_without_input_network_writes_or_activation(self):
        from pocketchat.cli_setup import run_setup
        for existing in (False, True):
            with self.subTest(existing=existing), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = root / 'config.json'
                original = json.dumps({'schema_version': '2', 'default_profile': 'a',
                    'profiles': {'a': {'model': 'old', 'base_url': 'http://localhost:1/v1',
                                       'requires_api_key': False}}}).encode()
                if existing:
                    path.write_bytes(original)
                output = io.StringIO()
                reader = mock.Mock()
                reader.readline.side_effect = AssertionError('unsupported host requested input')
                with mock.patch.object(cfg, '_SAFE_DIR_FD', False), \
                        mock.patch('socket.create_connection', side_effect=AssertionError('network')):
                    result = run_setup(path, 'explicit --config', live=True,
                                       reader=reader, output=output)
                self.assertFalse(result.saved)
                self.assertFalse(result.start_chat)
                self.assertIsNone(result.applied_config)
                self.assertIn('unsupported safe write', output.getvalue())
                self.assertEqual(sorted(p.name for p in root.iterdir()),
                                 ['config.json'] if existing else [])
                if existing:
                    self.assertEqual(path.read_bytes(), original)
