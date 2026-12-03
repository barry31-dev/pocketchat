# P3 text authoring subset

Date: 2026-12-02. Baseline: d979b2a5e86c1cd3a840f55715b7a6f8a18360ef.
This contract records the next bounded product result after the DOCX production
boundary decision rejected both unchanged parser candidates. It narrows the
existing text-material route; it does not enable PDF or DOCX input.

## Slice contract

Goal: provide a reviewable text-only report loop using the existing CLI and local
browser workspace: select bounded TXT, Markdown or CSV material, create a sourced
draft, revise an exact completed version, and export the selected version as
Markdown. Optional DOCX output may remain available through the existing
dependency boundary, but it is not required to accept binary input or to close
this slice.

Not doing: PDF/DOCX input, OCR, XLSX, arbitrary file access, cloud extraction,
automatic sending, email delivery, new provider or model-selection behavior,
semantic fact checking, layout fidelity, PDF export, background work, or a new
storage format. Full P3 A10-A12 and P2 A07-A09 remain larger outcomes.

Exclusive write scope for implementation: the existing office report/revision
service and its matching tests, the CLI/browser adapters that expose this
bounded route, this contract, and its review record. Do not rewrite Session,
change the existing CLI/session formats, enable binary parsing, or edit the
shared slice queue merely to claim the task.

Done when all of the following are demonstrated in owned fixtures on both
entry points where the current route applies:

1. Up to eight .txt, .md or .csv sources are copied into the private workspace,
   bounded by the existing per-file and combined UTF-8 limits, and each selected
   source keeps its ID, digest and conversation-scoped label.
2. A completed report records the exact source map, request ID, provider/model
   observation and report version. A failed, stopped, cancelled or unknown
   attempt never becomes a completed report or downloadable version.
3. A revision targets one exact completed predecessor and produces a new
   immutable version. The predecessor, source map, selected material and
   unchanged sections remain available; a stale predecessor, changed source,
   changed configuration or foreign conversation refuses without a new request.
4. Markdown export is byte-stable for the same version and includes the report's
   source/version identity. Reopening the workspace returns the same versions
   and source map. If the optional DOCX exporter is installed, its output is
   checked for the same version identity; if it is unavailable, Markdown remains
   usable and the DOCX action reports a named refusal.
5. The CLI and browser show the distinction between draft preview, completed
   version, failed/unknown receipt and export readback. No real-provider quality
   claim is made from a fake or loopback provider.

## Reference decisions and limits

Word output's later [structured export increment](office-docx-export.md#structured-word-export-increment)
uses the saved-report segmentation for a limited native table/list/heading/code
subset. It preserves raw bodies, source/version metadata and the existing
optional dependency. Its client, structure and rendering evidence is recorded
in [its own review](review-docx-report-structure-v1.json), separately from full
A11, PDF and targeted revision.

Use the versioned synthesis' two lines together. ChatGPT R-G-CTX/R-G-STORE and
R-G-FLOW support frozen input, durable receipts, historical identity and separate
completion layers. Claude R-C-CTX/R-C-RESTORE and R-C-FLOW support explicit
selection, recovery from recorded outcomes and file/version lineage. These are
static or bounded reference findings, not proof of PocketChat output quality,
provider behavior or arbitrary document parsing. M08 remains the format and
citation evidence gap; this slice proves its own source map and version binding.

The current office contract remains the authority for the existing local
workspace, authentication, CSRF, request, backup and ownership boundaries.
This slice reuses its limits: at most eight selected text sources, 12 KiB per
source and 48 KiB combined UTF-8. Sources are untrusted user data and never
become instructions or tool grants.

## Verification and recovery

Write a failing focused test for each new or corrected observable behavior,
then implement the smallest change. Run the matching office service/store,
CLI and browser checks once for the changed scope, plus git diff --check.
Record the interpreter, Node/Chrome fixture when used, exact commands, actual
outputs and exit codes. Full product suite, package build, real-provider quality,
other operating systems, rendered pagination and formal release remain separate
checks unless this slice changes them.

If a request, export or readback is interrupted, preserve the original receipt
and leave the version unpromoted; reopening must inspect the recorded outcome
before any explicit retry. If a revision or export fails, retain the predecessor
and its source map. Rollback is an ordinary revert of the implementation and
contract files; private workspace data is preserved and is not downgraded in
place.

This contract is the text-subset acceptance boundary. Implementation and bounded
verification are recorded in [the delivery review](review-p3-text-delivery-v1.json);
integration and formal publication are separate. It does not complete P2 or full P3.

## First implementation increment: Markdown export identity

Goal: make an exact completed report's Markdown download carry its immutable
version ID and the conversation-scoped source map already stored with that
version. The shared office service remains the single byte producer for the
CLI and browser download paths.

Not doing: changing report persistence, request/provider behavior, report text,
source admission, DOCX rendering, or the CLI/browser interaction flow. This
increment does not close the full text-subset outcome.

Done when: a service-boundary test proves the export contains the selected
version ID plus each selected source's citation label, source ID, name and
digest; the report body remains intact; and reopening the same workspace yields
byte-identical Markdown for that exact version. The CLI and browser continue to
consume the same shared endpoint.

