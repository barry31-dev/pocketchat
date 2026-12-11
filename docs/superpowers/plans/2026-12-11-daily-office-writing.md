# Daily office writing implementation plan

**Goal:** Let users review the facts of an exact saved report in the browser and CLI, with its original selected material visible. Complete the remaining Word acceptance separately before closing stage A.

**Architecture:** A read-only review projection reads one immutable report and its owned source copies. Both clients use the same five human-review prompts. Browser checkboxes belong only to the open preview; reopening, changing versions or navigating discards them. No fact verdict or review mark is stored or exported.

**Tech stack:** Existing Python standard library, office dispatch/CLI, native browser DOM/CSS, unittest and the existing Node handler harness.

Scope refinement from observed browser failure: include `pocketchat/office_static/style.css` for source-text and identity wrapping. The 320px acceptance recorded 529px scroll width inside a 292px preview before this fix.

## Contract

- Approved design: [daily office milestone](../specs/2026-12-11-daily-office-workflow-design.md), stage A, W01/W02. User authorized implementation on 2026-12-11.
- Exclusions: automatic fact certification, model requests, durable review state, schema migration, new provider samples, CSV implementation, PDF and publication.
- Completion: five checks (dates, owners, numbers, conclusions, requirements); exact version/digest/source identities; complete original materials; historical/archive/restart/restore reads; foreign/missing refusal; browser cancellation and stale-response safety; CLI process and shared HTTP reads; documented temporary marks.
- Exclusive write scope: `pocketchat/office_review.py`, `pocketchat/office_service.py`, `pocketchat/office_cli.py`, `pocketchat/office_static/app.js`, `pocketchat/office_static/index.html`, `tests/test_office_review.py`, `tests/test_office_review_browser.py`, `tests/office_p1_browser.cjs`, both CLI manuals, both office web manuals, `CHANGELOG.md`, this plan and `docs/review-daily-office-writing-v1.json`. Word acceptance adds only the same review record and private evidence, unless an observed renderer defect first receives a scoped regression.
- Budget: within stage A's 1–2 engineering days; one bounded implementation and proportional verification, then independent review. An unavailable reader leaves W02 pending, never complete by substitution.
- Rollback: ordinary revert of the new entry points; no stored content or identities change.
- References: adapt ChatGPT R-G-CTX/R-G-FLOW and Claude R-C-CTX/R-C-RESTORE (M01/M04) for frozen inputs and historical identity. Both lines lack factual correctness and Office usability evidence (M08); W01/W02 must supply it. Reuse existing five-document fidelity and layout records, preserving their limits.

## Execution

- [x] Add `tests/test_office_review.py`: seed saved reports with `store.begin/finish`; GET `/api/conversations/CID/artifacts/VID/review` must return `pocketchat-report-review.v1`, the selected content hash, source manifest and full source materials, and exactly dates/owners/numbers/conclusions/requirements. Snapshot before/after must match. Exercise revisions, foreign IDs, source digest mismatch, no sources, archive/restart/restore, process CLI and shared HTTP. Run `python3 -m unittest tests.test_office_review -v` and retain the missing-route RED.
- [x] Implement `report_review(store, cid, aid)` in the focused module; hold the existing store lock, validate each owned material against the frozen digest, and return only a read projection. Add GET dispatch and `report review --conversation CID --version VID`; no confirmation or mutation. Run the same tests GREEN.
- [x] Add browser handler regressions before UI code: explicit lazy load, inert source text, five unchecked labeled boxes, manual-only notice/count, reset on reopen/version/navigation, closed-dialog and late-response safety, identity/hash refusal and local read retry. Run `OFFICE_RACE_ONLY=1 OFFICE_RACE_FILTER='report review' node tests/office_p1_browser.cjs` RED.
- [x] Add accessible preview controls and rendering using `node`/`textContent`, digest validation, captured preview owner and a request sequence. Invalidate on close; never save checkbox state. Run the handler checks GREEN and existing preview/document/target regressions once.
- [x] Exercise an actual local browser against owned saved fixtures; capture exact version/source identities and reset behavior, with no provider calls. Update paired help and review evidence; run relevant documentation guards, scoped Ruff and diff checks.
- [ ] Reuse existing W01 evidence. Inspect existing rendered Word samples when available, then perform an actual reader edit/save/reopen; record reader/font identity and any unavailable Microsoft Word check separately.
- [ ] Obtain fresh-context independent review, repair actionable findings, commit using published identity and integrate through the authorized routine path when available. Keep implementation, user acceptance, integration and publication separate.
