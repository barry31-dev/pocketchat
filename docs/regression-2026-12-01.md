# Comprehensive regression — 2026-12-01

## Scope and completion check

Goal: continue the maintainer's request to test and improve the existing CLI
and browser office workflows after `9cb62cd132ebbff419eac8d6675e512459a751d2`.
Exercise every existing browser acceptance mode as well as the Python suite,
the CI lint configuration, packaging and installation outside the source tree.
Fix reproduced defects with the smallest matching change.

This is maintenance of existing behavior, not a new product capability or a
claim that the roadmap's unfinished packages are complete. No real provider,
paid service, credentials, live workspace, release or data migration is part
of this pass. Direct and indirect Apple Notes access is prohibited.

Exclusive write scope: `tests/office_p1_browser.cjs`,
`pocketchat/office_static/app.js`, `docs/office-web.md`,
`pocketchat/office_static/index.html`, `docs/office-web.zh-CN.md`,
`CHANGELOG.md` and this record. The shared
queue and historical review records remain intact.

Completion: execute all existing browser modes using owned loopback fixtures,
record actual passes and refusals, close reproducible blocking findings, and
obtain a fresh-context technical review. Budget: one broad baseline pass and
bounded finding corrections, at most three review rounds. Rollback: revert
the maintenance commit; no workspace format or stored data is changed.

## Reference decisions and plan

Reuse the versioned [ChatGPT / Claude synthesis](chatgpt-claude-reference.zh-CN.md):
M02 separates cancellation acknowledgement from the terminal receipt, using
R-G-RUN and R-C-CTX; M03 separates drafts, durable history and recovery, using
R-G-STORE and R-C-RESTORE. Adapt those principles to the existing cross-client
stop and recovery checks. Neither reference proves browser keyboard behavior,
DOCX layout or provider quality. No original binary, research archive or
competitor application is re-executed in this pass.

1. Run the full Python baseline and each existing browser acceptance entry.
2. Reproduce failures before changing behavior or its tests. Preserve the
   current documented keyboard and consent contract.
3. For the stale long-conversation test, use `Shift+Enter` for a newline and
   test the current native focus order: Message → Add files → Create report
   → Preview request, then reverse back to Add files. Assert that typing a
   multiline draft grants no consent and appends no saved messages.
4. Re-run that acceptance entry and the composer journey after correction;
   retain other baseline results within their exact scope.
5. Review the diff, record remaining gaps and checkpoint with the published
   repository identity.

### Bounded draft-preservation amendment

The editor and `saveDraft()` accept pastes larger than the server's 12000-byte
message limit. `restoreDraft()` instead treats a string over 12000 JavaScript
code units as corrupt and silently replaces the entire draft with empty
defaults. This conflates an editable, unsent draft with an admitted request;
it can lose text after rejection, refresh or conversation switching.

Complete this existing recovery loop by retaining a saved string unchanged
while preserving the other draft type checks, consent reset and server-side
admission. Rejected text can then be shortened. First add a failing isolated
state regression for ASCII/Unicode and new/existing conversations; add an
actual browser rejection → reload → switch → shorten → confirm → send journey.
No storage version or provider contract changes. Browser storage capacity is
unchanged; save failures still warn the user to copy the draft. Revert the
single restore condition and its tests to roll back.

### Bounded lifecycle amendment after independent review

The first fresh-context review reproduced four additional defects in the same
existing browser lifecycle. The completion check now also requires:

- A generation/current-run guard after each asynchronous poll read. A completed
  run's failed list refresh must not restart polling or touch another draft.
  Delayed older polls must not clear a newer run or its receipt.
- Reconcile successfully saved files after a partially failed upload. New
  selections become eligible only after readback makes them visible; failed
  readback retains no invisible new selection and reports the saved/readback
  distinction. No automatic upload retry.
- Keep editing disabled until the initial draft is hydrated, including before
  the deferred application script loads. Release normal controls only when
  the matching draft has been restored.
- Restore focus after branch preparation releases the mutation lock. Keyboard
  activation of both Edit question and Regenerate must allow immediate typing.

