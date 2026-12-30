# Existing chat usability repair and demo verification

## Slice contract

- Goal: make existing browser chat failure/retry and copy feedback belong to the
  conversation that produced it, and verify a usable offline office demo.
- Exclusions: no new product capability, endpoint, schema, provider, visual
  redesign, migration or implicit sending. Existing CLI and office boundaries
  in [office-web.md](office-web.md) remain authoritative.
- Completion: reproduce each repair with a failing real-handler regression;
  pass those regressions, relevant existing browser journeys, the Python suite,
  lint, build and clean-install smoke. Exercise chat, selected material, report
  revision and exact-version export with an owned offline provider.
- Exclusive write scope: the primary agent owns `pocketchat/office_static/app.js`,
  `tests/office_p1_browser.cjs`, `tests/test_office_chat_feedback.py`, this page,
  `docs/review-demo-usability-v1.json` and `CHANGELOG.md`. Other checks are read-only.
- Evidence: this page and the review record; raw logs and synthetic browser
  captures remain outside the repository. Record type and status separately.
- Budget: one bounded repair slice, seven focused handler cases, one final full
  verification round, and browser acceptance at the changed interaction layer.
  Repair observed failures; leave unrelated findings explicitly unverified.
- Rollback: revert this repair commit. No user data or configuration migration
  is needed. A failed navigation must preserve the current draft and feedback.

## Reference decisions

Use [the versioned ChatGPT/Claude synthesis](chatgpt-claude-reference.zh-CN.md):
M02 combines R-G-RUN / R-G-FLOW with R-C-CTX / R-PAIR; M03 combines
R-G-STORE with R-C-RESTORE. Adapt their separation of request identity, final
receipt and recovery to existing conversation-bound UI feedback. Retry only
restores an unsent draft and still needs the existing explicit confirmation.
These static/historical references do not establish browser clipboard support,
this repair's behavior, real-provider quality or consumer-web equivalence.
Original applications and original research logs: **not run**.

