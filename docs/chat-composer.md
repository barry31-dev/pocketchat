# Chat composer interaction repair — 2026-12-01

## Slice contract / 切片契约

Goal: complete the user's requested ChatGPT-style typing and sending loop in
the existing chat-first browser: Enter sends, Shift+Enter inserts a newline,
IME confirmation does not send or cancel committed input, and the composer shows usable idle, submitting,
running, stopping and recovered states. Preserve the current neutral sidebar,
centered conversation, model picker and explicit document drawer.

Exclusions: no provider, API, schema, credentials, automatic retry, persisted
consent, new product capability or data migration. No Apple Notes access,
directly, indirectly or through another agent.

Exclusive write scope: `pocketchat/office_static/{app.js,index.html,style.css}`,
`tests/office_p1_browser.cjs`, readiness assertions in
`tests/office_foundations_browser.cjs`, this contract, its review record,
`docs/office-web{,.zh-CN}.md` and `CHANGELOG.md`. No shared queue edits.

Completion check: real browser keyboard journeys cover ordinary Enter,
Shift+Enter, paste, Chinese IME/composition and legacy keyCode 229, held Enter,
blank input, missing consent, repeated submission, stop/retry, draft/reload,
focus recovery, bounded textarea growth and 320/390/1440px layout. Existing
state/consent tests, office HTTP tests and matching browser journeys still pass.

Evidence: this document and `docs/review-chat-composer-v1.json`; synthetic
fixture outputs and screenshots remain in a private local evidence directory.
Budget: one composer slice and at most three review rounds. Rollback: revert
the UI/test/documentation commit; stored conversations and receipts are intact.
Implementation, user acceptance, integration and publication remain separate.

## Design and reference decisions / 设计与参考取舍

The visible page and current code reproduce the problem: Message is a native
textarea without a keydown handler, so Enter inserts a newline. The previous
manual describes exactly that behavior. Add a guarded handler that calls the
same native form submission path as the visible Send button. Do not implement
a second dispatch path. Keep per-request consent; an attempted send without it
focuses and highlights the existing confirmation instead of silently doing
nothing. Do not submit when confirmation is merely checked.

Alternatives considered: only bind Enter (small but leaves IME/repeat and state
feedback defects); rewrite the whole chat shell (unnecessary after chat-layout);
repair the composer and its visible states (chosen, bounded and testable).

Use both lines of the [versioned synthesis](chatgpt-claude-reference.zh-CN.md):
adapt M02 / R-G-RUN and R-C-CTX cancellation/terminal-state separation to the
Send/Stop state; retain M01/M05 request snapshots and final consent boundaries;
retain M03 / R-G-STORE and R-C-RESTORE draft/receipt recovery without replay.
Neither studied Codex host nor Claude CLI artifact establishes consumer web
keyboard shortcuts, IME behavior or pixel layout: these are explicit evidence
gaps. The familiar chat interaction is a project design responding to the
user's request, not a claim about current competitor implementation or copied
proprietary code.

System fonts, restrained neutral surfaces, visible keyboard focus and reduced
motion follow the existing UI. A one-line editor grows with multiline text,
then scrolls internally. Send is unavailable for whitespace-only input; Stop
occupies the same action position while running. An accepted pending turn is
visibly unsaved until a terminal receipt reloads the durable conversation.
Failure/retry restores the draft and requires fresh consent. No new storage.

## Implementation plan / 实施计划

1. Extend the owned fixture browser runner with a composer-only journey and
   observe failures before changing production code.
2. Bind keyboard/composition handling to native form submission; guard blank
   input, duplicate sends and existing consent/receipt state.
3. Add bounded editor sizing, shortcut help, consent guidance, pending turn,
   stable Send/Stop placement and keyboard focus recovery.
4. Run the new journey plus existing state, layout, foundations, browser and
   HTTP checks at their matching layers. Inspect rendered local screenshots.
5. Obtain fresh-context technical review, resolve findings, record actual
   evidence and checkpoint the complete change with the published identity.