Add observed red tests before these minimal fixes. Reuse M01/M03/M05 from both
reference lines for context ownership, recovery and disclosure; their research
does not prove this browser implementation. Keep existing APIs, schemas,
request admission and single-worker semantics unchanged.

## Evidence scope

Source type **C**: repository code, tests and CI configuration. Source type
**V**: the local executions below. Verification status is independent of
source type. Environment: macOS 27.0 / build 26A428, arm64, Python 3.9.6,
Node 22.23.4 and Chrome 158.0.8127.88. Office-only runs use an isolated venv
with `python-docx 1.2.0`, `lxml 6.2.1` and `typing_extensions 4.16.0`.
Browser providers are deterministic local fixtures, never real accounts.

Commands run from the package root except the clean installation check.
Browser commands below abbreviate the environment: `OFFICE_PYTHON` points to
the isolated interpreter, `NODE_PATH` selects installed Playwright, and
`OFFICE_OUTPUT` is a fresh, private, canonical temporary directory for each
run. Runtime artifacts and screenshots stay outside Git.

| Actual command / entry | Status | Actual output / exit |
|---|---|---|
| `python3 -m unittest discover -s tests -v` | verified | Ran 2009 tests in 165.483s; OK, skipped=2; exit 0. This is the unchanged production baseline, not a fresh run after test-only edits. |
| Isolated office interpreter: `python -m unittest tests.test_office_docx -v` | verified | Both DOCX cases passed, including actual package/source-manifest readback; exit 0. The default interpreter's optional-export case was skipped. |
| `python -m ruff check --select E9,F pocketchat tests`, Ruff 0.17.3 | verified | CI-equivalent configuration: All checks passed; exit 0. |
| `python3 -m build` | verified | Built 1.2.0 sdist and wheel; exit 0. Setuptools emitted existing license metadata deprecation warnings. |
| Fresh venv install of that wheel, `pocketchat --version`, `pocketchat --help` outside the source tree | verified | Installed 1.2.0, both CLI entry checks passed; loaded package location was the venv's site-packages, not the source tree; exit 0. |
| `OFFICE_RACE_ONLY=1 node tests/office_p1_browser.cjs` | verified | 18 state/consent cases passed; exit 0. |
| `node tests/office_p1_browser.cjs` | verified | Cross-client creation/revision, sources, exact old/new MD and DOCX versions, search, archive/restore, isolated drafts, receipts, branching and live backup/restore passed; no page errors; exit 0. |
| `node tests/office_foundations_browser.cjs` | verified | Project identity/instructions/memory, stale previews, summaries/originals, backup/restore, explicit legacy upgrade and request recovery passed; actual HTTP payload equalled the displayed payload; one fixture provider call; exit 0. |
| `OFFICE_COMPOSER_ONLY=1 node tests/office_p1_browser.cjs` | verified | Eight journeys passed, including IME guards, duplicate protection, explicit consent, rejection focus, multiline drafts, phone bounds and stop/retry; no page errors; exit 0. Repeated after the test correction. |
| `OFFICE_LAYOUT_ONLY=1 node tests/office_p1_browser.cjs` | verified | Four groups across widths 320/390/650/768/900/1440: navigation, drawer focus, message location, breakpoint cleanup; no page errors; exit 0. |
| `OFFICE_LAYOUT_REVIEW_ONLY=1 node tests/office_p1_browser.cjs` | verified | Three groups: named phone document entry, short-screen branch consent/Send access, visible drawer errors; no page errors; exit 0. |
| `OFFICE_USABILITY_ONLY=1 node tests/office_p1_browser.cjs` | verified | Rename without native prompt and mobile search/message navigation at widths 320/390/650/651/1440; no page errors; exit 0. |
| `OFFICE_REVERSE_EXPORT_ONLY=1 node tests/office_p1_browser.cjs` | verified | Two browser materials, CLI revision, exact old/new MD and DOCX downloads, manifest/readback and keyboard preview/Escape; no page errors; exit 0. |
| `OFFICE_REMAINING_ONLY=1 node tests/office_p1_browser.cjs` | verified | Initial failure at line 343: old Enter-newline expectation, exit 1. After that correction, line 361 exposed a second obsolete tab-order assertion, exit 1. After both corrections: 400-message search, multiline draft/reload, native focus, both stop directions, retained stopping slot, explicit retry and no saved cancelled output all passed; no page errors; exit 0. |
| `node tests/office_browser.cjs` on its own fixture server | verified | Lost-response receipt recovery, chat, source import, report/revision, DOCX download, reload and phone bounds all passed; no page errors; exit 0. |

