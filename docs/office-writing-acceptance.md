# Five-document writing acceptance

## Contract and baseline

Goal: evaluate the existing five writing briefs with independent synthetic facts,
one exact-block revision and one whole-document revision per document. This is
the S1 acceptance work in the [next-version plan](superpowers/plans/2026-12-04-office-delivery-next-version.md),
performed against frozen product source at
afd713562e480ab439a45c1bd8512c68dd72f263 while P0 integration is blocked.
It is not a new product implementation branch or a claim that P0 has completed.

Not doing: new model selection, credentials or subscriptions; arbitrary user
data, Apple Notes access, binary document input, new exporters or cleanup;
automatic grading, retrying rejected/unknown model requests or publication.

Done when: each synthetic case has its own first draft and two revisions;
the actual configured provider route, requested/reported model, source and
version identity are recorded; a browser entry and actual CLI entry are used;
unchanged bytes outside the selected block, full revisions, historical export,
restart and new-directory backup recovery are checked; a reviewer evaluates
facts, omissions and requested changes against the independent fact sheets.
Run completion, acceptance and main integration remain separate outcomes.

Evidence location: public findings/results in
review-office-writing-acceptance-v1.json; source fixtures and independent fact
expectations in tests/fixtures/office_delivery/; raw run receipts, snapshots,
rendered content and screenshots in private task evidence only. No credentials,
bootstrap tokens or private filesystem paths enter the public record.

Exclusive write scope for this acceptance checkpoint:
docs/office-writing-acceptance.md; docs/review-office-writing-acceptance-v1.json;
tests/fixtures/office_delivery/. Product source remains frozen. An observed
defect needs its own narrowed regression/implementation contract before fixes.

Budget / stop: one serial pass of five first drafts and ten requested revisions,
with a 120-second per-request configured timeout and no automatic retry. Stop
the affected case on failure or unknown outcome; inspect its original receipt.
Missing provider access is not run, not fixture-based content acceptance.
Retain failed quality results without generating replacements until a specific
product defect and its smallest regression are identified.

Rollback: the acceptance creates only an isolated private test workspace. Keep
its immutable receipts and backup for reproducibility. Removing the synthetic
fixtures does not change product behavior or any user's workspace. No P0
permission bypass, main push, tag, Release or package upload is part of this work.

## Fact and reference boundaries

The five fixtures deliberately separate supplied dates, quantities, owners,
decisions and missing fields. Exact text matches are useful anchors but do not
prove semantic correctness. The final review must read actual outputs against
the independent case facts and check that unresolved items stay unresolved.

Both research lines from the [versioned synthesis](chatgpt-claude-reference.zh-CN.md)
remain relevant: ChatGPT R-G-CTX/R-G-FLOW and Claude R-C-CTX/R-C-RESTORE inform
M01/M04 frozen input, source identity and versioned results. Adopt those
boundaries; adapt them to ordinary document authoring. Neither line proves
the factual quality of these five documents or their rendering (M08).
The studied Codex/desktop host and Claude Code/Desktop samples are not consumer
web implementations. No fresh reverse engineering or target execution is needed.

Failure/cancellation and request-recovery regressions reuse their existing
recorded scope. The new acceptance checks source/version identity after
cross-client use, service restart and new-directory restore. MD and optional
DOCX readback here do not close PDF, actual Office pagination, cleanup or full P3.