## Execution evidence / 执行证据

Source type C / current code and V / local run; verification is recorded
separately below when executed. Real-provider quality, Safari/other operating
systems, remote CI, integration and publication are not implied by fixture
results.

Source type **V**, status **verified**, scoped to macOS arm64, Python 3.12.16,
Node 22.23.4 and Chrome 158.0.8127.88, owned loopback fixture only:

| Actual check | Result / exit |
|---|---|
| OFFICE_COMPOSER_ONLY=1 node tests/office_p1_browser.cjs before implementation | All seven journeys failed for the recorded missing behaviors, exit 1 |
| Same composer journey after implementation | Seven passed; 320/390/1440px, no page errors, exit 0 |
| Composer journey after review corrections | Eight passed, including rejected-request focus, uncancelled composition/229 events and Stop-before-release ordering; exit 0 |
| OFFICE_RACE_ONLY=1 node tests/office_p1_browser.cjs | 18 state/consent cases passed, exit 0 |
| node tests/office_p1_browser.cjs | Cross-client reports/versions, exact receipt recovery, isolated drafts, archive, branches and backup/restore passed, exit 0 |
| node tests/office_foundations_browser.cjs | Project context, stale consent, recovery and exact actual fixture payload passed, exit 0 |
| node tests/office_browser.cjs | Lost response recovery, chat, upload, report/revision, DOCX download, reload and mobile bounds passed, exit 0 |
| OFFICE_LAYOUT_ONLY=1 node tests/office_p1_browser.cjs | Navigation/search, drawer focus, breakpoint cleanup and overflow at six widths passed, exit 0 |
| OFFICE_LAYOUT_REVIEW_ONLY=1 node tests/office_p1_browser.cjs | Short-screen branch controls and drawer error visibility passed, exit 0 |
| python3 -m unittest discover -s tests -p test_office_web.py -v | Seven HTTP/package/authentication cases passed, exit 0 |
| node --check for the changed app and both browser runners; git diff --check | Passed, exit 0 |

Browser runners use the bundled Python above via OFFICE_PYTHON, the existing
Playwright installation and a fresh private canonical OFFICE_OUTPUT. The
initial /tmp harness launch was refused because it is a symlink on macOS;
that exit 1 is an environment/harness failure, not the valid red evidence.
The valid red and green runs use a canonical private temporary directory.
The base browser runner is attached to its own examples/office-demo.py server;
all fixture processes shut down after their checks.

Readiness assertions now wait for an editable Message instead of an enabled
Send: empty drafts deliberately disable Send. Existing negative busy/consent
assertions remain. No provider or stored-data contract changed.

Screenshots of the synthetic desktop, phone and running states were captured.
Image display returned Unsupported Image, so pixel-level inspection is
**unverified**; executed DOM bounds and interaction checks are separate evidence.
Real-provider quality, native OS Chinese IME execution, Safari/other OS, full
Python suite, packaging, remote CI, integration and publication are **not run**
for this UI repair. Synthetic composition events verify the browser guards,
not every operating-system input method.

Fresh-context review identified three P2 findings: rejected-request focus loss,
the Stop test releasing its provider before stop acknowledgement, and an IME
test that did not check whether confirmation was cancelled. The rejection
regression failed before the focus fix, then passed for preview and confirmed
dispatch rejection. The stronger IME test exposed an actual Chromium issue:
composition handler properties were unsupported, so an assigned property did
not observe the event. A local browser probe verified the flag stayed false;
native addEventListener registration fixed it. A fill-during-composition
hypothesis was not established by that probe and is not recorded as the cause.
The final synthetic test checks uncancelled composition and legacy 229 events,
committed draft text, one subsequent ordinary Enter send, and no automatic retry.

The live user URL initially served the previous commit from a separate clean
worktree at the same base. Live delivery uses a fast-forward of the reviewed
local commit into that runtime checkout; assets are read on each request, so no
workspace-data migration, provider reconfiguration or service restart is needed.
Live asset hashes and rendered controls are verified separately after delivery.