The existing interaction design is recorded in
[FigJam](https://www.figma.com/board/m2xUZsVwkBbEhTzh7u74iA).
It specifies existing state transitions, not a new interface or runtime feature.

## Initial observations

- C / verified: a failure notice and its retry callback survive a successful
  `openConversation` when the destination has no failed run. The callback has no
  conversation ownership check.
- C / verified: Copy catches rejected clipboard promises but a missing API or
  synchronous exception escapes before that catch is attached. Delayed copy
  feedback can also overwrite another conversation's notice.
- V / verified: on macOS arm64 / Python 3.9.6 the unchanged source ran 2159
  tests in 187.743 seconds, exit 0, with 30 skips. Optional Word support was
  absent in that interpreter. This is baseline evidence, not final acceptance.
- V / verified: initial Chrome headless checks covered a 400-message synthetic
  conversation, new chat, consent focus, chat completion, draft reload without
  restored consent, materials entry and five viewport sizes from 320 to 1440px.
  No document overflow or page errors were observed in those checks.
- Delegation: three requested read-only agent tasks were rejected by the
  service with HTTP 403 `subagent_disabled`; no delegated review was completed
  at that checkpoint. A later successful independent review on 2026-12-30
  approved the exact repair; see [the updated review record](review-demo-usability-v1.json).

## Final verification

Environment: macOS 27.0 arm64, CPython 3.9.6, Node 22.23.4, headless Chrome
159.0.8154.113, optional `python-docx` 1.2.0 in an isolated environment. All
provider calls in these checks target an owned loopback fixture.

| Source type | Status | Command / scope | Actual result | Exit |
| --- | --- | --- | --- | --- |
| V | verified | `python3 -m unittest tests.test_office_chat_feedback -v`, before repair | Seven real-handler cases: three passed, four failed on stale notice/retry, missing clipboard and late feedback | 1 |
| V | verified | Same focused command, after repair | One Python wrapper passed; all seven handler cases passed | 0 |
| V | verified | `OFFICE_RACE_ONLY=1 node tests/office_p1_browser.cjs` | 87 / 87 real-handler regressions passed | 0 |
| V | verified | `python -m unittest discover -s tests -v` | 2160 tests in 214.092 seconds, OK, one skip | 0 |
| V | verified | `python -m ruff check pocketchat tests` | All checks passed | 0 |
| V | verified | `python -m build --outdir <private-artifacts>/dist` | Built sdist and wheel; existing license metadata deprecation warnings remain | 0 |
| V | verified | Clean-environment wheel install from outside the source tree, then `pocketchat --version` and `pocketchat --help` | `pocketchat 1.2.0`; complete CLI help; installed `app.js` byte-equals repaired source | 0 |
| V | verified | Existing `tests/office_p1_browser.cjs`, default browser mode | CLI/browser revisions, two materials, search, archive/restore, isolated drafts, old/new Markdown and Word exports, receipt recovery, backup/restore and chat branches passed; zero page errors | 0 |
| V | verified | Same entry, `OFFICE_COMPOSER_ONLY=1` | Eleven journeys passed, including confirmation, multiline/oversized drafts, synthetic IME guards, partial uploads, bounded phone editor, Stop and explicit retry; zero page errors | 0 |
| V | verified | Dedicated real-Chrome repair probe | Navigation clears the injected failure notice, detached retry cannot replace the destination draft, missing clipboard shows selection guidance, exact saved-text copying and delayed feedback scoping pass; zero page errors | 0 |
| V | verified | Fresh offline demo preparation | One ordinary chat, two selected materials and two immutable report versions are ready; zero page errors | 0 |

The single suite skip is the unsupported-runtime refusal case: this runtime
already supports secure file changes. It is not an unexecuted Word test.
The Chrome repair probe injects a failure notice into an owned saved receipt;
it does not claim a real upstream failure. Real-handler tests cover the failure
payload, and existing composer journeys exercise cancellation and rejection.

The final desktop and 390px screenshots were inspected: message text, composer,
confirmation and actions are readable without horizontal document overflow.
The wheel's repaired `app.js` SHA-256 is
`453bebe4f32900327a6be81bead9e24f03d1f0cd8258de147ab47b0a2ee3cd37`.
Raw result hashes are retained in the review record. Build evidence covers the
runtime and tests at the repair checkpoint; these final documentation receipts
were written afterwards. No runtime or test change followed that checkpoint.

## Reproduce an offline demo

From the package root, install the existing optional office dependency and start
the existing fixture with a fresh output directory:

```bash
python3 -m pip install '.[office]'
python3 examples/office-demo.py --output ~/pocketchat-office-demo
```

Use a real path without symbolic-link components. The fixture refuses an
existing directory. Open the private link formed from the printed `origin`,
`/#` and `token`. Keep the token and workspace outside commits. This fixture
returns canned local replies; it demonstrates the interaction and data flow.
It starts a fresh workspace: it does not seed materials, report versions or
saved calculations, or enable schema-seven/eight capabilities. The original
prepared acceptance demo used a separate private workspace with Markdown
notes, a small CSV table, ordinary chat and two weekly-handover versions.
No existing user workspace or configured provider was changed.

To exercise the current complete text and CSV interaction with this fixture:

1. Create a conversation and send an ordinary question after reviewing its
   request. Reopen it to inspect saved history. Replies from this fixture are
   canned, so this checks interaction rather than model content quality.
2. Use **Add files** to import the [weekly brief](../examples/office-weekly-brief.md)
   first, then the [six-row CSV](../examples/office-weekly-amounts.csv). In
   **Materials & drafts**, keep only the brief checked. The raw CSV is still
   available for local calculations.
3. Open **CSV table**, select columns `0,1` and rows `1` through `6`, then
   **Preview selection**. Set Amount to `decimal`, leave Group as `text` and
   choose **Back up & enable CSV calculations**. Add a deduplication step on
   `0,1` and a group step on `0` with value column `1`. Choose a bar chart with
   X `0`, Y `3` and unit `USD`. Review the recipe and save the exact result.
   **Show saved chart**. A totals `30.30` and B totals `20.00`. B has three
   rows but only two numbers: its mean is `10.000000`. See the
   [calculation rules](office-csv.md#review-calculate-and-reopen).
4. Choose **Use exact result in report**, then **Back up & enable result
   references**. Ask for a weekly report. Check that the request contains the
   brief and result but not the raw CSV. Confirm the send. The local fixture
   returns fixed text; the result appendix preserves the actual calculation.
5. In version 1, open **Preview** and **Fact review**. In **Structure & changes**,
   select the paragraph below **Risks** and ask to clarify the budget risk.
   The demo returns a fixed budget fragment for a selected block. On version 2,
   choose **Revise** and ask to shorten the entire report. Review and confirm
   each request separately.
6. Reload and export **version 2** as Markdown and Word. Check that its budget
   paragraph is still present even though version 3 is shorter. For CLI access,
   use `--data-dir ~/pocketchat-office-demo/workspace` with the commands
   `office conversations list`, `report review` and `export` from the
   [CLI guide](cli.md#office--shared-browsercli-workspace-p1-foundation).
   Save a backup and restore it to a new directory to inspect the same history.

For actual model behavior, use an explicitly configured supported profile in
the normal `web --config FILE --data-dir DIRECTORY` or CLI entry. The bounded
[xingchigpt acceptance record](review-office-analysis-report-v1.json) identifies
the tested route and samples; the fixture never switches to that service.

## Remaining verification boundaries

Later representative xingchigpt-route CLI/browser chat, cancellation, explicit
retry, report generation and two controlled revisions passed. Independent
known-answer/content checks and all six exact-version Markdown/Word exports
passed; see [Responses evidence](review-office-responses-v1.json) and
[the report workflow record](review-office-analysis-report-v1.json). Supported
synthetic WPS samples passed native reading, edit/save/reopen and pagination
checks. These separate observations do not certify every model answer or
every generated document. Microsoft Word and native PDF are **not run**;
WPS font substitutions remain unknown. Safari/Firefox, native OS IME and
Linux/Windows browser execution are also **not run**.

Independent technical review subsequently approved the repair and dependent
office slices. Exact candidate checks, CI and main integration are recorded in
[the delivery record](review-daily-office-delivery-v1.json), separately from
these historical repair runs. Publication facts remain owned by
[the release ledger](release-ledger.md).