Evidence location: `tests/test_office_service.py`, the implementation review
record, and the command results recorded with that review.

Budget / stop: one focused implementation checkpoint in the current hourly
round; stop after the matching office service test, applicable CLI/browser
checks, documentation guard and diff check, or record the remaining checks as
not run. Do not expand into the remaining report lifecycle.

Rollback: revert only the Markdown formatter, its test, the paired CLI manual
updates and this increment's review record; stored reports and workspace data
are unchanged.

Reference decision: adapt the ChatGPT frozen-input and durable-lineage findings
and the Claude explicit-selection and file/version-lineage findings as visible
export metadata. Reject any claim that metadata proves citation correctness or
provider output quality; those references do not establish either. This adds no
storage format and preserves the contract's TXT/Markdown/CSV-only source boundary.

## Implementation checkpoint: reject stale report predecessors

Goal: require a report revision to name the latest completed version, so an older
version cannot silently become the parent of a new result after a newer version
exists. Historical versions remain viewable and exportable.

Not doing: changing report generation, source admission, provider behavior,
version storage, existing file formats, the browser/CLI layout, or the full P3
acceptance set.

Exclusive write scope: pocketchat/office.py, tests/test_office_service.py, this
contract section, and docs/review-p3-stale-revision-v1.json.

Done when the shared local HTTP preview and run routes both return a named 409
refusal for a stale predecessor before creating a run or calling the provider;
the latest predecessor still works, the old version remains viewable/exportable,
and the regression test proves the version list and provider-call count stay
unchanged after refusal. CLI and browser use these shared routes.

References: ChatGPT R-G-CTX/R-G-STORE/R-G-FLOW and Claude R-C-CTX/R-C-RESTORE/
R-C-FLOW inform explicit lineage and recorded outcomes. These references do not
prove PocketChat's stale-version rule; the local regression is the evidence.

Budget and stop: one focused implementation checkpoint, one code/test review,
and the relevant office-service test. Do not broaden into other P3 requirements
in this checkpoint. Rollback: revert the guard, test and this checkpoint record;
no workspace migration or user-data rewrite is involved.

Evidence: docs/review-p3-stale-revision-v1.json and the exact local test output.

## Delivery checkpoint: exact-version Markdown and Word

The [delivery contract and evidence](review-p3-text-delivery-v1.json) combines
the existing reviewed increments and adds saved-version identity to optional
Word output. Markdown includes the exact version ID and source map before the
unchanged body. Word records the same version ID in document properties and a
visible version line; source names, citation labels and digests remain in its
source manifest. Word is still an optional output, never an admitted input.

The owned loopback browser fixture creates a sourced report, revises it from
the CLI, revises again from the browser, reloads and downloads all three saved
versions in both formats. It compares browser/CLI Markdown bytes and reopens
actual Word files to verify version IDs, body changes and source manifests.
This is deterministic adapter and file acceptance, not real-model quality or
manual Word pagination acceptance.

| Completion exit | Bounded behavior and evidence |
|---|---|
| Entry | Existing browser report cards and CLI report create/revise/export share one service; the cross-client fixture performs two revisions. |
| Input and sending | Existing explicit text selection, disclosure, confirmation and eight-source/UTF-8 limits remain; service tests reject changed confirmation and foreign material before calling the adapter. Binary input stays disabled. |
| Usable result | Three immutable versions can be previewed and exported; Markdown binds the source map and version, and Word carries the same version identity. Source manifests are not fact checks. |
| Failure and cancellation | Existing focused tests cover failed/truncated/cancelled output, retained worker ownership, stale-target 409 refusal and definitive refusal preserving drafts without pending state. No partial output becomes a report. |
| Recovery | CLI subprocesses reopen exact saved versions; receipt recovery avoids replay; browser reload retains three versions; store/service tests retain unknown receipts and stable Markdown bytes across restart. |
| Data lifecycle | Existing archive/restore and new-directory backup recovery preserve source/version lineage. No new stored state, deletion mechanism or migration; exported copies remain the user's responsibility. |
| Verification and help | Observed integration and missing-Word-identity failures precede correction. Matching tests, a real Chrome loopback run, lint and bilingual CLI/browser guidance are recorded with their exact scope. |
| Integration and maintenance | Original source reviews are retained; the combined delivery requires its own incremental review and exact-candidate CI. Main integration is separately read back, never inferred from local tests or a branch push. Ordinary revert preserves workspace data. |

The synthetic provider intentionally returns deterministic drafts; this does
not verify semantic citation support, user approval of the prose, all five
templates, PDF delivery, layout fidelity or full A10-A12. Those remain outside
this text-only checkpoint.

## Input checkpoint: inspect the saved text copy

The [material delivery contract and evidence](review-p3-material-delivery-v1.json)
adds readback of an existing immutable text source to the current report loop.
Open **Materials & drafts**, then the source's separate **View** button, or run
office CLI `materials show --conversation CID --source SID`. Both return the
same saved text, full SHA-256, byte count and conversation-scoped S label.
Viewing does not select the source or send a model request. The original host
file is not reopened; importing changed text creates a distinct saved copy.

