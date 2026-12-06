# Comprehensive Architecture and Function Verification Plan

> Execution: proceed autonomously through the existing checks, reproduce defects before changing behavior, and request independent technical review before integration.

**Goal:** Verify the existing PocketChat architecture and complete user journeys, repair reproducible defects, and retain evidence with explicit limits.

**Architecture:** Preserve the shared CLI/service/provider boundaries and the single-writer office store. Exercise deterministic local providers and owned fixtures; do not introduce product capabilities or infer real-provider quality from fixture tests.

**Tech stack:** CPython 3.9 and 3.13 on macOS arm64, unittest, Node VM browser-handler checks, ruff 0.17.3, build, optional python-docx, and existing release-smoke/dogfood entry points.

## Contract

- Base: `41d79cd`; isolated branch `codex/comprehensive-qa-20261206`.
- Exclusions: new roadmap features, real-provider requests, personal configuration/data, Apple Notes, paid services, releases/tags/uploads, and claims about operating systems not executed.
- Done: baseline and matching final checks recorded; each fixed defect has an observed failing regression followed by a pass; clean installation exercised outside the source tree; applicable existing end-to-end demos run; independent review completed; limitations retained.
- Exclusive write scope: the QA plan/review record and only implementation/test/documentation files associated with individually reproduced defects. Record exact paths before each production fix. Do not alter the shared slice queue or unrelated branch work.
- Evidence: `docs/review-comprehensive-qa-v1.json`; private command logs outside the repository. Evidence type and verification status are separate.
- Budget: one bounded audit pass over the existing suite, architecture and local journeys, then targeted fixes and one final affected-candidate verification round. Stop only for an actual external constraint; preserve unfinished findings explicitly.
- Rollback: revert this audit's isolated commits without rewriting existing sessions or office data.
- References: reuse M01 (request snapshots), M02 (terminal states), M03 (durability/recovery), M04 (artifact acceptance), M05/M07 (source/authority boundaries) in `docs/chatgpt-claude-reference.zh-CN.md`. These summarize separately versioned ChatGPT/Codex-host and Claude Desktop/Code evidence; they do not establish consumer-web parity, performance, or this candidate's correctness. Adopt explicit snapshots, terminal states and receipts; verify PocketChat behavior locally. No new reverse engineering.

## Execution checklist

Observed maintenance correction: bare `ruff check pocketchat tests` under the CI-pinned Ruff 0.17.3 selects newly expanded defaults and reports 3,317 style findings, while the repository CI's explicit `E9,F` selection passes. Narrow write scope to `pyproject.toml`: declare `lint.select = ["E9", "F"]` so the documented command and CI check the same rules without changing product code. Verify by running the exact documented command; no synthetic product regression is needed for declarative lint configuration.

Observed browser-harness corrections (test-only): `tests/office_p1_browser.cjs` retains keyboard assertions from before the Writing templates button, and checks Preview failures in the materials drawer despite the dedicated report preview/status contract. Both failures were observed in actual Chrome. Add the writing button to forward/reverse keyboard traversal; retain Word errors in the materials drawer and assert Preview errors in the active preview dialog, with viewport checks for both. No product behavior changes are justified by these stale assertions.

### Fix 1: provider redirect boundary

- Evidence: independent core review reproduced default urllib redirects retaining Authorization beyond the configured endpoint.
- Scope: `pocketchat/provider.py`, `tests/test_provider_http_boundary.py`, `docs/provider-adapters.md`, `docs/security.md`, `docs/security.zh-CN.md`.
- Completion: observed failing local HTTP redirect regressions for buffered/streaming calls; refuse redirect status without any second request or disclosed location; existing provider transport/error/stream tests still pass.
- Design: one explicit no-redirect opener per provider call, preserving existing HTTP error classification and redaction. No retries, fallback, model selection or new configuration.
- Incremental review found that overriding redirect_request alone rejects too late: urllib parses malformed Location first and can persist reflected text as an internal error. Observe the real-loopback RED regression, then reject in http_error_302 and its redirect aliases before Location parsing. Verify single POST and private errors/traces through both complete and Session on Python 3.9, 3.13 and 3.14.
- Matching transport mocks in `tests/test_kernel.py` and `tests/test_model_selection.py` must intercept OpenerDirector.open after this implementation change; retain the timeout and no-network assertions at the actual transport boundary.

### Fix 2: overwrite temporary file ownership

