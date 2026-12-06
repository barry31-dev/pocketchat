"""Session-only manual model selection for the CLI O1 command boundary."""

import copy
import unittest
from dataclasses import asdict
from unittest import mock

from pocketchat.agent import AgentCommandError, AgentState, apply_command


class ModelSelectionTests(unittest.TestCase):
    def setUp(self):
        self.state = AgentState(
            profile="local", model="local-model", session="main",
            reasoning="high", context_chars=12345, reasoning_supported=True)
        self.profiles = {
            "local": {
                "base_url": "http://localhost:1234/v1",
                "model": "local-model", "requires_api_key": False,
                "reasoning_effort_supported": True, "max_turn_tokens": 4000,
            },
            "hosted": {
                "base_url": "https://provider.invalid/api/v1",
                "model": "hosted-model", "api_key_env": "HOSTED_KEY",
            },
        }
        self.models = {name: profile["model"]
                       for name, profile in self.profiles.items()}

    def command(self, line):
        return apply_command(self.state, line, self.profiles, self.models)

    def test_override_defaults_false_without_changing_ordinary_status(self):
        self.assertIs(getattr(self.state, "model_override", None), False)
        self.assertEqual(
            self.state.status_line(),
            "profile=local model=local-model session=main reasoning=high "
            "reasoning_sent=yes context_chars=12345")

    def test_manual_id_changes_only_effective_model_and_override_flag(self):
        before = asdict(self.state)
        profiles = copy.deepcopy(self.profiles)
        models = dict(self.models)
        with mock.patch("builtins.open", side_effect=AssertionError("file access")), \
                mock.patch("urllib.request.OpenerDirector.open",
                           side_effect=AssertionError("network access")):
            response = self.command("/model --id vendor/new-model:latest")
        self.assertEqual(asdict(self.state), {
            **before, "model": "vendor/new-model:latest", "model_override": True})
        self.assertEqual(self.profiles, profiles)
        self.assertEqual(self.models, models)
        self.assertIn("temporary", response.lower())
        self.assertIn("vendor/new-model:latest", response)

    def test_model_id_matching_a_profile_is_still_a_manual_id(self):
        self.command("/model --id hosted")
        self.assertEqual(self.state.profile, "local")
        self.assertEqual(self.state.model, "hosted")
        self.assertIs(self.state.model_override, True)

    def test_bare_model_id_does_not_guess_a_profile(self):
        before = asdict(self.state)
        with self.assertRaisesRegex(AgentCommandError, "unknown profile"):
            self.command("/model vendor/new-model")
        self.assertEqual(asdict(self.state), before)

    def test_saved_profile_selection_clears_override_and_retains_old_syntax(self):
        self.state.model_override = True
        self.state.model = "temporary-model"
        response = self.command("/model hosted")
        self.assertEqual(self.state.profile, "hosted")
        self.assertEqual(self.state.model, "hosted-model")
        self.assertIs(self.state.model_override, False)
        self.assertFalse(self.state.reasoning_supported)
        self.assertEqual(self.state.context_chars, 12345)
        self.assertEqual(self.state.reasoning, "high")
        self.assertIn("model: hosted (hosted-model)", response)
        self.assertIn("temporary", response.lower())

    def test_selecting_current_profile_restores_its_saved_model(self):
        self.state.model_override = True
        self.state.model = "temporary-model"
        self.command("/model local")
        self.assertEqual(self.state.model, "local-model")
        self.assertIs(self.state.model_override, False)
        self.assertTrue(self.state.reasoning_supported)

    def test_invalid_ids_are_refused_without_mutating_state_or_echoing_controls(self):
        for model in ("", " ", "two words", "two\twords", "two\nwords",
                      "model ", "model\r", "model\x00", "model\x1b[31m",
                      "model\x7f", "model\x85", "model\u200b", "model\u202e"):
            with self.subTest(model=repr(model)):
                before = asdict(self.state)
                with self.assertRaises(AgentCommandError) as failure:
                    self.command("/model --id " + model)
                self.assertEqual(asdict(self.state), before)
                self.assertNotIn("\x1b", str(failure.exception))
                self.assertNotIn("\x00", str(failure.exception))

    def test_malformed_model_commands_show_both_supported_forms(self):
        for command in ("/model", "/model --id", "/model --id x extra",
                        "/model local extra"):
            with self.subTest(command=command):
                before = asdict(self.state)
                with self.assertRaises(AgentCommandError) as failure:
                    self.command(command)
                self.assertIn("/model <profile>", str(failure.exception))
                self.assertIn("/model --id <model-id>", str(failure.exception))
                self.assertEqual(asdict(self.state), before)

    def test_unknown_profile_does_not_clear_existing_override(self):
        self.state.model_override = True
        self.state.model = "temporary-model"
        before = asdict(self.state)
        with self.assertRaisesRegex(AgentCommandError, "unknown profile"):
            self.command("/model missing")
        self.assertEqual(asdict(self.state), before)

    def test_status_preserves_facts_and_marks_only_an_active_override(self):
        before = self.state.status_line().replace("model=local-model",
                                                  "model=manual-model")
        self.state.model = "manual-model"
        self.state.model_override = True
        status = self.command("/status")
        self.assertTrue(status.startswith(before))
        self.assertIn("model_override=temporary", status)
        self.command("/model local")
        self.assertNotIn("model_override", self.command("/status"))

    def test_override_is_not_inherited_by_a_new_state(self):
        self.command("/model --id manual-model")
        restarted = AgentState(profile="local", model="local-model", session="main")
        self.assertEqual(restarted.model, "local-model")
        self.assertIs(restarted.model_override, False)


if __name__ == "__main__":
    unittest.main()
