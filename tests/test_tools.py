"""Read-only tool execution and workspace permission tests."""

from __future__ import annotations

import hashlib
import concurrent.futures
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from pocketchat.file_change_store import FileChangeStore
from pocketchat.tools import (ToolError, ToolPermissionError,
                              execute_propose_file_change, execute_read_file,
                              execute_write_file)
from pocketchat.trace import TraceRecorder
from tests._helpers import run_cli



SECURE_FILE_CHANGES = (
    all(hasattr(os, flag) for flag in ("O_NOFOLLOW", "O_DIRECTORY"))
    and all(function in os.supports_dir_fd for function in (
        os.open, os.mkdir, os.stat, os.unlink, os.link, os.rename))
)

class ReadFileToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "notes.txt").write_bytes(b"hello\n")
        (self.root / ".env").write_text("SECRET=value\n", encoding="utf-8")
        (self.root / "binary.bin").write_bytes(b"\x00\x01\x02")

    def execute(self, path, *, allowed=("notes.txt",), max_bytes=1024):
        trace = TraceRecorder(self.root / "trace.jsonl", "run_tools")
        result = execute_read_file(
            self.root, path, allowed_paths=allowed, max_bytes=max_bytes,
            recorder=trace, tool_call_id="tool_1")
        events = [json.loads(line) for line in
                  (self.root / "trace.jsonl").read_text().splitlines()]
        return result, events

    def test_reads_an_explicitly_allowed_workspace_file_and_records_events(self):
        result, events = self.execute("notes.txt")
        self.assertEqual("hello\n", result["content"])
        self.assertFalse(result["truncated"])
        self.assertEqual(["permission.requested", "permission.resolved",
                          "tool.call.started", "tool.call.completed"],
                         [event["type"] for event in events])
        self.assertEqual("none", events[-1]["payload"]["effect_disposition"])

    def test_unlisted_path_is_refused_before_reading(self):
        with self.assertRaises(ToolPermissionError):
            self.execute("notes.txt", allowed=("other.txt",))
        events = [json.loads(line) for line in
                  (self.root / "trace.jsonl").read_text().splitlines()]
        self.assertEqual(["permission.requested", "permission.resolved",
                          "tool.call.failed"],
                         [event["type"] for event in events])
        self.assertEqual("denied", events[1]["payload"]["decision"])

    def test_path_escape_is_refused(self):
        with self.assertRaises(ToolPermissionError):
            self.execute("../outside.txt", allowed=("../outside.txt",))
        events = [json.loads(line) for line in
                  (self.root / "trace.jsonl").read_text().splitlines()]
        self.assertEqual("path_escape", events[-1]["payload"]["guard"])

    def test_sensitive_dotfiles_and_binary_files_are_refused(self):
        for path in (".env", "binary.bin"):
            with self.subTest(path=path):
                with self.assertRaises(ToolError):
                    self.execute(path, allowed=(path,))

    def test_refusal_error_types_distinguish_the_reason(self):
        for path, allowed, expected in (
                ("notes.txt", ("other.txt",), "not_allowlisted"),
                (".env", (".env",), "denylisted_path"),
                ("binary.bin", ("binary.bin",), "binary_file"),
                ("missing.txt", ("missing.txt",), "file_not_found")):
            with self.subTest(path=path):
                with self.assertRaises(ToolPermissionError):
                    self.execute(path, allowed=allowed)
                events = [json.loads(line) for line in
                          (self.root / "trace.jsonl").read_text().splitlines()]
                self.assertEqual(expected,
                                 events[-1]["payload"]["error"]["type"])

    def test_truncation_does_not_split_a_utf8_character(self):
        (self.root / "utf8.txt").write_text("中文", encoding="utf-8")
        result, _ = self.execute(
            "utf8.txt", allowed=("utf8.txt",), max_bytes=4)
        self.assertEqual("中", result["content"])
        self.assertTrue(result["truncated"])

    def test_cli_requires_an_explicit_allow_and_can_emit_json(self):
        allowed = run_cli(
            ("tool", "read", "notes.txt", "--allow", "notes.txt", "--json"),
            self.root)
        self.assertEqual(0, allowed.returncode, allowed.stdout + allowed.stderr)
        self.assertEqual("hello\n", json.loads(allowed.stdout)["content"])
        denied = run_cli(("tool", "read", "notes.txt", "--json"), self.root)
        self.assertEqual(2, denied.returncode)
        self.assertFalse(json.loads(denied.stdout)["ok"])

    def test_cli_write_requires_allow_and_overwrite(self):
        written = run_cli(
            ("tool", "write", "cli.txt", "from cli", "--allow", "cli.txt", "--json"),
            self.root)
        self.assertEqual(0, written.returncode, written.stdout + written.stderr)
        self.assertEqual("from cli", json.loads(written.stdout)["content"])
        denied = run_cli(("tool", "write", "cli.txt", "again", "--allow", "cli.txt", "--json"), self.root)
        self.assertEqual(2, denied.returncode)
        replaced = run_cli(
            ("tool", "write", "cli.txt", "again", "--allow", "cli.txt", "--overwrite", "--json"),
            self.root)
        self.assertEqual(0, replaced.returncode, replaced.stdout + replaced.stderr)

    def test_backslash_paths_are_normalized_to_workspace_relative_form(self):
        nested = self.root / "nested"
        nested.mkdir()
        (nested / "note.txt").write_bytes(b"backslash\n")
        result = execute_read_file(
            self.root, "nested\\note.txt",
            allowed_paths=["nested\\note.txt"], max_bytes=100,
            recorder=None)
        self.assertEqual("nested/note.txt", result["path"])
        self.assertEqual("backslash\n", result["content"])

    def test_write_creates_only_when_allowlisted_and_fails_closed_on_existing(self):
        trace = self.root / "write.jsonl"
        recorder = TraceRecorder(trace, "run_tools")
        result = execute_write_file(
            self.root, "new.txt", "hello", allowed_paths=["new.txt"],
            recorder=recorder, tool_call_id="tool_w")
        self.assertEqual("new.txt", result["path"])
        self.assertEqual("hello", (self.root / "new.txt").read_text(encoding="utf-8"))
        with self.assertRaises(ToolPermissionError):
            execute_write_file(
                self.root, "new.txt", "changed", allowed_paths=["new.txt"],
                recorder=recorder, tool_call_id="tool_w2")
        self.assertEqual("hello", (self.root / "new.txt").read_text(encoding="utf-8"))

    def test_overwrite_requires_explicit_flag_and_stays_inside_workspace(self):
        (self.root / "target.txt").write_text("old", encoding="utf-8")
        trace = self.root / "write.jsonl"
        recorder = TraceRecorder(trace, "run_tools")
        with self.assertRaises(ToolPermissionError):
            execute_write_file(
                self.root, "target.txt", "new", allowed_paths=["target.txt"],
                recorder=recorder)
        result = execute_write_file(
            self.root, "target.txt", "new", allowed_paths=["target.txt"],
            overwrite=True, recorder=recorder)
        self.assertEqual("new", result["content"])
        self.assertEqual("new", (self.root / "target.txt").read_text(encoding="utf-8"))
        with self.assertRaises(ToolPermissionError):
            execute_write_file(
                self.root, "../outside.txt", "x",
                allowed_paths=["../outside.txt"], recorder=recorder)

    def test_write_rejects_sensitive_binary_and_oversized_content(self):
        trace = self.root / "write.jsonl"
        recorder = TraceRecorder(trace, "run_tools")
        for path, content in ((".env", "x"), ("image.bin", "x"),
                              ("new.txt", "x" * (16 * 1024 + 1))):
            with self.subTest(path=path):
                with self.assertRaises(ToolError):
                    execute_write_file(
                        self.root, path, content, allowed_paths=[path],
                        recorder=recorder)

    def test_overwrite_preserves_unrelated_adjacent_temporary_file(self):
        (self.root / 'target.txt').write_text('old')
        adjacent = self.root / 'target.txt.tmp'
        adjacent.write_bytes(b'Unrelated user draft')
        execute_write_file(self.root, 'target.txt', 'new', allowed_paths=['target.txt'], overwrite=True)
        self.assertEqual(adjacent.read_bytes(), b'Unrelated user draft')
        self.assertEqual((self.root / 'target.txt').read_text(), 'new')

    @unittest.skipUnless(os.name != 'nt', 'requires unprivileged symlink creation')
    def test_overwrite_does_not_follow_adjacent_temporary_symlink(self):
        with tempfile.TemporaryDirectory() as outside:
            foreign = Path(outside) / 'foreign.txt'
            foreign.write_bytes(b'Outside workspace')
            adjacent = self.root / 'target.txt.tmp'
            adjacent.symlink_to(foreign)
            execute_write_file(self.root, 'target.txt', 'new', allowed_paths=['target.txt'], overwrite=True)
            self.assertEqual(foreign.read_bytes(), b'Outside workspace')
            self.assertTrue(adjacent.is_symlink())

    def test_failed_overwrite_removes_only_its_owned_temporary_file(self):
        target = self.root / 'target.txt'
        target.write_bytes(b'old')
        adjacent = self.root / 'target.txt.tmp'
        adjacent.write_bytes(b'Unrelated user draft')
        before = set(self.root.iterdir())
        with mock.patch('pocketchat.tools.os.replace', side_effect=OSError('synthetic failure')):
            with self.assertRaises(ToolError):
                execute_write_file(self.root, 'target.txt', 'new', allowed_paths=['target.txt'], overwrite=True)
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(adjacent.read_bytes(), b'Unrelated user draft')
        self.assertEqual(set(self.root.iterdir()), before)

    def test_overwrite_retries_transient_windows_replace_lock(self):
        real_replace = os.replace
        for winerror in (5, 32):
            with self.subTest(winerror=winerror):
                target = self.root / ('target-%s.txt' % winerror)
                target.write_bytes(b'old')
                attempts = []

                def replace_after_transient_lock(source, destination):
                    attempts.append((source, destination))
                    if len(attempts) == 1:
                        error = PermissionError(13, 'file is temporarily locked')
                        error.winerror = winerror
                        raise error
                    return real_replace(source, destination)

                with mock.patch('pocketchat.tools.os.replace',
                                side_effect=replace_after_transient_lock):
                    execute_write_file(
                        self.root, target.name, 'new',
                        allowed_paths=[target.name], overwrite=True)
                self.assertEqual(target.read_text(), 'new')
                self.assertEqual(len(attempts), 2)
                self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_overwrite_stops_after_bounded_windows_lock_retries(self):
        target = self.root / 'target.txt'
        target.write_bytes(b'old')
        before = set(self.root.iterdir())
        attempts = []

        def remain_locked(source, destination):
            attempts.append((source, destination))
            error = PermissionError(13, 'file remains locked')
            error.winerror = 32
            raise error

        with mock.patch('pocketchat.tools.os.replace', side_effect=remain_locked):
            with self.assertRaises(ToolError):
                execute_write_file(self.root, 'target.txt', 'new',
                                   allowed_paths=['target.txt'], overwrite=True)
        self.assertEqual(len(attempts), 4)
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(set(self.root.iterdir()), before)

    def test_overwrite_does_not_retry_unclassified_permission_error(self):
        target = self.root / 'target.txt'
        target.write_bytes(b'old')
        attempts = []

        def fail_with_unclassified_permission_error(source, destination):
            attempts.append((source, destination))
            error = PermissionError(13, 'permission denied')
            error.winerror = None
            raise error

        with mock.patch('pocketchat.tools.os.replace',
                        side_effect=fail_with_unclassified_permission_error):
            with self.assertRaises(ToolError):
                execute_write_file(self.root, 'target.txt', 'new',
                                   allowed_paths=['target.txt'], overwrite=True)
        self.assertEqual(len(attempts), 1)
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_concurrent_overwrites_use_independent_staging_files(self):
        replace = os.replace
        for force_lock in (False, True):
            with self.subTest(force_lock=force_lock):
                target = self.root / 'target.txt'
                target.write_bytes(b'old')
                barrier = threading.Barrier(2)
                attempts = {}
                attempts_lock = threading.Lock()
                injected = []

                def publish(source, destination):
                    with attempts_lock:
                        attempts[source] = attempts.get(source, 0) + 1
                        first_attempt = attempts[source] == 1
                    if first_attempt:
                        barrier.wait(timeout=5)
                    with attempts_lock:
                        inject = force_lock and not injected
                        if inject:
                            injected.append(source)
                    if inject:
                        error = PermissionError(13, 'file is temporarily locked')
                        error.winerror = 32
                        raise error
                    return replace(source, destination)

                def write(text):
                    return execute_write_file(
                        self.root, 'target.txt', text,
                        allowed_paths=['target.txt'], overwrite=True)

                with mock.patch('pocketchat.tools.os.replace', side_effect=publish):
                    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
                        futures = [executor.submit(write, text) for text in ('first', 'second')]
                        for future in futures:
                            future.result(timeout=10)
                self.assertEqual(len(attempts), 2)
                if force_lock:
                    self.assertEqual(len(injected), 1)
                    self.assertGreaterEqual(attempts[injected[0]], 2)
                self.assertIn(target.read_text(), ('first', 'second'))
                self.assertEqual(list(self.root.glob('*.tmp')), [])

    @unittest.skipUnless(
        SECURE_FILE_CHANGES, "requires secure descriptor-relative file changes")
    def test_propose_file_change_is_pending_and_does_not_expose_immediate_overwrite(self):
        (self.root / "proposal.txt").write_text("old\n", encoding="utf-8")
        store = FileChangeStore(self.root)
        policy_sha256 = hashlib.sha256(b"tool-policy").hexdigest()
        result = execute_propose_file_change(
            self.root, "proposal.txt", "new\n",
            read_paths=["proposal.txt"], write_paths=["proposal.txt"],
            store=store,
            owner={
                "workspace_sha256": hashlib.sha256(b"workspace").hexdigest(),
                "session_id": "session-tool",
                "conversation_id": "conversation-tool",
                "branch": "main",
            },
            origin={
                "run_id": "run-tool",
                "tool_call_id": "tool-proposal",
                "profile_id": "profile-tool",
            },
            policy_sha256=policy_sha256,
            change_id="change_34343434343434343434343434343434",
        )

        self.assertEqual("pending", result["status"])
        self.assertEqual("old\n",
                         (self.root / "proposal.txt").read_text(encoding="utf-8"))
        self.assertIn("+new", result["diff"])

    def test_write_records_permission_and_tool_events(self):
        trace = self.root / "write.jsonl"
        recorder = TraceRecorder(trace, "run_tools")
        execute_write_file(self.root, "event.txt", "ok",
                           allowed_paths=["event.txt"], recorder=recorder)
        events = [json.loads(line) for line in trace.read_text().splitlines()]
        self.assertEqual(["permission.requested", "permission.resolved",
                          "tool.call.started", "tool.call.completed"],
                         [event["type"] for event in events])

    def test_large_file_is_read_only_up_to_the_bounded_prefix(self):
        from unittest import mock
        (self.root / "large.txt").write_text("abcdef", encoding="utf-8")
        real_open = Path.open

        def tracking_open(path, *args, **kwargs):
            handle = real_open(path, *args, **kwargs)
            if path.name == "large.txt" and "r" in (args[0] if args else kwargs.get("mode", "r")):
                original_read = handle.read

                def bounded_read(size=-1):
                    self.assertGreaterEqual(size, 0)
                    return original_read(size)

                handle.read = bounded_read
            return handle

        with mock.patch.object(Path, "open", tracking_open):
            result, _ = self.execute(
                "large.txt", allowed=("large.txt",), max_bytes=3)
        self.assertEqual("abc", result["content"])
        self.assertTrue(result["truncated"])
        self.assertEqual(6, result["bytes"])

    def test_large_file_is_explicitly_truncated(self):
        (self.root / "large.txt").write_text("abcdef", encoding="utf-8")
        result, events = self.execute(
            "large.txt", allowed=("large.txt",), max_bytes=3)
        self.assertEqual("abc", result["content"])
        self.assertTrue(result["truncated"])
        self.assertEqual(6, events[-1]["payload"]["result_bytes"])
        self.assertTrue(events[-1]["payload"]["result_truncated"])


if __name__ == "__main__":
    unittest.main()
