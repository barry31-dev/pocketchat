# CLI first-use implementation contract

2026-12-01. Manual development authorized by the maintainer after approval of
`docs/cli-first-use.md`; M2 and scheduled automation remain paused.

## Slice

- Goal: complete the basic CLI O1 loop described by C01–C12: configure, chat,
  restart, revisit and switch without editing JSON or creating an office workspace.
- Exclusions: model discovery, dedicated connection tests, web setup, OAuth, new
  tools, office storage, automation changes, release/tag/package publication.
- Done: discriminating red/green tests for new behavior; deterministic terminal
  and fake-provider journey; existing compatibility checks; user docs; independent
  implementation review. Real provider and other-platform acceptance stay not run.
- Evidence: this record and `docs/review-cli-first-use-implementation-v1.json`.
- Budget: one bounded implementation cycle, four checkpoints below; report any
  incomplete acceptance explicitly rather than infer success.
- Rollback: revert this slice's implementation commit(s); config/history formats
  remain compatible and user session/trace files are never migrated or removed.
- Exclusive writes: `pocketchat/config.py`, `cli_setup.py`, `agent.py`, `cli.py`,
  `tui.py`, `curses_ui.py`, `provider.py`; focused new tests and necessary
  existing-test additions; README counterparts, CHANGELOG, CLI/design docs,
  the roadmap's O1 status only and this review/handover.
  No shared queue, ledger, scheduling, research-original or office DB writes.

## References and limits

Reuse the versioned synthesis: ChatGPT M03/M06/M07, R-G-STORE §§2–5,
R-G-RUN/R-G-CTX; Claude M03/M05/M07, R-C-RESTORE §§2–3, R-CD-ID §§3–5,
S-C-CONFIG. Adapt saved/effective identity, explicit activation and durable
history. These samples do not verify our CLI onboarding or credential precedence.
No fresh reverse engineering, competitor execution or Apple Notes access.

## Execution checkpoints

1. Write and run failing config/setup tests. Extend existing config writer for
   snapshot conflicts, exclusive creation, locked atomic replacement/readback;
   add in-memory wizard drafts and explicit trusted-terminal entry.
2. Write and run failing model/manager/status tests. Share terminal interactions
   between setup and `/config`; preserve raw advanced fields, separate save/apply,
   make manual model selection temporary and invalidate cached future-turn config.
3. Write and run failing first-chat/recovery/process tests. Reuse Session, complete
   on terminal success, keep interactive correction available after failures,
   demonstrate restart history and no unsolicited network traffic.
4. Run matching regressions/lint/build/install smoke once; document actual commands,
   scope, outputs and exits; obtain independent review, fix findings and commit.

## Evidence so far

- C / verified static reading: implementation baseline `d3abeb0`; clean worktree.
- V / not run: implementation checks and C01–C12 at contract creation.

## Implementation result and verification

The basic source loop is implemented: trusted setup and missing-config entry,
shared configuration management, raw-field-preserving edits, explicit saved
versus applied revisions, temporary profile/manual-ID selection, offline status,
first completed reply hints, interactive failure correction and named history
restart. Model discovery, dedicated connection tests and web setup stay excluded.
No schema/history migration, office workspace or base dependency was added.

Environment: macOS arm64; source suite CPython 3.9.6; build/clean install CPython
3.13.18. C and V evidence are separate from the reused D/R design references.

| Source / status | Check | Actual result |
|---|---|---|
| V / verified RED | `python3 -m unittest tests.test_cli_setup -v` before setup implementation | Exit 1, 10 failures; missing shared setup and parser entry |
| V / verified RED | `python3 -m unittest tests.test_cli_first_use -v` before wiring | Missing manager/status/model/entry behavior failed; a test-string syntax error was corrected before relying on failures |
| V / verified RED→GREEN | `python3 -m unittest tests.test_config_transactions -v` | Initial exit 1; final exit 0, 27 tests; real-file process conflicts and bounded faults |
| V / verified RED→GREEN | Model selection and provider guidance tests | Initial behavior failed; first combined green exit 0, 27 tests; clipping regression added below |
| V / verified | `python3 -m unittest tests.test_cli_setup_pty -v` | Exit 0; four actual PTY journeys including curses and no-curses fallback; loopback provider only |
| V / verified RED→GREEN | Activation races and redaction cutoff regressions | Three activation races and HTTP/JSON/SSE credential-prefix cases failed before correction; matching 80-test regression exited 0 afterwards |
| V / verified | `python3 -m unittest discover -s tests -q` | Final exit 0: 2,009 tests in 155.758 seconds, two skipped. Previous 2,000-test run failed only the additive command inventory, now corrected and checked |
| V / verified | Changed Python paths, isolated Ruff `E4,E7,E9,F` | Exit 0 across all 16 touched Python paths; full command in the review record |
| V / verified failure | `uv tool run --offline ruff check pocketchat tests` | Exit 1, 3,136 diagnostics at that run; archived baseline `d3abeb0` also exits 1 with 3,079. Full lint is not green; no global style rewrite |
| V / verified | Repository-owned `scripts/release_smoke.py`, CPython 3.13 environment | Exit 0; build, clean venv install, wheel/installed-tree manifests, five schemas and 11 installed task command families |
| V / verified | Installed version/help/setup help, setup pipe refusal and offline manual model/status outside source tree | Expected 0/2 classes; no session/trace or provider request before a question |

Final package command:

```sh
uv run --no-project --python 3.13 --with build --with setuptools --with wheel --with pip --default-index https://pypi.org/simple python scripts/release_smoke.py --work-dir /tmp/pocketchat-o1-release-smoke --no-build-isolation --json
```

Build recovery: system-Python `python3 -m build --no-isolation` exited 1 because
its setuptools is below 61. An offline uv attempt lacked a cached build package.
A separate CPython 3.13 environment with declared public build dependencies then
built the wheel and sdist. The repository smoke above is the final package check.

Final smoke wheel: `pocketchat-1.2.0-py3-none-any.whl`, 427,493 bytes, SHA-256
`a1c57d6d3d4a8563e68d08597d6e47e3c152f7126902a8339f921ed3fe388502`.
Private temporary fixtures, credentials and raw provider bodies are not committed.
macOS system Python creates a HOME cache even for an empty Python process; PTY
cancellation checks separate that interpreter artifact from product artifacts.

## Review and remaining limits

Fresh-context review independently reproduced two major issues: activation was
not bound to the reviewed revision, and clipping before redaction could retain a
credential prefix. Regressions were observed RED first. Activation now compares
the admitted snapshot before decoding/normalizing it, including setup-to-agent
handoff; HTTP/JSON/SSE errors redact before clipping. Author checks are green;
independent delta closure is recorded in the review JSON.

C01–C12 local results are mapped individually there. Fixtures establish terminal
wiring, completion/recovery and history only. Real-provider authentication/model
quality, human first-use usability, PowerShell examples, Linux/Windows execution,
CI and reviewed main integration are not run. Hosts without the required POSIX
no-follow/directory-relative operations refuse config writes explicitly. Existing
read/chat is separate. External editors can still race within the final check/
replace window; cooperative locking is not filesystem compare-and-swap.
Crash-left locks are never stolen.

No schedule, lease, M2, research-original or sync changes were made. Publication
facts remain owned solely by the [release ledger](../release-ledger.md).