Baseline built wheel SHA-256:
`fe5e412d734f86a8eef13803e705e74889a3dc1b74436210e4fbb4a340a2339a`.
This is a local artifact identity, not a published wheel or Release.

## Reproduced lifecycle defects and matching regressions

Source type **C**, verified against the baseline code, and **V**, verified
within the fixture/VM scopes below. The first independent review found the
poll ownership, partial-upload, startup and branch-focus defects. The parent
agent separately reproduced oversized-draft loss.

| Defect | Observed red | Minimal correction / green |
|---|---|---|
| Oversized drafts silently erased on restore | Isolated state assertion failed; real browser rejected the message, then lost it on reload; exits 1 | Remove the send-size check from draft type admission. Six ASCII/CJK/emoji × new/existing restoration variants retain text and report intent without consent or dispatch. Browser rejection → reload → switch → shorten → fresh consent → one saved turn passes. |
| Finished run restarts polling after a list refresh failure | Controlled retry rendered A over B's draft; exit 1 | Separate list readback failure from receipt polling, preserving the known terminal state. The regression keeps B's identity/draft and observes only one run read. |
| Older overlapping poll clears a newer run and receipt | Delayed A result replaced B; exit 1 | Guard asynchronous results and errors by watcher generation, current run and conversation. New B identity/run/receipt/draft remain intact. |
| Partial upload retains invisible material | State case displayed zero controls despite a selected saved file; browser timed out waiting for the saved source; exits 1 | Read back partial success before adding selections, display the retained file and error, and allow deselection. On readback failure, no new selection is admitted. Real HTTP send bodies exclude removed/unverified source IDs. |
| Startup overwrites early input | Delayed project hydration exposed an enabled Message; exit 1 | Native initial disabled editor plus application hydration lock. Browser checks disabled controls during the delay and draft preservation after typing/reload once ready. |
| Branch preparation leaves focus on BODY | Keyboard Edit question failed its focus assertion; exit 1 | Focus Message after releasing the mutation lock. Both Edit question and Regenerate accept immediate keyboard typing in the complete P1 flow. |

After correction, `OFFICE_RACE_ONLY=1` passed **23/23** cases and
`OFFICE_COMPOSER_ONLY=1` passed **11/11** browser journeys, both exit 0.
The full P1 and office-foundations browser runners also passed after the
production changes, with no page errors and exact actual/displayed HTTP payload
equality preserved. These results supersede only their matching baseline
scopes, not the unrun boundaries below.

### Final verification after production fixes

| Actual check | Source / status | Result / exit |
|---|---|---|
| `python3 -m unittest discover -s tests -v` | V / verified, Python 3.9.6 | Ran 2009 in 153.704s; OK, skipped=2; exit 0. One unsupported-runtime-only file-change test is inapplicable on this secure-I/O runtime; one optional DOCX test is covered separately in the office venv. |
| Ruff 0.17.3: `python -m ruff check --select E9,F pocketchat tests` | V / verified | All checks passed; exit 0. |
| Existing base, P1, foundations, remaining-P1, layout, layout-review, usability and reverse-export browser entries | V / verified, Python 3.9.6 office venv / Chrome 158 | All passed again after the fixes; no page errors. Real keyboard branch activation/typing is included in P1. Exit 0 for each entry. |
| State and composer entries | V / verified | 23 state cases and 11 browser journeys passed, exit 0 for each. |
| `python scripts/release_smoke.py --repo . --work-dir PRIVATE_DIR --json` | V / verified, bundled Python 3.12.16 / pip 26.2.2 | Built and installed wheel 1.2.0, validated all 93 manifest members and 11 command families; ok=true; exit 0. Three current browser asset digests also equal both wheel and installed manifest entries. |
| Node syntax checks for app/browser runners; `git diff --check` | V / verified | Passed; exit 0. |

