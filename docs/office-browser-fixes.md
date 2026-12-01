# Browser rename and mobile search repair

Date: 2026-12-01. Base: `7a1b9efabd56b974944790abb94aeb1fd0055bbd`.
Authority: the maintainer requested a repair plan followed by implementation.

## Slice contract and design

Goal: complete the existing conversation rename and workspace search journeys
in the embedded browser and at phone widths, preserving the current local APIs.
Not doing: new provider behavior, streaming, service restart recovery, new CLI
commands, a navigation redesign, or replacement of unrelated native dialogs.
Exclusive write scope: `pocketchat/office_static/{app.js,index.html,style.css}`,
`tests/office_p1_browser.cjs`, this contract, `docs/office-web.md`,
`docs/office-web.zh-CN.md`, `docs/review-office-browser-fixes-v1.json`, and
`CHANGELOG.md`. No shared queue edits.
Budget: one bounded repair and at most three review rounds; stop for a concurrent
writer or a repeated unexplained failure. Rollback: revert these UI/test/docs
changes; no migration or stored-format change is involved.

Source type C, verified by source inspection: rename directly invokes
`window.prompt`; the <=650px stylesheet hides `.search-label`. Source type V,
prior maintainer test: embedded prompt throws, and 390px search is unreachable.
Those observations do not establish Chrome/Safari behavior.

Options considered:

1. Use the existing page-dialog pattern for rename and retain a compact visible
   search field on phones. Selected: discoverable, keyboard accessible, small
   change, and no new search state machine.
2. Inline title editing plus a mobile search toggle. Viable, but introduces more
   layout/focus states and hides a frequently used entry behind another action.
3. Catch native-prompt failures. Rejected: it cannot provide the missing input
   flow and leaves the host-dependent failure as the primary interaction.

The rename dialog pre-fills and selects the current title, provides Save and
Cancel, supports Enter and Escape, and restores focus to the title button.
Bind it to the opened conversation ID. Reject blank and >240-byte UTF-8 titles
before writing; keep the server authoritative for all validation. While saving,
prevent duplicate submission, switching, and dismissal. Failed writes retain
the entered title and expose an alert for correction/retry/cancel. A successful
write refreshes the title/list/search projection; readback failure is reported
separately from a completed save. Unsaved rename input is ephemeral and is
discarded on refresh; the saved title reloads from the existing database.

At <=650px keep the existing labelled search field visible, reduce its spacing,
and retain the same archived filter, results, empty-result message, and exact
message focus. Keep results scrollable and prevent long titles from overflowing.
No separate mobile index, persistent search data, or duplicate search input.

## Reference decisions and limits

Reuse [the pinned synthesis](chatgpt-claude-reference.zh-CN.md), M03 and M06:
ChatGPT line R-G-STORE §§2–5 / R-G-FLOW §4 (recorded Codex host
26.1103.31037 / build 25241 and individually identified flow samples), and Claude
line R-C-RESTORE §§2–3 / R-C-FLOW §5 (Code CLI 2.1.316). Adapt their distinction
between saved facts, projections and independently checked outcomes. Neither
line establishes consumer-web rename controls, embedded prompt support or
responsive search layout; our browser regressions must establish those facts.
Source type R: existing synthesis read; original targets/logs not run or reread.
The UI choices here are project interpretation, not copied proprietary UI/code.

## Implementation and completion checks

- [x] Extend the existing P1 browser runner with a focused usability mode; make
  native `prompt` throw and independently observe both original failures.
- [x] Implement the page rename dialog and compact mobile search; retain API,
  CSRF, archived/read-only and busy-state contracts.
- [x] Browser checks: keyboard opening, initial focus, Cancel/Escape with zero
  writes, blank/UTF-8 limit, failure and retry, duplicate-submit guard, saved
  title/list/search readback, reload, preserved chat draft, archived refusal.
- [x] Search checks: visible at 390px and breakpoint widths, keyboard reachable,
  title filtering, body match focus, no-results and clear; no page overflow.
- [x] Run existing fast UI race tests and focused web/store tests once; capture
  desktop/mobile screenshots and check layout bounds; exercise the actual embedded browser.
- [x] Update English/Chinese office docs and changelog, obtain independent
  technical review, record commands/runtime/results, and prepare the repair for commit.

Run the focused browser suite from the package root using available Playwright
and Chrome, with a new private output directory:

```sh
OFFICE_USABILITY_ONLY=1 OFFICE_OUTPUT=/private/tmp/pocketchat-usability-evidence \
  node tests/office_p1_browser.cjs
OFFICE_RACE_ONLY=1 node tests/office_p1_browser.cjs
python3 -m unittest discover -s tests -p 'test_office_web.py' -v
python3 -m unittest discover -s tests -p 'test_office_store.py' -v
git diff --check
```

CLI entry changes are inapplicable: existing CLI rename/search APIs stay as-is;
CLI readback independently checks the browser writes. These two actions do not
call the model. Existing chat/upload/report/download evidence is reused and
does not prove any newly unexecuted flow. User acceptance, integration, and
publication are separate from implementation and local verification.

## Execution evidence

Source type V; verified scope: macOS 27.0 arm64, Python 3.12.16, Node
v22.23.4, installed Google Chrome 158.0.8127.88 through Playwright, and the actual
Codex embedded browser. All fixtures were synthetic, owned loopback services.
Provider logs for the browser-only checks contain zero calls.

| Check | Actual result | Exit code |
|---|---|---|
| Focused usability mode before implementation | Both expected regressions observed: missing page rename dialog with native prompt disabled; mobile search hidden | 1 |
| Focused usability mode after implementation | Both journeys passed, no page errors, five widths 320/390/650/651/1440 | 0 |
| Focused usability mode after review test corrections | Same journeys plus active-search title refresh and search-readback failure | 0 |
| `OFFICE_RACE_ONLY=1 node tests/office_p1_browser.cjs` | 18 passed | 0 |
| Python web tests, command above | 7 passed | 0 |
| Python store tests, command above | 18 passed | 0 |
| `node --check` on app and test runner; `git diff --check` | Passed | 0 |
| Actual embedded browser | Saved new title, reload retained it, 390px search found and focused Saved question 123, no horizontal overflow; blank-title error and Escape focus restoration; no page errors | UI action evidence, no shell exit code |

Initial harness attempts exposed two setup issues before the actual red run:
macOS `/tmp` symlink refusal, then an ambiguous test selector matching both the
sidebar and title button. Canonical paths and a scoped locator resolved these;
neither attempt is counted as a reproduced product failure.

Independent review found a test readiness race and an unbounded held-request
wait. The test now waits for the saved title plus enabled editing and bounds the
request gate to five seconds. It also covers renamed search-hit text and failed
search readback after a successful save. No product fix was required by that
review. See [the review record](review-office-browser-fixes-v1.json).

Desktop/mobile screenshots were captured as local artifacts; the image tool
could not render them for visual inspection. Pixel-level review is not verified;
DOM dimensions, accessibility/focus and actual UI actions supply the claims above.
The owned embedded fixture was stopped and its temporary tab closed.

Raw logs and screenshots are local artifacts, indexed by the local evidence
manifest. This document preserves commands and results without private paths.
Real models, streaming, process/service restart recovery, Safari, cross-OS,
full-suite/build/release checks, CI and publication: **not run**. Prior chat,
upload and Word/Markdown evidence was reused, not re-executed. The local evidence report records the commit and original-checkout integration
when completed; Git records the actual checkpoint. Publication status remains
in the [release ledger](release-ledger.md).
