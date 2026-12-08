# Five writing briefs

Date: 2026-12-04. Base: 8c5bdcc703f0b5e190ae6ce985495a96c2709ba8.

## Slice contract and design

Goal: create an email draft, weekly report, meeting minutes, project report or
proposal from admitted text material, with an explicit audience and tone, then
reuse exact-version revision, recovery and Markdown/optional Word delivery.

Not doing: sending email, enforcing prose quality, accepting binary inputs, PDF
export, custom templates, new durable fields or formats, provider changes or
background work. This increment contributes to A10; it does not close full P3.

Exclusive write scope: `pocketchat/office_writing.py`, `pocketchat/office_service.py`,
`pocketchat/office_cli.py`, `pocketchat/office_static/app.js`,
`pocketchat/office_static/index.html`, `pocketchat/office_static/style.css`,
`tests/test_office_writing.py`, `tests/office_p1_browser.cjs`, this document,
`docs/review-office-writing-briefs-v1.json`, both CLI manuals, both office web
manuals and `CHANGELOG.md`. No shared queue or publication ledger changes.

Done when: all five choices have distinct visible outlines; CLI and browser use
one bounded composer; users see and may edit the complete generated prompt
before any provider request; unknown choices, invalid text and overflow refuse
without sending or changing a draft. Browser composition cannot replace a
revision, archived/pending/branched draft, changed input or another conversation.
The composed prompt survives refresh in existing tab-local drafts. Representative
owned fixtures cover each first draft and two exact-version revisions, source
inheritance, historical export, failure/cancellation, replay and reopening.
New-directory backup restoration and optional DOCX output retain original
identities. Existing raw report and request schemas remain unchanged.

Evidence location: matching tests and the review record; private raw RED/GREEN,
browser artifacts and command receipts outside the product tree.

Budget / stop: one complete writing-brief loop. Observe RED, implement the shared
composer and clients, verify the changed surface, request independent review,
and checkpoint the candidate. Record unavailable provider/Word/cross-platform
checks as not run. Do not repeat already verified surrounding checks.

Rollback: ordinary source revert. The only saved writing object is ordinary
editable prompt text; historical reports and receipts need no migration.

Reference decision: adapt ChatGPT R-G-CTX/R-G-STORE/R-G-FLOW and Claude Code
R-C-CTX/R-C-RESTORE/R-C-FLOW in the versioned synthesis (M01/M03/M04). Frozen
requests, recorded outcomes and version lineage support this reuse. M08 remains
an explicit gap: neither research line proves template quality, factual
correctness, source support or Office rendering. No new research target run.

Three approaches were considered. A client-only prompt catalog would duplicate
logic. New persistent template fields would widen request/backup schemas without
improving this bounded outcome. A shared deterministic prompt composer is chosen:
GET `/api/writing-briefs` exposes five outlines and four tones; POST to that path
accepts exactly `template`, `audience`, `tone`, `brief` and returns editable
`prompt` text. These authenticated local operations create no run or conversation.
Only the existing explicit report send operation can contact the provider.

Outlines are fixed. Tone is neutral, concise, formal or friendly. Audience is
nonempty UTF-8 text up to 160 bytes, brief up to 10,000 bytes, and the completed
prompt must satisfy the existing 12,000-byte request limit. Missing dates,
owners, conclusions and quantities must be marked as missing rather than
invented. Citations must use admitted labels; email is a draft only. These are
model instructions, not deterministic validation of the returned prose.

The [S1 fidelity follow-up](office-writing-acceptance.md#s1-writing-fidelity-follow-up-2026-12-04)
makes two instructions explicit: translate source headings, labels and descriptions
into the requested output language, and distinguish desired requirements from
confirmed capabilities or achieved results, including in recommendations and
comparison tables. Proper names, identifiers and exact quotations may remain
unchanged. Bilingual labels require a bilingual request. These instructions do
not verify the output: review draft claims and missing information against the
supplied material before using or sharing a document. Earlier saved prompts and
versions retain their original text.

The CLI adds `report templates` and create-only `--template`, `--audience` and
`--tone`. Existing free-form creation and revisions retain their request shape.
The browser opens a separate writing dialog, copies the current brief for editing,
and applies its composed text only after an explicit button press. Returning
from the dialog preserves selected material. The generated prompt is editable
and saved by the existing tab-local draft mechanism; unapplied dialog fields are
temporary. Composition never grants provider consent.
If browser storage refuses a save, the composed text stays in the editor with
an explicit copy-before-refresh warning; a success notice cannot hide that gap.

## Implementation plan

1. Add service and process tests for the five outlines, audience/tone, limits,
   no provider calls and exact generated prompt. Run before implementation.
2. Add a small pure composer, authenticated routing and CLI adapters. Reuse
   `text_value` and the existing preview/hash-confirm flow. Run focused tests.
3. Add accessible dialog controls and real-handler tests before UI changes.
   Bind async application to the captured conversation and draft; disable
   application in revisions, branches, archive and pending states. Test refresh
   and stale responses; run an actual browser against an owned local provider.
4. Exercise all five first drafts/two revisions, old-version MD and optional
   DOCX exports, refusal/failure/cancellation/replay/restart/backup restoration.
   Run matching office, CLI and document guards, scoped lint and diff checks.
5. Update paired manuals and review evidence, obtain independent fresh-context
   review of the changed scope, and commit with published identity. Integration
   and external permission outcomes remain separate from implementation.
