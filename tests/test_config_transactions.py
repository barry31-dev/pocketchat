"""C04: real-file config transactions, bounded races and save uncertainty."""

from __future__ import annotations

import copy
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pocketchat import config as cfg


def document():
    return {
        "schema_version": "2", "name": "transactions",
        "default_profile": "local", "system_prompt": "Keep this root field.",
        "profiles": {
            "local": {
                "base_url": "http://localhost:8123/v1/", "model": "original",
                "requires_api_key": False, "retry_max_attempts": 3,
                "tool_read_allow_paths": ["docs"],
            },
            "other": {
                "base_url": "https://example.invalid/v1", "model": "other",
                "api_key_env": "OTHER_KEY",
            },
        },
    }


@unittest.skipUnless(
    os.name == "posix" and getattr(os, "O_NOFOLLOW", 0)
    and getattr(os, "O_DIRECTORY", 0)
    and all(operation in os.supports_dir_fd for operation in
            (os.open, os.stat, os.unlink, os.mkdir, os.link, os.rename)),
    "requires POSIX no-follow and directory-relative safe-write operations")
class ConfigTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.path = self.base / "config.json"
        self.original = json.dumps(document()).encode()
        self.path.write_bytes(self.original)

    def assert_refused(self, call, code=None):
        before = self.path.read_bytes() if self.path.is_file() else None
        with self.assertRaises(cfg.ConfigWriteError) as caught:
            call()
        if code is not None:
            self.assertEqual(code, caught.exception.code)
        if before is not None:
            self.assertEqual(before, self.path.read_bytes())
        return caught.exception

    def assert_clean(self):
        self.assertEqual(["config.json"], sorted(p.name for p in self.base.iterdir()))

    def test_snapshot_is_raw_and_creates_no_artifacts(self):
        raw, token = cfg.read_config_snapshot(self.path)
        self.assertEqual(document(), raw)
        self.assertEqual(token, cfg.read_config_snapshot(self.path)[1])
        self.assertNotIn("timeout_seconds", raw["profiles"]["local"])
        self.assert_clean()
        missing = self.base / "missing" / "nested" / "config.json"
        self.assertIsNone(cfg.read_config_snapshot(missing)[0])
        self.assert_clean()

    def test_expected_write_returns_normalized_but_saves_raw_merge(self):
        raw, token = cfg.read_config_snapshot(self.path)
        raw["profiles"]["local"]["model"] = "edited"
        os.chmod(self.path, 0o640)
        # A permission change is a changed snapshot too.
        raw, token = cfg.read_config_snapshot(self.path)
        raw["profiles"]["local"]["model"] = "edited"
        result = cfg.write_config_document(self.path, raw, expected=token)
        self.assertEqual(raw, json.loads(self.path.read_bytes()))
        self.assertEqual("edited", result["model"])
        self.assertEqual(60, result["profiles"]["local"]["timeout_seconds"])
        self.assertEqual(0o640, stat.S_IMODE(self.path.stat().st_mode))
        self.assert_clean()

    def test_two_argument_writer_remains_supported(self):
        result = cfg.write_config_document(self.path, document())
        self.assertEqual("original", result["model"])
        self.assert_clean()

    def test_stale_bytes_even_whitespace_are_rejected(self):
        raw, token = cfg.read_config_snapshot(self.path)
        self.path.write_bytes(self.original + b" ")
        self.assert_refused(
            lambda: cfg.write_config_document(self.path, raw, expected=token),
            "config conflict")
        self.assert_clean()

    def test_replaced_identity_with_identical_bytes_is_rejected(self):
        raw, token = cfg.read_config_snapshot(self.path)
        replacement = self.base / "replacement"
        replacement.write_bytes(self.original)
        os.replace(replacement, self.path)
        self.assert_refused(
            lambda: cfg.write_config_document(self.path, raw, expected=token),
            "config conflict")

    def test_token_cannot_be_used_for_another_target(self):
        _, token = cfg.read_config_snapshot(self.path)
        other = self.base / "another.json"
        other.write_bytes(self.original)
        with self.assertRaises(cfg.ConfigWriteError):
            cfg.write_config_document(other, document(), expected=token)
        self.assertEqual(self.original, other.read_bytes())

    def test_missing_snapshot_create_is_exclusive(self):
        self.path.unlink()
        _, token = cfg.read_config_snapshot(self.path)
        result = cfg.write_config_document(self.path, document(), expected=token)
        self.assertEqual("original", result["model"])
        self.assertEqual(0o600, stat.S_IMODE(self.path.stat().st_mode))
        self.assert_refused(
            lambda: cfg.write_config_document(self.path, document(), expected=token),
            "config conflict")
        self.assert_clean()

    def test_exclusive_create_cannot_clobber_last_instant_external_create(self):
        self.path.unlink()
        _, token = cfg.read_config_snapshot(self.path)
        real_link = os.link

        def competing_create(*args, **kwargs):
            self.path.write_bytes(b"external winner")
            return real_link(*args, **kwargs)

        with mock.patch.object(cfg.os, "link", side_effect=competing_create):
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.write_config_document(self.path, document(), expected=token)
        self.assertEqual("config conflict", caught.exception.code)
        self.assertEqual(b"external winner", self.path.read_bytes())
        self.assert_clean()

    def test_missing_parent_is_created_only_on_valid_save(self):
        target = self.base / "new" / "nested" / "config.json"
        raw, token = cfg.read_config_snapshot(target)
        self.assertIsNone(raw)
        invalid = document()
        invalid["profiles"]["other"]["model"] = ""
        with self.assertRaises(cfg.ConfigWriteError):
            cfg.write_config_document(target, invalid, expected=token)
        self.assertFalse(target.parent.parent.exists())
        cfg.write_config_document(target, document(), expected=token)
        self.assertEqual(document(), json.loads(target.read_bytes()))

    def test_all_profiles_and_root_are_validated_before_replace(self):
        for mutate in (
            lambda raw: raw["profiles"]["other"].update(model=""),
            lambda raw: raw.update(unknown="secret-sentinel"),
            lambda raw: raw["profiles"]["local"].update(fallback_profile="absent"),
        ):
            raw = document()
            mutate(raw)
            error = self.assert_refused(lambda: cfg.write_config_document(self.path, raw))
            self.assertNotIn("secret-sentinel", str(error))
            self.assert_clean()

    def test_invalid_existing_and_schema_one_are_not_silently_replaced(self):
        for body, code in ((b"invalid JSON", "config unavailable"),
                           (bytes([255]), "config unavailable"),
                           (b'{"schema_version": "1"}', "schema 2 required")):
            self.path.write_bytes(body)
            self.assert_refused(lambda: cfg.write_config_document(self.path, document()), code)
            self.assert_clean()

    def test_symlink_and_nonregular_targets_are_refused(self):
        victim = self.base / "victim"
        victim.write_bytes(b"do not touch")
        self.path.unlink()
        for target in (victim, self.base / "missing"):
            self.path.symlink_to(target)
            with self.assertRaises(cfg.ConfigWriteError):
                cfg.write_config_document(self.path, document())
            with self.assertRaises(cfg.ConfigWriteError):
                cfg.init_config(self.path, force=True)
            self.assertTrue(self.path.is_symlink())
            self.path.unlink()
        self.path.mkdir()
        with self.assertRaises(cfg.ConfigWriteError):
            cfg.write_config_document(self.path, document())
        self.path.rmdir()
        os.mkfifo(self.path)
        with self.assertRaises(cfg.ConfigWriteError):
            cfg.read_config_snapshot(self.path)
        self.assertEqual(b"do not touch", victim.read_bytes())

    def test_symlink_parent_and_parent_traversal_are_refused(self):
        actual = self.base / "actual"
        actual.mkdir()
        link = self.base / "link"
        link.symlink_to(actual, target_is_directory=True)
        for target in (link / "new.json", actual / ".." / "new.json"):
            with self.assertRaises(cfg.ConfigWriteError):
                cfg.read_config_snapshot(target)
            with self.assertRaises(cfg.ConfigWriteError):
                cfg.write_config_document(target, document())
        self.assertEqual([], list(actual.iterdir()))

    def test_unsupported_write_safety_is_refused_without_changes(self):
        with mock.patch.object(cfg.os, "O_NOFOLLOW", 0):
            self.assert_refused(lambda: cfg.write_config_document(self.path, document()),
                                "unsupported safe write")
        self.assert_clean()

    def test_staging_fsync_and_replace_faults_preserve_old_bytes_and_unlock(self):
        for operation in ("fsync", "replace"):
            with mock.patch.object(cfg.os, operation, side_effect=OSError("disk fault")):
                self.assert_refused(lambda: cfg.write_config_document(self.path, document()),
                                    "config write failed")
            self.assert_clean()
        cfg.upsert_profile(self.path, "added", document()["profiles"]["other"])

    def test_external_edit_during_staging_is_detected_for_every_writer(self):
        real_fsync = os.fsync
        external = self.original + b" \n"
        calls = (
            lambda: cfg.write_config_document(self.path, document()),
            lambda: cfg.upsert_profile(self.path, "added", document()["profiles"]["other"]),
            lambda: cfg.set_default_profile(self.path, "other"),
            lambda: cfg.remove_profile(self.path, "other"),
            lambda: cfg.init_config(self.path, force=True),
        )
        for call in calls:
            self.path.write_bytes(self.original)

            def edit_during_flush(fd):
                self.path.write_bytes(external)
                return real_fsync(fd)

            with mock.patch.object(cfg.os, "fsync", side_effect=edit_during_flush):
                with self.assertRaises(cfg.ConfigWriteError) as caught:
                    call()
            self.assertEqual("config conflict", caught.exception.code)
            self.assertEqual(external, self.path.read_bytes())
            self.assert_clean()

    def test_post_replace_readback_failure_reports_unknown_not_unchanged(self):
        real_replace = os.replace
        committed = False
        real_read = os.read

        def replace(*args, **kwargs):
            nonlocal committed
            result = real_replace(*args, **kwargs)
            committed = True
            return result

        def read(*args, **kwargs):
            if committed:
                raise OSError("readback fault")
            return real_read(*args, **kwargs)

        raw = document()
        raw["profiles"]["local"]["model"] = "saved"
        with mock.patch.object(cfg.os, "replace", side_effect=replace), \
                mock.patch.object(cfg.os, "read", side_effect=read):
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.write_config_document(self.path, raw)
        self.assertEqual("save outcome unknown", caught.exception.code)
        self.assertIn("read", caught.exception.fix.lower())
        self.assertEqual(raw, json.loads(self.path.read_bytes()))
        self.assert_clean()

    def test_post_commit_directory_sync_failure_reports_unknown(self):
        real_fsync = os.fsync

        def fail_directory(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("directory sync fault")
            return real_fsync(fd)

        with mock.patch.object(cfg.os, "fsync", side_effect=fail_directory):
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.write_config_document(self.path, document())
        self.assertEqual("save outcome unknown", caught.exception.code)
        self.assertEqual(document(), json.loads(self.path.read_bytes()))
        self.assert_clean()

    def test_upsert_replaces_profile_while_preserving_other_raw_fields(self):
        payload = copy.deepcopy(document()["profiles"]["other"])
        result = cfg.upsert_profile(self.path, "local", payload)
        raw = json.loads(self.path.read_bytes())
        self.assertEqual(payload, raw["profiles"]["local"])
        self.assertNotIn("retry_max_attempts", raw["profiles"]["local"])
        self.assertEqual(document()["profiles"]["other"], raw["profiles"]["other"])
        self.assertEqual(document()["system_prompt"], raw["system_prompt"])
        self.assertEqual("local", result["default_profile"])
        self.assert_clean()

    def test_commit_syscall_that_publishes_then_fails_is_unknown(self):
        real_replace = os.replace

        def interrupted(*args, **kwargs):
            real_replace(*args, **kwargs)
            raise OSError("commit result lost")

        with mock.patch.object(cfg.os, "replace", side_effect=interrupted):
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.write_config_document(self.path, document())
        self.assertEqual("save outcome unknown", caught.exception.code)
        self.assertEqual(document(), json.loads(self.path.read_bytes()))
        self.assert_clean()

    def test_interrupt_during_commit_is_unknown_but_staging_cancel_is_clean(self):
        with mock.patch.object(cfg.os, "fsync", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                cfg.write_config_document(self.path, document())
        self.assertEqual(self.original, self.path.read_bytes())
        self.assert_clean()
        real_replace = os.replace

        def interrupted(*args, **kwargs):
            real_replace(*args, **kwargs)
            raise KeyboardInterrupt

        with mock.patch.object(cfg.os, "replace", side_effect=interrupted):
            try:
                cfg.write_config_document(self.path, document())
            except cfg.ConfigWriteError as exc:
                self.assertEqual("save outcome unknown", exc.code)
            except KeyboardInterrupt:
                self.fail("post-publication interruption must report save outcome unknown")
            else:
                self.fail("interrupted commit must not report success")
        self.assert_clean()

    def test_external_edit_after_commit_is_unknown_and_is_never_retried(self):
        real_replace = os.replace

        def external_edit(*args, **kwargs):
            real_replace(*args, **kwargs)
            self.path.write_bytes(b"external edit after publication")

        with mock.patch.object(cfg.os, "replace", side_effect=external_edit) as replace:
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.write_config_document(self.path, document())
        self.assertEqual("save outcome unknown", caught.exception.code)
        self.assertEqual(1, replace.call_count)
        self.assertEqual(b"external edit after publication", self.path.read_bytes())
        self.assert_clean()

    def test_replaced_lock_is_not_deleted_on_release(self):
        real_fsync = os.fsync
        foreign_lock = None

        def replace_lock(fd):
            nonlocal foreign_lock
            foreign_lock = next(self.base.glob(".pocketchat-*.lock"))
            foreign_lock.unlink()
            foreign_lock.write_text("foreign lock")
            return real_fsync(fd)

        with mock.patch.object(cfg.os, "fsync", side_effect=replace_lock):
            self.assert_refused(lambda: cfg.write_config_document(self.path, document()),
                                "config conflict")
        self.assertEqual("foreign lock", foreign_lock.read_text())
        foreign_lock.unlink()
        self.assert_clean()

    def test_parent_replacement_during_staging_cannot_redirect_save(self):
        directory = self.base / "parent"
        moved = self.base / "moved"
        directory.mkdir()
        target = directory / "config.json"
        target.write_bytes(self.original)
        real_fsync = os.fsync

        def replace_parent(fd):
            directory.rename(moved)
            directory.mkdir()
            target.write_bytes(b"new directory owner")
            return real_fsync(fd)

        with mock.patch.object(cfg.os, "fsync", side_effect=replace_parent):
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.write_config_document(target, document())
        self.assertEqual("config conflict", caught.exception.code)
        self.assertEqual(b"new directory owner", target.read_bytes())
        self.assertEqual(self.original, (moved / "config.json").read_bytes())
        self.assertEqual(["config.json"], sorted(p.name for p in moved.iterdir()))

    def test_removing_referenced_fallback_validates_whole_candidate(self):
        raw = document()
        raw["profiles"]["local"]["fallback_profile"] = "other"
        self.path.write_text(json.dumps(raw))
        self.assert_refused(lambda: cfg.remove_profile(self.path, "other"), "invalid profile")
        self.assert_clean()

    def test_init_exclusive_default_force_and_mode(self):
        self.assert_refused(lambda: cfg.init_config(self.path), "config exists")
        self.path.write_bytes(b"invalid old file")
        os.chmod(self.path, 0o640)
        result = cfg.init_config(self.path, force=True)
        self.assertEqual(json.loads(cfg.CONFIG_TEMPLATE), json.loads(self.path.read_bytes()))
        self.assertEqual("local", result["default_profile"])
        self.assertEqual(0o640, stat.S_IMODE(self.path.stat().st_mode))
        self.path.unlink()
        cfg.init_config(self.path)
        self.assertEqual(0o600, stat.S_IMODE(self.path.stat().st_mode))
        self.assert_clean()

    def test_cooperating_process_lock_covers_profile_init_and_setup(self):
        raw, token = cfg.read_config_snapshot(self.path)
        ready, release = self.base / "ready", self.base / "release"
        script = r'''
import os, sys, time
from pathlib import Path
from pocketchat import config
target, ready, release = map(Path, sys.argv[1:])
real_fsync = os.fsync
paused = False
def pause(fd):
    global paused
    if not paused:
        paused = True
        ready.write_text('ready')
        deadline = time.monotonic() + 10
        while not release.exists():
            if time.monotonic() > deadline:
                raise RuntimeError('test coordinator timed out')
            time.sleep(0.01)
    return real_fsync(fd)
os.fsync = pause
config.upsert_profile(target, 'worker', {
    'base_url': 'http://localhost/v1', 'model': 'worker', 'requires_api_key': False})
'''
        process = subprocess.Popen(
            [sys.executable, "-c", script, str(self.path), str(ready), str(release)],
            cwd=str(Path(__file__).resolve().parents[1]),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(ready.exists(), "writer did not reach locked staging")
            for call in (
                lambda: cfg.init_config(self.path, force=True),
                lambda: cfg.upsert_profile(self.path, "racer", document()["profiles"]["other"]),
                lambda: cfg.set_default_profile(self.path, "other"),
                lambda: cfg.remove_profile(self.path, "other"),
                lambda: cfg.write_config_document(self.path, raw, expected=token),
            ):
                self.assert_refused(call, "config locked")
            release.write_text("release")
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(0, process.returncode, stdout + stderr)
            self.assertIn("worker", json.loads(self.path.read_bytes())["profiles"])
            self.assert_refused(
                lambda: cfg.write_config_document(self.path, raw, expected=token),
                "config conflict")
            cfg.set_default_profile(self.path, "other")
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=10)
            ready.unlink(missing_ok=True)
            release.unlink(missing_ok=True)
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()


class WindowsLegacyCompatibilityTests(unittest.TestCase):
    """Historical Windows CLI writes do not imply protected O1 transactions."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.path = self.base / "config.json"
        self.path.write_text(json.dumps(document()), encoding="utf-8")

    def test_historical_windows_init_create_force_and_exists(self):
        created = self.base / "created.json"
        with mock.patch.object(cfg.sys, "platform", "win32"), \
                mock.patch.object(cfg, "_SAFE_DIR_FD", False):
            cfg.init_config(created)
            self.assertIsInstance(cfg.load_config(created), dict)
            before = created.read_bytes()
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.init_config(created)
            self.assertEqual(caught.exception.code, "config exists")
            self.assertEqual(created.read_bytes(), before)
            created.write_text("{invalid", encoding="utf-8")
            cfg.init_config(created, force=True)
            self.assertIsInstance(cfg.load_config(created), dict)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()),
                         ["config.json", "created.json"])

    def test_historical_windows_profile_operations_preserve_raw_fields(self):
        payload = {"base_url": "https://new.invalid/v1", "model": "new",
                   "requires_api_key": False}
        with mock.patch.object(cfg.sys, "platform", "win32"), \
                mock.patch.object(cfg, "_SAFE_DIR_FD", False):
            cfg.upsert_profile(self.path, "added", payload)
            cfg.set_default_profile(self.path, "added")
            cfg.remove_profile(self.path, "other")
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        expected = document()
        expected["profiles"]["added"] = payload
        del expected["profiles"]["other"]
        expected["default_profile"] = "added"
        self.assertEqual(saved, expected)
        self.assertEqual([p.name for p in self.base.iterdir()], ["config.json"])

    def test_historical_windows_refusals_preserve_bytes(self):
        before = self.path.read_bytes()
        with mock.patch.object(cfg.sys, "platform", "win32"), \
                mock.patch.object(cfg, "_SAFE_DIR_FD", False):
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.remove_profile(self.path, "local")
            self.assertEqual(caught.exception.code, "default profile")
            with self.assertRaises(cfg.ConfigWriteError) as caught:
                cfg.upsert_profile(self.path, "bad", {"unrecognized": True})
            self.assertEqual(caught.exception.code, "invalid profile")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.base.iterdir()], ["config.json"])

    def test_protected_apis_still_refuse_without_safe_capabilities(self):
        before = self.path.read_bytes()
        with mock.patch.object(cfg.sys, "platform", "win32"), \
                mock.patch.object(cfg, "_SAFE_DIR_FD", False):
            for operation in (lambda: cfg.read_config_snapshot(self.path),
                              lambda: cfg.write_config_document(self.path, document()),
                              lambda: cfg.write_config_document(self.path, document(), expected=None)):
                with self.subTest(operation=operation):
                    with self.assertRaises(cfg.ConfigWriteError) as caught:
                        operation()
                    self.assertEqual(caught.exception.code, "unsupported safe write")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.base.iterdir()], ["config.json"])

    def test_missing_non_windows_capabilities_never_select_legacy(self):
        before = self.path.read_bytes()
        with mock.patch.object(cfg.sys, "platform", "linux"), \
                mock.patch.object(cfg, "_SAFE_DIR_FD", False):
            operations = (lambda: cfg.init_config(self.base / "new.json"),
                          lambda: cfg.upsert_profile(self.path, "added", {}),
                          lambda: cfg.set_default_profile(self.path, "other"),
                          lambda: cfg.remove_profile(self.path, "other"))
            for operation in operations:
                with self.subTest(operation=operation):
                    with self.assertRaises(cfg.ConfigWriteError) as caught:
                        operation()
                    self.assertEqual(caught.exception.code, "unsupported safe write")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.base.iterdir()], ["config.json"])
