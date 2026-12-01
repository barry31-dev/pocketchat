"""Activation is bound to the configuration revision the user reviewed."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pocketchat.agent import AgentState
from pocketchat.cli_setup import SetupResult
from pocketchat.config import load_config, read_config_snapshot
from pocketchat.tui import AgentTUI
from tests import _helpers as hp
from pocketchat import config as cfg


TRANSACTIONS_AVAILABLE = (os.name == "posix" and cfg._SAFE_DIR_FD
                          and getattr(os, "O_NOFOLLOW", 0)
                          and getattr(os, "O_DIRECTORY", 0))
requires_transactions = unittest.skipUnless(
    TRANSACTIONS_AVAILABLE, "requires protected config transaction capabilities")


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'pocketchat.json'
        self.raw = {'schema_version': '2', 'default_profile': 'a', 'profiles': {
            'a': {'base_url': 'https://reviewed.invalid/v1', 'model': 'old', 'requires_api_key': False}}}
        self.path.write_text(json.dumps(self.raw))
        self.loaded = load_config(self.path)
        self.tui = AgentTUI(AgentState('a', 'old', 'main'), self.loaded['profiles'], {'a': 'old'},
                            config=self.loaded, config_path=self.path, workspace=self.root, trusted_input=True)
        self.addCleanup(self.tui.close)

    def reader(self, text, output, trigger, replacement):
        source = io.StringIO(text)
        path = self.path

        class ChangedAtPrompt:
            changed = False

            def readline(reader):
                if not reader.changed and trigger in output.getvalue():
                    reader.changed = True
                    path.write_text(replacement)
                return source.readline()
        return ChangedAtPrompt()

    @requires_transactions
    def test_saved_revision_changed_during_apply_confirmation_keeps_runtime(self):
        output = io.StringIO()
        reader = self.reader('edit\na\n\n\nnew\ny\ny\n', output,
                             'Use saved settings for future turns?', '{invalid')
        response = self.tui.manage_configuration(reader=reader, output=output)
        self.assertEqual(self.tui.state.model, 'old', response)
        self.assertEqual(self.tui.config, self.loaded)
        self.assertIn('config conflict', output.getvalue())
        self.assertEqual(self.path.read_text(), '{invalid')

    @requires_transactions
    def test_use_cannot_activate_an_unreviewed_replacement_endpoint(self):
        output = io.StringIO()
        replacement = json.loads(json.dumps(self.raw))
        replacement['profiles']['a']['base_url'] = 'https://unreviewed.invalid/v1'
        reader = self.reader('use\na\n', output, 'Profile name', json.dumps(replacement))
        self.tui.manage_configuration(reader=reader, output=output)
        self.assertEqual(self.tui.config['profiles']['a']['base_url'], 'https://reviewed.invalid/v1')
        self.assertIn('config conflict', output.getvalue())

    @requires_transactions
    def test_setup_to_agent_handoff_refuses_changed_revision(self):
        _, token = read_config_snapshot(self.path)
        result = SetupResult(saved=True, start_chat=True, applied_config=self.loaded, profile='a')
        result.revision = token

        def finished_setup(*args, **kwargs):
            replacement = json.loads(json.dumps(self.raw))
            replacement['profiles']['a']['base_url'] = 'https://unreviewed.invalid/v1'
            self.path.write_text(json.dumps(replacement))
            return result

        with mock.patch('pocketchat.cli._trusted_terminal', return_value=True), \
                mock.patch('pocketchat.cli_setup.run_setup', side_effect=finished_setup), \
                mock.patch('pocketchat.cli.run_tui', return_value=0) as launch:
            response = hp.run_cli(['setup', '--config', str(self.path)], self.root, stdin_isatty=True)
        self.assertEqual(response.returncode, 2, response.stdout + response.stderr)
        launch.assert_not_called()
