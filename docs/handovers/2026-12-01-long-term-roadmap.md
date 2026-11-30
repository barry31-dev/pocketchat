# Long-term chat and office roadmap handover

2026-12-01 · Documentation only, based on
`fdf823f6227ad000f3aae584a1db5fa0f94029eb`.

## Goal and scope

Apply the maintainer's direction that ChatGPT and Claude reverse findings inform
development and every feature reaches a complete user outcome. Update the
existing roadmap and navigation, add a self-contained reference synthesis, and
carry the requirements into contributor and bilingual process documentation.
Preserve P1–P4, A01–A14, OF01–OF10 and existing implementation/approval boundaries.

Scope: AGENTS, both READMEs, CHANGELOG, the existing roadmap/navigation, the new
reference synthesis, both development-process pages, this handover and the
associated review record. No runtime, test, schema, dependency, queue, release
ledger or automation changes. One bounded documentation pass and necessary
corrections; stop before any new product implementation or external action.
Rollback is a documentation revert, with no data or compatibility migration.

## Decisions and evidence

- Reuse integrated P1 and office foundations; P2 DOCX package checks and fixed
  diagnostics do not complete document reading or establish parser readiness.
- Keep one dependency order: bounded P2 reading, P3 usable writing/export, P4
  deterministic tables. Long-term candidates have explicit entry conditions.
- Pair named, versioned ChatGPT and Claude references with design decisions and
  PocketChat acceptance. Retain missing evidence rather than inventing symmetry.
- The reference synthesis identifies nine ordinary Markdown source reports and
  their digests. An independent read-only evidence audit examined specified
  sections. Original binaries, upstream source trees and historical runtime logs
  were not independently revalidated; target execution is **not run**.
- Three official consumer-product pages were opened on 2026-12-01 as D sources.
  They supplement user-experience decisions and are not reverse evidence.
- Replace conflicting current CLI-only/agent-stage navigation without rewriting
  historical test results, queue rows or publication facts.

## Verification and continuation

Documentation checks and independent scoped review are recorded in
[the review record](../review-long-term-roadmap-v1.json).

Product tests, build, browser/CLI journeys, target apps, provider calls, document
parsing/rendering, resource enforcement and cross-platform acceptance: **not run**.
No tag, Release, package upload, credential or automation action is part of this
change. Candidate integration is separate from this document's static results.

Next product work: reread current main and the P2 reading contract; resolve one
bounded production-parser decision, then complete inspect/extract/select/source/
question/recovery under A07–A09. Do not restart P1 or count more probes as P2.
