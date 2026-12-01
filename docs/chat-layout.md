# Chat-first browser layout — 2026-12-01

## Slice contract / 切片契约

Goal: adapt the existing office browser to the user's requested ChatGPT-style
chat layout: a quiet gray conversation sidebar, centered reading column, model
picker, rounded composer, and an explicitly opened materials/report panel.
Preserve the repaired page-native rename dialog and phone search journey.

目标：采用用户指定的聊天布局；手机提供可见搜索入口，资料／报告通过明确入口打开；
已有聊天、预览授权、版本修订、下载、草稿隔离和恢复仍可完成。

Exclusions: no provider/API/schema changes, cloud accounts, branding imitation,
new tools, proxy mutation or automatic retries. “Unlimited retries” names the
user's existing route, not a change to PocketChat's single-attempt office policy.
No access to Apple Notes, including indirect sources or delegated access.

Exclusive write scope: `pocketchat/office_static/{index.html,style.css,app.js}`,
existing `tests/office*_browser.cjs` runners, this contract, its review record,
`docs/office-web{,.zh-CN}.md`, and `CHANGELOG.md`. Private model configuration
and synthetic evidence stay outside the repository. No shared queue changes.

Done when: desktop and 320/390px phone navigation/search, rename, model choice,
material selection, report revision/download, keyboard dismissal/focus, reload
and no horizontal overflow are exercised through visible controls. Existing
state/consent regressions pass. Real model acceptance uses the user-designated
existing route only after its endpoint and exact model are established; a
configuration boundary is recorded separately from UI acceptance.

Evidence: this document and `docs/review-chat-layout-v1.json`; private screenshots,
runner outputs and any synthetic real-provider traces are retained locally.
Budget: one UI slice, at most three review rounds, one bounded real-provider
acceptance sequence (chat/report/revision and recovery where supported). Stop
provider work if the named route cannot be established without crossing the
reported configuration boundary. Continue independent UI work.
Rollback: revert the UI/test/documentation commit. No stored data migration;
conversation titles, materials, report versions and drafts retain their formats.

## Reference decisions / 参考取舍

Use the versioned [two-line synthesis](chatgpt-claude-reference.zh-CN.md):
M03 adopts explicit input/context/consent boundaries from R-G-CTX/R-G-STORE and
R-C-CTX/R-C-RESTORE; M06 retains actual-result evidence from R-G-FLOW and
R-C-FLOW; M07 distinguishes configured identity from proven execution using
R-G-RUN and R-CD-ID. D-C-ART supports a separate document result surface.
Adapt these to reachable panels and stable focus without copying private code.
The studied Codex/Claude desktop and CLI artifacts do not prove the consumer
ChatGPT web layout. The visual arrangement is this project's interpretation of
the user's explicit reference; no pixel-identical claim or live reference audit.

## Implementation plan / 实施顺序

1. Add and run a failing browser layout journey in the existing fixture runner.
2. Replace the three-column green office presentation with a restrained neutral
   chat shell; use native dialogs for the phone navigation and document drawer.
3. Wire visible search/material actions, focus restoration, breakpoint changes,
   draft-safe navigation, selected material/report counts and reusable welcome.
4. Adapt existing browser journeys to the new visible panel entry, then run
   relevant UI, state and office regressions; inspect actual browser layouts.
5. Test the named existing 6.1 route with synthetic text when configuration is
   available; record request identity, actual result and unverified dimensions.
6. Fresh-context review, evidence/documentation update and local checkpoint.

## Acceptance and evidence / 验收证据

Implementation completed; the execution record below scopes verification.
Source type and verification status are separate:
current code/tests (C), local run (V), reference findings (R), project
interpretation. The plan itself does not imply a test pass, model quality, integration or release. Publication status remains owned by [release ledger](release-ledger.md).

## Execution record / 执行记录

Source type **V**, status **verified**, scoped to macOS 27.0 arm64,
Python 3.12.16, Node 22.23.4 and Chrome 158.0.8127.88:

