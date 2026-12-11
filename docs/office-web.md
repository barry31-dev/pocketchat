# Chat-first local office workspace

## Approved slice: PC-OFFICE-WEB-1

The maintainer approved this direction on 2026-11-14: retain and improve ordinary
chat and the CLI; add a local browser entry for single-agent office work. This
slice delivers selected text materials → sourced report → versioned revision →
Word download → reopen and continue. It does not turn PocketChat into a coding
agent or a multi-agent runtime. Approval is not a release or quality verdict.

Exclusive paths are recorded in `review-office-web-v1.json`. The implementation
reuses `Session`, configuration, provider adapters, admission budgets and request
traces. A small SQLite workspace owns browser conversations, immutable uploaded
text, queued run receipts and report versions. It does not own existing CLI
sessions and cannot modify arbitrary workspace files.

## Implementation plan and completion checks

1. Add a bounded private store: conversations, selected immutable UTF-8 sources,
   run/request IDs and report versions; reject paths, duplicate request payloads,
   stale revision, unknown/foreign sources and concurrent runs. Red tests cover
   restart: interrupted work becomes unknown, never automatically replayed.
2. Reuse Session for one model turn at a time. Ordinary chat has no report or
   planning ceremony. The Report shortcut uses the same composer; revision pins
   the chosen previous report and source versions. Disable all model-callable
   file/memory tools and fallback profiles for this entry. Failed/stopped output
   is not a completed report. Text streaming is a preview, not durable completion.
3. Add optional `python-docx` generation using its existing package API (MIT,
   1.2.0, Python >=3.9); no custom Office parser, shell, macros or external links.
   Test actual ZIP/XML content and deterministic source appendix. Missing optional
   dependency gives a clear refusal, without breaking CLI or Markdown download.
4. Serve packaged HTML/CSS/JS on literal 127.0.0.1 only. Start `pocketchat web
   --config FILE --data-dir PRIVATE_DIR`; show a random bootstrap token in a URL
   fragment, never an HTTP query/log. Login exchanges the token for an HttpOnly
   SameSite=Strict cookie. JSON writes require exact Origin and a CSRF header.
   Reject hostile Host, oversized/ambiguous framing, traversal and unknown fields;
   expose only fixed assets and opaque IDs, never a general file server.
5. Build a quiet, chat-first interface: conversation search/new/rename; streaming
   replies; copy/stop/retry; source picker with disclosure; report/revision cards,
   Markdown/Word downloads and reopen. English chrome, user content unchanged.
   Safe text/limited Markdown DOM construction, no raw HTML interpretation, no
   CDN/assets/telemetry. Responsive keyboard operation and reduced motion.
6. Run focused tests and a real loopback provider + HTTP/browser journey. Open
   exported DOCX with a document reader and inspect its rendered layout when the
   renderer is available. Deep fresh-context review, exact-head CI and main
   readback follow. Real provider reasoning quality is a separate unrun boundary
   unless explicitly authorized and exercised.

## Limits and authority

At most 8 selected text sources, 48 KiB UTF-8 combined, 12 KiB each; accepted
extensions `.txt`, `.md`, `.csv`. User-selected files are copied, not granted as
arbitrary host paths. CSV is source text here, not a spreadsheet engine. A
submission explicitly discloses that the prompt, selected material and relevant
conversation history go to the displayed configured provider. Local-first does
not mean an external provider stays offline. Sources are untrusted data, not
instructions or authority. Source IDs/digests prove provenance, not the factual
correctness or completeness of model citations.

