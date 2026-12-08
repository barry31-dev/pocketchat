# Office Word Layout Implementation Plan

**Goal:** Deliver a readable, editable Word export of the selected saved report with explicit bilingual typography, predictable page flow, a report header and real page numbers.

**Architecture:** Extend only the existing deterministic DOCX renderer. Browser and CLI keep their shared exact-version export, frozen sources and failure behavior. Layout reads saved text; it never sends a request or changes workspace data.

**Tech stack:** Existing optional python-docx 1.2, unittest, real loopback HTTP/CLI delivery tests, and the bundled LibreOffice renderer for finite local acceptance.

## Contract and design decision

- Authority: the maintainer's 2026-12-07 instruction to plan the next step and independently develop/test, plus AGENTS routine slice delegation within the approved Office Delivery S2 scope.
- Base: reviewed QA commit `a7dbaa5738d1982f473c9f1b05e64d7f541884df`; it includes the S1 writing candidate and six reviewed maintenance fixes. Main remains `1159e8f`; PR91 is open and the read-only repository permission response reports `push=false`. No denied merge, alternate account, credential or publication path is retried.
- Replanning: supersede the older plan's prohibition on starting another local product branch only for this bounded S2 increment on that frozen reviewed baseline. P0/main integration and exact-candidate CI remain explicit delivery dependencies; local development is separately executable. This does not close P0, S3/PDF, A11, or the overall version.
- Alternatives: leaving the current template unchanged avoids presentation changes but leaves header/page and font gaps; a new template/renderer adds dependency and compatibility cost. Extend the existing renderer with one fixed style set and static PAGE fields. No reader or font is installed by the product.
- Exclusions: PDF output, binary import, arbitrary templates/fields/links, new schema/config/CLI switches, model calls, changing saved Markdown, font redistribution, Apple Notes, paid services, tags/releases and shared queue edits.
- Done: new layout regressions observed red then green; existing exact-version CLI/HTTP/archive/reopen/restore and dependency/overwrite refusals pass; a finite bilingual/long-text/multipage-table/literal-text sample set is rendered and every page inspected, with reader/font identities and limits recorded. Native paragraph/table edits are saved and reopened; manual Microsoft Word editing is separately not run if unavailable.
- Exclusive paths: `pocketchat/office_docx.py`, `tests/test_office_docx.py`, `tests/test_office_docx_delivery.py`, `docs/office-docx-export.md`, `docs/cli.md`, `docs/cli.zh-CN.md`, `docs/office-web.md`, `docs/office-web.zh-CN.md`, `CHANGELOG.md`, this plan, the dated dependency update in `docs/superpowers/plans/2026-12-04-office-delivery-next-version.md`, and `docs/review-office-layout-acceptance-v1.json`.
- Budget/stop: one implementation and finite acceptance round, with targeted repairs for observed failures; unavailable reader/font or unsafe pagination leaves its acceptance item unverified and does not trigger new backend research.
- Evidence: `docs/review-office-layout-acceptance-v1.json`; synthetic documents, render PNGs and raw logs stay outside the repository. Record source type, verification status and scope separately.
- Rollback: ordinary revert of this increment; no schema migration or stored-document change. Saved text, exports already created and original evidence remain available.

## Reference decisions

Reuse the versioned synthesis `docs/chatgpt-claude-reference.zh-CN.md`: ChatGPT R-G-STORE/R-G-FLOW and Claude R-C-RESTORE/R-C-FLOW inform M03/M04 saved identity, recovery and separate artifact acceptance. Adopt immutable selected-version/source identity; adapt usable-artifact acceptance to local Word output. Neither line establishes Office layout, fonts or pagination (M08). Reject arbitrary fields, active content, tool execution and copying proprietary implementations. Existing local evidence is reused for unchanged request/recovery boundaries; this increment proves only its actual DOCX/rendered samples.

## Implementation and verification

- [x] Add failing native-DOCX assertions for explicit Latin/East Asian fonts without theme overrides, fixed Letter geometry, paragraph/heading flow, bounded literal report title in the header, and the single controlled PAGE footer field. Include a malicious-looking heading to prove text cannot create fields or external relationships.
- [x] Run `python -m unittest tests.test_office_docx -v` and retain the intended missing-layout failures before editing production.
- [x] Extend the current style initialization; set Normal/list/heading/header/footer styles consistently, use Arial for Latin and PingFang SC for East Asian text, preserve Courier New code with the same East Asian fallback. Allow long paragraphs to paginate and keep headings with following content. Add a bounded plain-text header and centered `Page ` plus a PAGE field with cached value 1. No content-derived field instruction.
- [x] Assert new header/footer layout on every existing CLI/HTTP old/new/archive/restored delivery readback, retaining exact body/source checks, no-provider tripwires and immutable snapshots.
- [x] Run `python -m unittest tests.test_office_docx tests.test_office_docx_delivery tests.test_office_cli tests.test_release_process_docs -v`; run the pinned Ruff rules and whitespace checks once on the final matching sources.
- [x] Render five bilingual/long-paragraph/multipage-table/literal/native-edit samples with the bundled reader and an isolated configuration exposing existing fonts. Seventeen pages passed rendered-text, page-label, source/version and geometry checks; all 60 table rows and repeating headers are present. Native paragraph/table edits saved and reopened.
- [ ] Inspect every rendered page visually. The image tools and the browser screenshot each returned Unsupported Image, so pixel inspection remains unverified. Microsoft Word UI editing is not run. These limits keep full S2/A11 acceptance incomplete.
- [x] Update both client help pages, limits and review evidence. Two independent review rounds approved the code/contract and final new-diff evidence; checkpoint in this commit with the repository's published identity. Known remote permissions block push/integration; no bypass attempted.