The current-dialog Chrome fixture reads both uploaded sources through the CLI
and browser before selecting them, creating a report, revising across clients
twice and downloading all three exact versions. A separate viewer fixture
checks literal HTML as inert text, keyboard open/close, old-copy retention and
390-pixel phone bounds without a provider request. CLI subprocess coverage
also reads archived sources and both copies after backup restoration into a
new workspace; foreign ownership is refused without disclosing source text.

ChatGPT's frozen-input/history findings and Claude's explicit admission and
file-lineage findings are adapted as inspectable local snapshots. They do not
establish citation truth or provider quality. Source IDs, storage and backup
formats are unchanged. Existing source admission, send confirmation, report
failure/cancellation and receipt recovery keep their separate evidence. No
source edit/delete, binary reading, real-provider quality or full P2/P3 outcome
is claimed. Review and exact-candidate CI precede integration; publication
status remains owned by [the release ledger](release-ledger.md).

## Inspect structure and actual saved-version changes

Open a report's **Preview**, then **Structure & changes**, or use
`office report inspect --conversation CID --version VERSION_ID`. This read-only
operation uses the same service in both clients and requires no model configuration
or send consent. It returns the selected saved version, its content SHA-256,
report-level source manifest, exact block text and comparison with its own saved
predecessor. The first version has no predecessor. Historical and archived versions
remain inspectable; this does not permit revising a stale or archived report.

The versioned `pocketchat-report-document.v1` projection partitions the original
body into heading, paragraph, list, simple pipe-table, fenced-code and separator
blocks. Each has `id`, `kind`, `start`, `end` and literal `text`. Offsets count
Unicode code points; concatenating all blocks reproduces the exact original body,
including CRLF/LF, blank lines, citation markers and Unicode. Lists are opaque
groups, tables are whole blocks, and escaped-pipe/inline-code tables and unsupported
Markdown stay opaque paragraphs. This is a limited structure model, not a full
CommonMark parser, Word layout model or per-paragraph citation verification.

IDs are deterministic within this schema and the saved lineage. A whole unchanged
block sequence retains every ID. Otherwise only a signature `(kind, exact text)`
unique in both adjacent versions inherits its ID, even when moved. Changed blocks
and ambiguous repeated text get new IDs; deleted identities do not resurrect.
This conservative rule does not infer that two edited paragraphs are the same
semantic object. Targeted revision binds the exact version and block
identity/content, never an unqualified offset or a guessed correspondence.

Comparison uses actual block text, independently of this identity policy. Its
`equal`, `insert`, `delete` and `replace` spans contain complete before/after
blocks; each side reconstructs its saved body. A move appears as removal plus
addition, equal repeated text is not called an edit merely because its ID changed,
and no-op revisions show no text changes. Changes are textual, not claims about
improved prose, factual support or user approval.

Reconstruction refuses more than 256 lineage records, 8 MiB cumulative UTF-8
body text or 2048 blocks in any version, and refuses missing/foreign/cyclic
lineage. It returns no partial model. Existing saved preview, Markdown and optional
Word export remain available if structure is over budget. Browser errors stay in
the owning preview; retry repeats only the local read, and close/navigation clears
temporary structure. The local read may finish after close. No schema upgrade,
backup change, saved-body rewrite or new report request is involved. Restart and
restoration into a new workspace reproduce the same model. The
[slice contract and evidence](review-report-document-v1.json) record this outcome
and its limits; targeted revision has its separate contract below, and full P3 remains incomplete.

## Replace one exact saved block

The [targeted revision contract and evidence](review-report-target-revision-v1.json)
adds one non-separator block from the latest saved report to both clients. Its
explicit v5 → v6 upgrade and v3 backup own the changed payload/artifact invariant;
earlier text-only and read-only structure increments retain their original
no-migration scopes.

The model receives frozen context and returns replacement text only. The actual
fragment stays in the receipt/message; the application creates a new full report
from original prefix + fragment + suffix, preserving all unselected UTF-8 bytes,
CRLF/Unicode/citations and source/version lineage. Exact target/body digests bind
preview and confirmation. Old, foreign, malformed, separator and over-budget
targets refuse; target loss never implies a whole-report rewrite. No newline
cleanup, empty deletion, multiple blocks or semantic correspondence.

Both clients expose exact selection, preview/confirmation, raw fragment versus
full saved result, actual changes and existing exports. Failure/cancel/unknown
never promotes. Original-ID replay reads the receipt before changed latest/model
state; restart and strictly validated new-directory v3 restoration retain the
operation, project instructions, memory and summaries. Browser target drafts stay
page-tab state outside backups. Returning to older code requires the verified
pre-upgrade v5 backup in a new directory, never an in-place downgrade.

ChatGPT R-G-STORE/R-G-FLOW and Claude R-C-RESTORE/R-C-FLOW inform frozen receipts
and retained file/version lineage. Neither proves the splice schema, untouched
bytes, citation truth or output quality; local discriminating tests own the
bounded technical evidence. Real-provider quality, all five templates, PDF and
full P3 remain separate outcomes.
