# Word Text Boundary Implementation Plan

**Goal:** Give both clients an actionable Word-export refusal for saved Unicode text that cannot be represented in DOCX XML, while keeping the original Markdown, source identities and history available unchanged.

**Architecture:** Extend the existing deterministic renderer's admission check for U+FFFE and U+FFFF in the report and emitted metadata. Return a content-free `OfficeError` with status 409 and the existing Markdown recovery path before creating a document. Keep the shared CLI/HTTP route, optional dependency and durable formats unchanged.

**Tech stack:** Existing Python, python-docx, unittest, real local CLI processes and authenticated loopback HTTP. No new library API or runtime dependency.

## Contract and design decision

- Authority: the maintainer's 2026-12-07 request to plan and independently develop/test, plus AGENTS sections 3.1 and 6. This is bounded maintenance of the approved S2 Word delivery, on frozen reviewed local candidate `12ac2e2`, not a new product direction.
- Existing dependencies: reuse S1 and S2 evidence. GitHub's read-only permission response on this date still reports `push=false`; integration and exact-candidate remote CI remain outstanding. This maintenance does not close S2 visual acceptance, A11, S3/PDF, cleanup or the overall version.
- Observation: actual `render_docx` calls with U+FFFE in the saved body or U+FFFF in a source filename raise the XML library's `ValueError`; the HTTP/CLI adapters replace it with a generic failure. Both strings are admitted UTF-8 by the existing text store. Actual 800-token tall-row and 200-token long-code samples preserve all numbered text in the bundled reader; these diagnostics do not establish visual correctness. The local image viewer returned `Unsupported Image`.
- Alternatives: replacing/removing characters silently would change saved text in the delivered copy; rejecting such text at storage admission would break existing text/Markdown behavior. Choose an explicit format-specific refusal and recovery through exact Markdown.
- Exclusions: do not sanitize or rewrite content, change text admission/storage/backup schema, add PDF or binary import, change provider requests, retry publishing, install readers/fonts or access Apple Notes. No automatic fallback or model call.
- Done: new renderer and real client regressions fail for the intended generic-error defect, then pass with the same typed refusal; Markdown contains exact saved text and sources; source/version records and snapshots remain byte-identical before/after export, reopen and new-directory restore; refused CLI writes leave no output file or overwrite. Ordinary valid Unicode Word export and existing dependency/identity/delivery checks remain green.
- Exclusive write scope: `pocketchat/office_docx.py`, `tests/test_office_docx.py`, `tests/test_office_docx_delivery.py`, `docs/office-docx-export.md`, `CHANGELOG.md`, this plan, and `docs/review-office-word-text-boundary-v1.json`. Other worktrees and the shared queue remain untouched.
- Evidence: focused red/green logs and review record; raw synthetic workspaces and outputs stay outside the repository. Source type, verification status and scope are separate.
- Budget/stop: one bounded implementation and focused verification round, plus repairs only for new failures. Do not expand to new format backends or repeat passing full suites.
- Rollback: ordinary revert of this format-specific guard and tests; original workspaces require no migration and Markdown remains available.

## References and complete user outcome

Reuse `docs/chatgpt-claude-reference.zh-CN.md`: ChatGPT R-G-STORE/R-G-FLOW and Claude R-C-RESTORE/R-C-FLOW inform M03/M04 immutable saved identity, recovery and usable artifact separation. Adapt these to an explicit Word failure with an exact-text Markdown recovery path. Neither reference line proves XML or Office character support (M08); the actual renderer/client regressions supply that evidence. Reject silent mutation and automatic resubmission. No new reference target execution.

Both browser downloads and `office export --format docx` use the existing shared renderer. The admitted saved body/source identity stays readable through view/Markdown, including after restart and backup restore. The synchronous refusal creates no operation to cancel, partial download or background state. Local CLI/HTTP tests cover the changed path; fresh browser pixel inspection and manual Word editing remain unverified/not run, respectively.

## Implementation and verification

- [x] Add renderer regressions for U+FFFE/U+FFFF in paragraphs, headings, lists, code, table cells and exported metadata; assert content-free status 409 and Markdown advice. Add a valid Unicode roundtrip.
- [x] Add real offline/shared CLI and authenticated HTTP regressions: seed through the real store, refuse only Word, preserve exact Markdown, leave no refused output file, retain snapshots and source/version identity across reopen and new-directory restore, and tripwire provider calls.
- [x] Run the new cases before editing production; record intended failures. Renderer red: 18 XML `ValueError` subcases; client red: generic CLI error and HTTP 400 instead of the explicit refusal. An earlier test fixture lacked `revision_id=None`; corrected before the authoritative client red run.
- [x] After the existing optional-dependency admission, reject these two XML-incompatible code points in strings the renderer emits before document construction. Retain the existing missing-dependency behavior.
- [x] Preserve source iterators during the added preflight: a new regression first failed because validation consumed the iterator and omitted its manifest. Materialize the source sequence once; the same regression passes.
- [x] Run `python -m unittest tests.test_office_docx tests.test_office_docx_delivery tests.test_office_cli tests.test_release_process_docs -v` with office extra: initially 77 tests passed in 18.197 seconds; after the iterator correction, final 78 tests passed in 18.095 seconds on CPython 3.12.16, python-docx 1.2.0. Pinned Ruff 0.17.3: `ruff check pocketchat tests` passed on final sources; whitespace check passed.
- [x] Update the existing format help and English changelog. Independent review approved the initial diff and the iterator/evidence delta in two rounds, with no actionable findings. Record actual verification and limits, then checkpoint with the repository's published identity.

## Next steps

Finish the existing S2 per-page visual acceptance when image inspection works. Then evaluate S3's two bounded PDF candidates under its separate contract; keep S4 reference-aware cleanup after that dependency. Resume normal integration only through the existing authorized path when its permissions permit it. The current permission refusal is recorded, not retried or bypassed.