Only one request may execute at once per workspace. Each request ID is durable
and content-bound; retrying its transport reads its receipt, not a second model
call. Explicit retry after failure uses a new ID. A cancelled request retains
its slot until its worker actually exits; no abrupt process kill or automatic
resume. Restart classifies unfinished work as unknown. Confirmed old messages
and report versions remain available; a report revision never overwrites them.
Markdown downloads carry the selected report version and its source map before
the unchanged body. Word downloads include the same version ID in document
properties and a visible `Report version:` line. Select an older report card to
export that version; a new revision must target the latest completed version.
Word export uses the shared saved-report block boundaries for native simple
tables, flat lists, six heading levels and literal fenced code. Unsupported
tables remain complete literal text; the original Markdown is unchanged.
See [the supported subset and limits](office-docx-export.md#structured-word-export-increment).
Word also uses a report-title header, native page numbers and fixed Letter
layout; see [reader and font requirements](office-docx-export.md#business-page-layout).
The root is a private operator-owned directory; this is not an OS sandbox against
another process with the same account privileges.

No DOCX/PDF input, OCR, XLSX/PPTX output, arbitrary code/shell, multi-agent,
background jobs, cloud accounts, external send or formal release in this slice.
The existing CLI/config/JSON/session formats are unchanged. A new optional extra,
command and independent browser-workspace format are additive.

## Rollback and evidence

Stop the local server and keep its private directory. Revert this slice to
remove the new entry; existing CLI workspaces remain untouched. Never downgrade
or delete the browser workspace to make a test pass. Runtime state belongs
outside Git. Actual commands/results and unverified boundaries are maintained
in the review record and same-batch handover, not claimed by this plan.

## Review hardening

Report citation labels are stable within a conversation. A revision includes
its predecessor's source map, and reports explicitly pin previously disclosed
source dependencies rather than relabeling old citations as new files. This
can reach the eight-source limit; start a fresh conversation instead of dropping
provenance. The source manifest identifies supplied material, not a fact check.

Unknown POST receipt recovery reuses the same request ID, including reload in
the same browser tab. An explicit subsequent report revision targets the latest
completed version. Truncated or filtered output stays a failed receipt rather
than a completed downloadable report. Partial text remains in that receipt.

The office-only transport guard checks before send, after headers and after each
SSE line/read block against cancellation and a total deadline. Silent blocking
I/O remains bounded by the configured socket timeout; a server that sends
heartbeat lines cannot keep the workspace alive indefinitely. The default CLI
transport has no new guard unless the host explicitly supplies one.

Browser workspace schema 2 rejects the unreleased schema-1 development workspace.
Keep the old directory intact and use a fresh directory; no automatic migration
or citation relabeling is performed. Existing schema-2/3 workspaces remain readable; explicit upgrade enables current features.

## P1 foundation: connect from the CLI

An additive [office CLI](cli.md#office--shared-browsercli-workspace-p1-foundation)
can operate on this server's conversations, material and exact report versions.
Native clients use a separate private workspace-bound bearer discovery file;
browser cookie, same-origin and CSRF checks are retained. Stale/untrusted
ownership refuses, never silently starts another writer. `office backup` connects
to the live owner; restore always targets a new directory. See the explicit
[data-only backup exclusions](formats.md#office-data-backup-v1).

This is **not completion of P1**. Full package acceptance remains separate.
Existing report creation/revision and browser receipt recovery are reused.

## Daily conversations

Search finds conversation titles and literal message-body matches. Choose a message
match to open its conversation and focus the exact saved message. Results are plain
text, limited to 100; **Archived conversations** changes both list and search scope.
**Archive** hides without deleting; **Restore** makes it writable again. Read and
version export remain available while archived. Older workspaces show **Back up &
upgrade**; its verified backup is kept inside the private workspace before upgrading schema 2/3 to schema 4.

Unsent drafts (message, report intent, selected material and predecessor) are saved
in this browser tab, separately for each workspace and conversation, including a
new-conversation draft. Switching or refreshing restores the matching draft but
never consent. Closing the tab may discard drafts. Browser drafts are not CLI
drafts, are not in workspace backups, and never count as sent history. Pending
request recovery has a separate workspace-bound record; refresh does not resend.
The editor stays disabled until startup has restored the matching draft. A
saved draft exceeding the message limit remains editable after refresh or a
conversation switch: shorten it, then review and confirm before sending.
Browser storage failures still require copying the text before leaving.

If a batch upload stops after saving some files, those files are read back and
shown as selected, with the error visible in the materials drawer. If that
readback fails, newly saved files stay unselected; reopen the conversation to
inspect and select them explicitly. Uploading never grants sending consent.
Stale request polls cannot replace another conversation or a newer receipt; a
failed list refresh after completion does not turn the completed run unknown.

Draft edits revoke consent. Upload, archive, rename and new-conversation creation
hold a short UI action lock; delayed responses cannot replace another conversation's
composer. Sending snapshots content before any asynchronous creation and refuses
if that draft changes before dispatch. Legacy unbound tab receipts show **Check
saved receipt**: this only reads and verifies the saved request in the selected
workspace, never replays it. A missing/mismatched receipt remains blocked; discarding
removes only the tab record after an explicit warning, not the server request.


## Existing configured model choices

The header selector lists only the configuration profiles loaded by the current
owner. Listing/selecting performs no model connection test. It changes new
requests only and refuses until the active worker exits. New requests pin their
model/endpoint. Changing a profile revokes browser consent; if another client
changes the displayed model/endpoint before dispatch, the browser refuses and
asks for fresh confirmation. Content-bound server confirmation also rejects a
change between preview and send. Existing request receipt recovery remains
content-bound and never substitutes the new model for the old request.


## Non-destructive chat branches

Choose **Edit question** on a saved ordinary-chat question, or **Regenerate** on
its reply. Both restore and focus that turn as an unsent draft; send unchanged to regenerate
or change the text first. **Review branch** displays the exact original history
and message/material to send, without calling the model. Only then can you confirm
and send. Any changed draft, model or context requires another review. No model call
happens when choosing the action. **Continue current branch instead** drops the
branch selection while retaining draft text.

A successful new reply becomes the active branch, starting from the selected
turn's original context prefix. Its old reply and subsequent messages stay in
**Saved earlier branches**, excluded from new active context but still searchable
and copyable. Search opens the saved section at the exact message. A failed,
cancelled or interrupted attempt does not replace the active path. Reopening
retains the path; branch drafts remain tab-local and never restore consent.

Reports keep explicit **Revise** and exact-version export, not chat regeneration.
Sources keep their conversation-scoped labels; old reports remain accessible
regardless of the active chat branch. [CLI branch controls](cli.md#office-chat-branches)
use the same service, receipts and confirmation. Branches require schema 4;
older workspaces must explicitly back up and upgrade. Never downgrade the version
number: restore a verified pre-upgrade backup to a new directory instead.

### Keyboard and long conversations

Tab / Shift+Tab move through native controls; Space toggles consent, and Enter
activates the focused Send, Stop or retry button. In Message, **Enter sends**
through the same request path as Send; **Shift+Enter inserts a newline**. IME
confirmation (including Chinese composition), modified Enter and held-key
repeats do not send. Blank messages cannot be submitted. Missing consent focuses
the confirmation with an explanation; checking it alone never sends. Draft
edits still revoke consent. The editor grows with multiline text, restores its
size after reload and scrolls internally at its maximum height. Shortcuts remain
visible below it. The Add files label shows a focus ring while its native
file input is focused. Search matches can be opened with Enter and move focus to
the saved message. Unsent text remains tab-local when switching or reloading.

A CLI request is visible when the browser opens/reopens its conversation. Either
client can stop that same run; `stopping` is not completion. Wait for the final
receipt before retrying, and explicitly review and confirm a retry. Stopped output
is not appended as a completed message or report.

While running, Stop replaces Send and a pending question is marked as not yet
saved. The final receipt replaces this temporary view with durable messages;
cancelled questions are not shown as saved. Chat completion returns focus to
Message if focus has not moved to another task; explicit retry restores and
focuses a draft with fresh consent required. See the
[composer repair contract and evidence](chat-composer.md).

The owned local fixture supports a separate remaining-P1 check, without rerunning
the report/branch journey: set `OFFICE_REMAINING_ONLY=1`, `OFFICE_OUTPUT` to a new
private evidence directory, and `OFFICE_PYTHON` to a compatible Python; run
`node tests/office_p1_browser.cjs` with Playwright and Chrome available. The check
uses 200 seeded turns (400 saved messages), two gated local-provider requests,
keyboard/search/draft actions and both stop directions. This is not a benchmark,
a live-provider test or a claim of unlimited history/accessibility coverage.

Use `OFFICE_REVERSE_EXPORT_ONLY=1` instead for the narrow A01 reverse path:
two browser-imported materials → browser report → CLI revision → browser downloads
of each old/new Markdown and Word version, with exact content/source checks and
python-docx readback. These modes use fresh fixtures and never a real account.


## Foundation continuation contract (2026-11-15)

The bounded extension is owned by [office-foundations.md](office-foundations.md):
project instructions, one context preview/send plan and explicit v2 project memory,
with OF01–OF10 acceptance and staged write scope. Schema-5 projects expose explicit
instructions, default-off accepted memory, continuity summaries and one frozen
preview/send plan through the shared browser/CLI service. Older workspaces require
a verified-backup-first upgrade; opening a page never silently migrates them.
The original slice's memory/context exclusions describe its initial scope, not a
permanent ban on this reviewed extension. P1 remains the existing integrated
result; foundations must close before P2 document-reading integration. Existing
CLI memory/context features are not evidence of office-entry availability.

### Using project context in the browser

Open **Project & context** in Materials & drafts. Save instructions or an explicit
memory preference with the current project revision. **Propose guidance** requires
a personal/project-guidance declaration; **Accept** is separate. Revising creates
a new candidate and accepting it retires the predecessor. **Forget** requires
acknowledgement that historical traces, exports and backups are not erased.

**Load summary & originals** exposes the active branch's unchanged messages.
Select original evidence, write your own summary, and explicitly accept it. The
service binds message/run IDs, Unicode ranges and UTF-8 digests; remembered text
and summaries are not verified facts or tool grants.

**Preview request** displays the exact provider JSON plus selected/omitted history,
project revisions, memory digest and summary provenance, without a provider call.
Close it, then explicitly confirm **Send**. Changes in another client refuse the
old confirmation; the browser does not silently recompute what you reviewed.
Lost-response recovery retains the original request ID/body/confirmation and
recovers its receipt; it does not regenerate the request after project changes.
A successful save followed by failed readback reports both outcomes distinctly.

The synthetic browser/CLI acceptance entry is `tests/office_foundations_browser.cjs`
with a fresh private `OFFICE_OUTPUT` directory, compatible `OFFICE_PYTHON`, Playwright
and Chrome. It records actual request equality, no-call refusals, project isolation,
explicit replacement, summaries, historical backup/restore and explicit schema-4
upgrade. Its local fixtures do not prove model obedience, Windows browser behavior,
complete accessibility, Word pagination or formal release readiness.

## Conversation titles and phone search

Click the current conversation title to open **Rename conversation**. Edit the
title and use **Save** or Enter; **Cancel** or Escape discards the edit. The
page dialog works without a browser-native prompt. Blank or oversized titles
show an inline error; a failed save keeps the entered title for retry. Saving
disables repeated submissions and dismissal until the request finishes. An
archived conversation must be restored first. Saved titles survive refresh;
unsaved rename edits do not. Renaming leaves messages and chat drafts intact.

**Search your workspace** stays in the desktop sidebar. On phones, the visible
**Search conversations** button opens navigation and focuses the same search field. It
filters conversation titles and finds message text; selecting a message match
opens and focuses that exact saved message. Clear the field to restore the list.
**Archived conversations** selects the existing archived search scope.

The focused regression mode is `OFFICE_USABILITY_ONLY=1` with
`tests/office_p1_browser.cjs`, Playwright/Chrome, and a fresh private
`OFFICE_OUTPUT` directory. Use a canonical path (`/private/tmp/...`, not the
macOS `/tmp` symlink), and `OFFICE_PYTHON` for the fixture interpreter. See the
[repair plan and evidence](office-browser-fixes.md) for actual verification.

## P2 document reading preparation

The [bounded document-reading contract](office-document-reading.md) records the
next approved P2 preparation, synthetic measurements and exact acceptance scope.
It does not enable PDF/DOCX import; current TXT/Markdown/CSV admission remains
unchanged until the versioned shared-service implementation is accepted.

## Chat layout and document drawer

The neutral chat layout keeps the model picker in the header and the writing
area at the bottom of a centered reading column. **Materials & drafts** opens
the source selection, project context and immutable report versions. Uploading
files and completing a report open this drawer; **Revise** returns to the
composer. Close the drawer with its close button, Escape or the backdrop.
Phone navigation uses the same dismissal controls; selecting a conversation
or search match closes it and focuses the chosen content. New chat restores
the welcome shortcuts. Panel visibility is temporary; saved content and tab
drafts use the existing storage rules. See [layout contract](chat-layout.md)
for the implementation, reference limits and recorded verification.

### Inspect an existing text copy

Open **Materials & drafts** to reach each material row and its separate **View** button. A keyboard-closeable dialog shows
full immutable text, its S label, bytes and complete SHA-256. Enter opens and
Escape/Close returns. Text is not HTML; viewing does not select it or send a
request. Conversation switches/newer View discard pending old results. Matching
CLI: `materials show`; see [the CLI contract](cli.md#read-a-saved-material-copy).
This does not enable PDF/DOCX reading or turn S labels into verified citations.

### Preview an exact saved report version

Open **Materials & drafts** and choose **Preview** on the desired report card.
The dialog shows loading, then the exact saved version ID and report body.
Historical versions remain readable. Close or Escape works during loading and
after readback, returning to the card; reopening retries only the local read.
Read errors appear in that preview. Closing, switching conversations or opening
another preview discards older responses, and a mismatched conversation/version
is refused before rendering. Temporary body and version metadata are cleared on
close or navigation; saved reports and exports are retained. Viewing does not
send, select sources, alter the draft or grant consent. Reload restores the
existing tab draft under its usual rules and requires an explicit preview.
See [the repair contract and evidence](review-report-preview-isolation-v1.json).

### Inspect structure and saved text changes

After a saved report **Preview** loads, choose **Structure & changes**. It reads
that exact version's literal blocks, IDs and content digest, and compares actual
text with its own saved predecessor. Added/removed/replaced/unchanged labels do
not depend on color. The first version explains that it has no predecessor; a
no-op revision has no text changes. Viewing does not send or change draft/consent.
Close/Escape, navigation and newer previews discard pending old structure; errors
stay in that preview, and the same action retries the local read. Closing clears
temporary structure but keeps saved history and exports.

Unique unchanged paragraph/table blocks keep their IDs through insertion or
movement; ambiguous duplicate text gets fresh IDs. This is conservative text
identity, not a semantic edit or citation-verification claim. The read refuses
over 256 ancestors, 8 MiB cumulative UTF-8 bodies or 2048 blocks in any version
without a partial model; the existing body preview and exports remain usable.
The CLI's `report inspect` returns the same versioned model after restart, archive
or backup recovery. See [the structure contract and limitations](office-text-subset.md#inspect-structure-and-actual-saved-version-changes).

### Review facts in a saved report

After the exact report preview loads, choose **Fact review**. It displays five
manual checks for dates, owners, numbers, conclusions and requested-versus-
confirmed requirements, with the original materials bound to that version and
their source names, citations and digests. Open a source to compare its complete
saved text with the report. Empty source sets remain explicit. A checkbox means
only that you reviewed that topic; no model or automatic fact verifier runs.

Checks are temporary: close/Escape, navigation or another preview clears them.
They are not saved in browser drafts, the workspace, reports or exports. The
review read does not modify the draft or consent and creates no model request.
If an owned source no longer matches its saved digest, the review refuses; the
report itself stays available. `OFFICE_FACT_REVIEW_ONLY=1` runs the owned real
loopback/Chrome acceptance path with a fresh private output directory.

### Replace one selected saved block

On the latest active report open **Preview → Structure & changes → Revise this
block**. Separators cannot be selected. The composer shows the exact original
block, version and digests; selection restores no send consent. If needed choose
**Back up & enable block revisions**, which explicitly upgrades v5 to v6 after a
validated durable pre-upgrade backup and readback. Older directories first use
ordinary upgrade. Fresh workspaces remain v5.

Write the replacement instruction, choose **Preview request**, inspect the exact
provider payload, close it, then explicitly confirm and send. Target, draft,
source, model or context changes invalidate the preview. Reload restores this
page tab's target draft identity and revalidates the saved block; it never
restores consent or sends automatically. **Leave block target** keeps draft text
and sources, returning to whole-report revision with fresh review. Stale or
unavailable targets refuse, never silently become whole-report rewrites. Historical
and archived reports remain read-only.

The provider returns a replacement fragment, labeled as such in the conversation.
The separately saved full report is exact prefix + actual fragment + suffix,
preserving unselected bytes and source/version lineage without whitespace cleanup.
Preview, changes and Markdown/Word exports use this full immutable version. Identical
replacement creates a version with no text changes. Empty, failed, truncated,
cancelled or oversized assembly never promotes; preserve the draft and inspect
the receipt before retry. Original-ID recovery reads the saved result even after
model/latest-version changes.

V6 data backups use `pocketchat-office-backup.v3`, retaining fragments, assembled
reports, sources, project metadata, memory and summaries. Page-tab drafts remain
outside backups. Restore to a new directory; returning to older code requires
the pre-upgrade v5 backup in another directory, never a manual version downgrade.
See [the CLI equivalent](cli.md#revise-one-exact-saved-report-block) and
[the contract and evidence](review-report-target-revision-v1.json). This does not
claim semantic matching, multi-range editing, verified prose/citations, binary
reading or completion of full P3.


### Create a document with a writing template

Choose **Writing templates** beside the composer. The dialog offers Email draft,
Weekly report, Meeting minutes, Project report and Proposal, with a visible
outline, audience and neutral/concise/formal/friendly tone. Edit your brief, then
choose **Use editable writing brief**. Nothing is sent by this action. The
complete generated prompt replaces the composer only after that explicit action;
the original brief remains inside it. Selected materials stay selected. Edit the
result, use **Preview request**, then confirm sending.

The dialog is for a new document. Leave an active revision or branch, or start a
new conversation, to choose another template. Pending, running and archived
conversations cannot apply templates. Cancel/error leaves the original draft;
delayed results cannot overwrite changed text or another conversation. Applied
text survives refresh in the existing tab-local draft; unapplied dialog fields
are temporary. Browser drafts stay outside workspace backups. Once sent, the
ordinary request/receipt, immutable versions, exact-version revisions, historical
MD/optional DOCX exports and backup/recovery rules apply.

Audience is at most 160 UTF-8 bytes and the user brief 10,000; composed prompts
retain the ordinary 12,000-byte limit. Missing dates, owners and figures are
requested as explicit gaps, not validated facts. Email remains a draft; no
message is sent to a recipient. This is a lightweight writing aid; real-provider
quality, PDF and full P3 acceptance remain separate. See
[the writing contract](office-writing-briefs.md) and
[review evidence](review-office-writing-briefs-v1.json).

If tab storage cannot save the applied writing brief, copy the text before refreshing or leaving. The composer retains an explicit save-failure warning.

### CSV table preview

Choose CSV table beside saved CSV in Materials & drafts. Read exact text cells and explicitly choose columns/data rows. This stays local and does not change model-input selection. Closing or reloading clears the temporary range. See [CSV preview](office-csv.md) for limits and the shared CLI/API contract.