| Check / actual command | Result / exit |
|---|---|
| `OFFICE_LAYOUT_ONLY=1 node tests/office_p1_browser.cjs` before implementation | Expected failure: materials initially visible, exit 1 |
| Same layout journey after implementation | Passed at 320/390/650/768/900/1440px, exit 0 |
| `OFFICE_USABILITY_ONLY=1 node tests/office_p1_browser.cjs` | Rename/native-prompt refusal and mobile search passed, exit 0 |
| `OFFICE_REVERSE_EXPORT_ONLY=1 node tests/office_p1_browser.cjs` | Two materials, old/new MD/DOCX downloads and body/source readback passed, exit 0 |
| `node tests/office_p1_browser.cjs` | CLI/browser versions, model change/consent, branches, draft/reload, backup/restore passed, exit 0 |
| `node tests/office_foundations_browser.cjs` | Project context, memory/summary controls, stale consent and exact actual fixture payload passed, exit 0 |
| `node tests/office_browser.cjs` | Chat, lost-confirmation recovery, upload/report/revision/download, reload and phone bounds passed, exit 0 |
| `OFFICE_RACE_ONLY=1 node tests/office_p1_browser.cjs` | 18 state/consent cases passed, exit 0 |
| `python3 -m unittest discover -s tests -p 'test_office_web.py' -v` | 7 HTTP cases passed, exit 0 |
| `node --check` on changed JS runners/app; `git diff --check` | Passed, exit 0 |

Browser runners use the existing owned loopback fixture and a fresh private
`OFFICE_OUTPUT`; `OFFICE_PYTHON` selects the interpreter above. These fixture
runs do not prove real provider quality. No page errors occurred.

Fresh-context review found three defects: short-screen branch composer clipping,
an unnamed initial phone documents button, and report errors hidden behind the
modal. Dedicated `OFFICE_LAYOUT_REVIEW_ONLY=1` cases first failed all three
(exit 1), then passed after scroll containment, a markup label and drawer-local
alerts (exit 0). Delta review then found that a long drawer could scroll its
alert offscreen. An eight-source phone regression failed, then passed after
scrolling error feedback into view (exit 0). The first test-harness attempt had a context-creation mistake;
it is retained as a harness failure, not the valid red-test evidence.

Source type **V**, status **verified**, actual embedded browser: opened the
materials drawer, dismissed it, searched at 390px, focused the exact saved
message, renamed without a native prompt, and read back the saved title after
refresh. No console errors or horizontal overflow. Screenshots were captured,
but image display returned `Unsupported Image`; pixel-level inspection remains
**unverified**. DOM/interaction verification is distinct from visual inspection.

### Existing real route / 已有真实路由

The user authorized their existing locally configured 6.1 route. Read-only
configuration lookup established the exact loopback endpoint and requested model
`gpt-6.1-sol`; the endpoint's model listing agreed. No proxy/global configuration
was changed and no credential was copied into the repository. A bounded chat
compatibility call succeeded; the office adapter then used the same endpoint.

Source type **V**, status **verified**, limited to this synthetic English task:
real chat correctly retained 12 follow-ups and two remaining blockers; report
and revision preserved the supplied facts and identified absent budget/due date.
Both downloaded DOCX versions were parsed back with body and source appendix
intact; both Markdown versions were read back. Four completed office traces
(chat, report, revision, edited retry) reported `gpt-6.1-sol`, one model request
per trace and usage fields. A separate stop left no saved successful message or
artifact; explicit retry reset consent and completed after confirmation.
Two running browser polls observed 202 then 339 content characters before
completion. This verifies incremental preview for that reply, not every request.
Model identity is provider-reported, not independently attested; cost is unknown.

The first real sequence ended at a Stop-wait timeout after the three successful
requests, with no additional run admitted. Reopening a changed fragment in the
same page had not reloaded authentication. The recovery-only check explicitly
reloaded the fresh launch link and then verified an idle service restart, exact
message/version readback, retained draft and reset consent without a new model
call. Stop/retry was tested separately without replaying the completed reports.
These script failures and successful continuations remain separate evidence.

Source type **V**, status **not run**: abrupt crash during a real request,
Safari/other OS execution, broad multilingual/model-quality evaluation, rendered
Word pagination, full Python suite, packaging and remote CI. The UI change has
no API, schema or provider implementation delta. Integration and publication
are separate from these checks and remain recorded by their own process.