- Scope: `pocketchat/tools.py`, `tests/test_tools.py`; shared security documentation above.
- Completion: existing adjacent temporary files and symlink destinations remain unchanged; concurrent bounded overwrites do not share staging files; failed writes remove only their own temporary file.
- Design: random exclusive staging file in the existing target directory; preserve create-only model writes and explicit CLI overwrite semantics.

### Fix 3: rewind recovery ownership

- Scope: `pocketchat/recovery.py`, `tests/test_recovery.py`, `docs/cli.md`, `docs/cli.zh-CN.md`; shared security documentation above.
- Completion: prepared recovery refuses foreign valid/partial/replaced sessions and active writer claims without modifying their bytes; ordinary recovery from an absent target remains usable.
- Design: acquire the existing session writer claim before target creation/recovery; create-only publication of a complete target; existing mismatched targets are conflicts and are never deleted automatically. Preserve matching transaction receipts, source snapshots and completed evidence.
- References: adapt M02/M03 authoritative terminal/ownership and immutable recovery evidence from both existing reference lines. Neither reference proves this implementation; local regressions and reviewed code are the acceptance authority.

### Fixes 4 and 5: office summary and confirmation identity

- Scope: worker owns only `pocketchat/office.py`, `pocketchat/office_context.py`, `tests/test_office_context.py`, `tests/test_office.py` and `tests/test_office_backup.py`. The parent owns documentation, provider/tools/recovery, final verification and integration.
- Defect 4: a summary saved while a branch is in flight can refer to the branch that completion supersedes, leaving summary replacement, preview and backup unusable after restart. Observe the failing controlled-adapter regression, then refuse the conflicting summary write or preserve an explicit valid recovery path. Verify later preview and backup remain usable.
- Defect 5: a pending confirmation survives restoration into a different physical workspace with the same configuration. Bind new confirmation hashes to the actual workspace identity; reject the old confirmation after restore and accept a fresh preview, while preserving idempotent recovery of existing receipts.
- Existing contract references: OF09 and synthesis M01/M03/M05/M07. No schema migration, new capability, model call or personal data is authorized. Complete red/green evidence and targeted independent review before integration.

### Fix 6: close backup snapshot connections

- Evidence: baseline and final CPython 3.13 logs emit unclosed SQLite connection ResourceWarnings; snapshot uses the connection transaction context without closing its in-memory copy.
- Scope: parent owns `pocketchat/office_backup.py` and an additional regression in `tests/test_office_backup.py` after the office worker freezes its changes.
- Completion: assert the real in-memory SQLite snapshot connection is closed on both successful serialization and an injected read failure; snapshot/restore output and original store remain unchanged.
- Design: use contextlib.closing around the existing snapshot copy. No schema or transaction semantics change; the copy performs read-only queries after backup. Existing cleanup warnings are not converted into test failures or ignored.
- Trace the two remaining warnings to the pre-existing synthetic connection in tests/test_office_context.py and close that fixture explicitly. The focused tracemalloc run must retain warning visibility and produce no ResourceWarning.

- [x] Inventory modules, public commands, CI platforms, optional dependencies, and existing verification entry points.
- [x] Run `python -m coverage run --source=pocketchat -m unittest discover -s tests -v` on CPython 3.13 with office extras, and retain the actual result.
- [x] Run repository lint and independent core/office architecture reviews.
- [x] For each reproduced defect: record narrowed scope, add regression, observe the intended failure, implement the smallest correction, and run matching checks.
- [x] Run the final candidate suite on CPython 3.9 and 3.13, plus existing browser-handler and local end-to-end journeys; do not repeat unchanged passing checks without cause.
- [x] Build sdist/wheel and run the existing clean-environment release smoke; exercise office exports with the optional dependency.
- [x] Record coverage and unsupported/unexecuted surfaces separately from pass results.
- [x] Independently review the final changes, address actionable findings, and checkpoint the verified candidate with repository identity and scope checks.

## Final verification checkpoint

The final frozen production/test sources passed 2,128 tests on each of CPython 3.9.6 and 3.13.18 on macOS arm64 (2,127 passes and one runtime-dependent skip per run). In-process statement coverage is 86%. Fourteen actual Chrome acceptance groups, 112 installed command help entry points, isolated sdist/wheel builds, clean installation and installed optional DOCX/backup readbacks passed. Independent core and office reviewers approved all six corrections. Remote CI, integration and publication are recorded separately and do not inherit these local results. The review record lists the exact paths, source hashes, evidence scopes and limitations.
