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

This contract is a planning and acceptance boundary. It does not claim that the
slice is implemented, verified, integrated or released.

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