Final smoke wheel: `pocketchat-1.2.0-py3-none-any.whl`, 431113 bytes,
SHA-256 `d42153911e3e9f865fa0d30bf31ba9b0821f3f13a0c433f16dc6635b0f6c5f71`.
This artifact is local and has not been uploaded.

The first startup-browser test attempt incorrectly opened another page in an
owned-page context and was rejected by Playwright. That is a test harness
error, not valid product-red evidence. A separate authenticated browser
context then reproduced the actual enabled-before-hydration defect.

## Findings and environment refusals

- **Fixed / test only:** the remaining-P1 acceptance script predated Enter-to-send
  and the current composer control ordering. The missing-consent send attempt
  correctly preserved the draft and focused confirmation, so the second typed
  paragraph did not enter Message. Changing production back to the old behavior
  would have broken the documented contract. The corrected test uses the native
  controls and checks both forward and reverse tab order.
- **Environment / resolved:** no `python` or `ruff` command was on PATH, Node
  could not initially resolve Playwright, and the default Python lacked the
  optional DOCX extra. Explicit interpreters/dependencies resolved these checks.
  No repository dependency or runtime default was changed.
- **Environment / resolved:** macOS `/tmp` is a symlink, so the workspace safety
  check refused that fixture location. A failed fixture is never silently reused;
  subsequent browser runs used fresh canonical directories.
- **Lint scope:** a preliminary Ruff 0.17.6 run inherited broader local rules and
  reported 3135 findings, exit 1. The repository CI pins Ruff 0.17.3 and selects
  E9/F; that exact configuration passed. No mass formatting or unsafe autofix
  was applied, and broad-rule cleanliness is not claimed.
- **Packaging / resolved with an explicit toolchain:** the system Python 3.9.6
  / pip 21.2.4 toolchain generated `UNKNOWN-0.0.0-py3-none-any.whl` through
  `pip wheel`, so release smoke correctly refused its distribution identity.
  A direct repeat reproduced the malformed metadata, exit 0 from pip but exit 1
  from the verifier. The same source passed the existing release-smoke entry
  using bundled Python 3.12.16 / pip 26.2.2. The system toolchain is not claimed
  repaired, and no verifier rule was weakened. The earlier `python -m build`
  baseline used its own isolated backend and built the named 1.2.0 artifact.
- **Visual gap:** browser screenshots were generated; attempts to display two
  local images returned unsupported image content. DOM bounds/focus assertions
  passed; pixel-level visual inspection remains **unverified**.

## Review, checkpoint and remaining boundaries

Fresh-context technical review completed in two rounds. Source type **C**,
status **verified**, scope: the changed app/HTML, regression assertions, this
record and the English/Chinese documentation. The second round found no
additional actionable issue or open review blocker. It did not independently
rerun the parent agent's full suites or browser matrix.

Source type **V**, status **verified**, scope: two additional independent
offline VM probes in round two. An old conversation read completing after a
newer B run, and an old run read rejecting after B started, both preserved B's
identity, draft, run, pending receipt and notice; both exit 0. No provider calls
were made by those probes.

The checkpoint uses the repository's published author and committer identity.
Implementation completion, local verification and technical review are
separate from human usability acceptance, integration and publication.

Real-provider reasoning/citation quality, native OS IME interaction, Safari,
other operating systems, DOCX rendered pagination and remote deployment/CI
are **not run** in this pass. Fixture HTTP and readable ZIP/XML are not those
proofs. No main integration, tag, Release or package upload is claimed;
publication status remains owned by [the release ledger](release-ledger.md).
