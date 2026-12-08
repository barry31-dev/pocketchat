# Five-document writing acceptance

## Initial acceptance contract and baseline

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

## S1 writing fidelity follow-up (2026-12-04)

P0 is complete at main 3e13a88c915e53faaea489ba64bdcb85710b3870, with
seven successful jobs in run 47247866977; see the
[integration receipt](review-office-delivery-integration-v1.json). This follow-up
contract narrows the actual acceptance failures within the approved S1 scope.

Goal: make the existing editable writing brief explicitly distinguish desired
requirements from established capabilities, and request translated headings and
labels when the user asks for one output language. Preserve the actual failed
initial outputs and use an explicit message-body selector for the email check.

Not doing: deterministic factual or language scoring, automatic correction,
repeated generation until acceptance, new providers, translations of proper
names/identifiers or source quotations, schema changes, new UI, PDF or cleanup.
The product still produces drafts whose claims require user review.

Exclusive write scope: pocketchat/office_writing.py; tests/test_office_writing.py;
docs/office-writing-briefs.md; docs/office-writing-acceptance.md;
docs/review-office-writing-fidelity-v1.json. A bounded fixture-selector correction
may change tests/fixtures/office_delivery/cases.json; retain the original case
facts and the initial results in review-office-writing-acceptance-v1.json.

Done checks: first add a failing prompt-contract regression at the actual
composed/previewed request boundary, covering single-language headings/labels
and requirements versus confirmed capability in recommendations/tables. The
regression proves emitted guidance, not model compliance. Keep composition
unsent, preserve source data and user brief verbatim, and verify existing
UTF-8 bounds and no automatic retries. Apply the smallest shared-composer text
change. Run only the matching writing/client tests and lint.

Real acceptance: because all five briefs share the changed composer, conduct
one new serial five-case pass with the same independent facts and fixed existing
route: five first drafts plus one exact-block and one whole revision per case.
Use a fresh isolated workspace and distinct request IDs. Before each block
request, inspect the exact selected block against the intended case target; the
email block must contain both delivery dates and the blocking-test explanation,
not its subject. Preview and confirm using existing clients, preserve receipts,
then read all fifteen MD/DOCX exports and reopen/restore the new workspace.
Independently review all fifteen actual contents. Do not remove, overwrite or
reinterpret the original fifteen failed/diagnostic versions. One re-evaluation
only, 120 seconds per request and no retry/fallback/model switch. Stop an
unknown/failed case and inspect its receipt; any repeated quality failure keeps
S1 incomplete rather than adding another blind generation.

Evidence: original initial-run record remains unchanged; the fidelity review
records the actual RED/GREEN, exact source hashes, new real-run identities,
export/recovery checks, independent findings and precise not-run scopes.
Neither a green prompt test nor a traceable source marker proves prose quality.

References: reuse ChatGPT R-G-CTX/R-G-FLOW and Claude R-C-CTX/R-C-RESTORE from the
versioned synthesis, adapting M01/M04 frozen context and immutable versions.
Neither line proves output-language fidelity, requirement grounding or office
layout; the observed samples address only their recorded configuration.

Rollback: ordinary revert of guidance; keep every saved artifact, source,
request receipt and backup. No workspace migration or history rewrite.

### Integration checkpoint (2026-12-04)

PR #91 candidate `4f66e25d6d5db9690855cbffb4c894fe817fd424` received all seven
successful checks in workflow run `47253037865`. A single normal merge attempt
then returned `GraphQL: Resource not accessible by personal access token
(mergePullRequest)`; no merge commit was created. The PR remains open, so this
records candidate CI as verified while main integration remains blocked. No
alternate account, credential, API path or retry was used. Under the plan's
serial P0 → S1 → S2 sequence, dependent S2 work has not started.
