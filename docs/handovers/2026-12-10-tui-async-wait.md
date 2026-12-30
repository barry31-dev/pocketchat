# TUI async wait handover — 2026-12-10

## Slice

- Goal: import only the missing self._wait_for_tui_idle(tui) synchronization from source commit f437c38efa4bfc367dfec53ef1ada426a4a3efec into the existing TUI key-path test.
- Not doing: the source commit's unrelated unittest.mock cleanup, its old review JSON, profile_explain, production code, shared worktrees, queue changes or release actions.
- Done when: the target test waits for the asynchronous worker before reading the transcript; the focused test, AgentCommandTests, repository suite, Ruff and build pass; review and handoff evidence are committed.
- Exclusive write scope: tests/test_agent.py, this handoff and docs/review-tui-async-wait-20261210-v1.json.
- Rollback: revert the one test-line change and its two evidence files; no runtime or data migration is involved.

## Evidence

- Working directory: an isolated checkout of this package root; private host paths are omitted.
- Branch: task/tui-async-wait-20261210
- Base: origin/main at the starting checkout; no unrelated branch commits were present.
- Source: f437c38efa4bfc367dfec53ef1ada426a4a3efec, limited to the requested missing wait call.
- Review: docs/review-tui-async-wait-20261210-v1.json

## Verification

| Command | Result |
|---|---|
| python3 -m unittest tests.test_agent.AgentCommandTests.test_tui_real_terminal_enter_sends_but_raw_ctrl_j_does_not -v | exit 0; 1 test passed |
| python3 -m unittest tests.test_agent -q | exit 0; 95 tests passed |
| python3 -m unittest discover -s tests -v | exit 0; 2141 passed, 30 skipped |
| uvx ruff==0.17.3 check --select E9,F pocketchat tests | exit 0; all checks passed |
| uv run --no-project --with build python -m build | exit 0; sdist and wheel built |
| git diff --check | exit 0 |

The temporary red probe removed the wait, blocked the worker and observed the worker still alive at the transcript assertion. Restoring only the requested wait made the focused test pass. The temporary probe was fully removed.

## Remaining limits

The local run covered macOS CPython 3.9.6. Linux/Windows execution, exact-candidate CI, merged-main readback and release publication were not run. No product runtime behavior changed.

## Next action

Push the reviewed task branch and let the exact branch CI provide its own SHA-bound evidence; merge only after the repository integration gate accepts this candidate.
