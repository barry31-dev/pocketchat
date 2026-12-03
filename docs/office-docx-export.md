# DOCX literal text preservation

Scope: maintenance of the existing exact-version Word export. The
[review contract](review-docx-literal-emphasis-v1.json) owns this change's
scope and verification; [publication status](release-ledger.md) remains separate.

## User result

Select a saved report version in the browser and choose Word, or use the
existing CLI export command with that version's ID and DOCX format. The
exporter consumes complete double-asterisk pairs within each paragraph as
simple bold spans. An unmatched marker remains literal text: for example,
the input `Keep **literal` exports as `Keep **literal`, rather than losing
the two asterisks and bolding the remainder. A complete span followed by an
unmatched marker keeps the complete span bold and the unmatched tail plain.
Headings, list items and separate paragraphs retain their existing structure.

This is the existing small formatting subset, not a general Markdown engine.
Escapes, nested emphasis, code spans, tables and new document structures are
outside this change. The renderer never interprets text as code, HTML or OOXML.

## Version and failure boundaries

Both clients use the existing shared artifact route and renderer. Export reads
the selected immutable version, including an older version after a revision;
it does not rewrite saved Markdown, source IDs, source digests or history. The
source manifest still records supplied source versions, not a fact check.
Reopening the store uses the same saved versions. No new persisted state or
backup format is introduced, so there is no new recovery operation.

Shared-service Word downloads also record the selected immutable version ID in
the document's identifier property and a visible `Report version:` line after
the report and source manifest. The same ID appears in the Markdown download.
Original report content remains unchanged in storage. The optional renderer's
existing two-argument call remains usable without version metadata. Word ZIP
bytes may differ between renders; compare saved-version identity and content
rather than treating ZIP-byte equality as the report's identity.

Word export still requires the optional office extra. Missing that dependency
remains a typed refusal. CLI export still refuses to overwrite an existing
file. This synchronous rendering change introduces no new request or background
operation, cancellation path, provider call or admission permission. Binary
document extraction stays disabled; this fix does not complete P2 or implement
the future P3 document model.

## Reference decision and evidence

The existing [ChatGPT/Claude synthesis](chatgpt-claude-reference.zh-CN.md)
M03/M04, including ChatGPT R-G-STORE/R-G-FLOW and Claude
R-C-RESTORE/R-C-FLOW, informs the distinction between saved history and a usable
export. Adopt exact saved-version identity and recovery boundaries; adapt them
to the current local artifact route. M08 and D-C-ART do not prove this renderer's
markup behavior. Local DOCX text and run-format readback supplies that evidence;
no new reverse engineering is claimed. The
[current roadmap](chat-office-roadmap.zh-CN.md) section4.2 permits maintenance of
the existing revision/export subset while the binary production boundary is
unresolved.

The new renderer and process regressions first failed because literal markers
were lost, with the office extra installed. Focused checks cover plain text,
headings, list items, paragraph isolation, multiple complete bold spans and an
unmatched tail. The real CLI process exports both original and revised versions
to Markdown and DOCX, reopens actual DOCX bytes, checks bold runs and source
manifests, verifies conflict refusal and reopens unchanged saved artifacts.
Exact commands, runtime and results are recorded in the review contract.

Fresh browser UI, real-provider, manual Word rendering, backup/restore and
cross-platform acceptance are not claimed by these local checks. Existing
browser download coverage is reused only as source evidence that the clients
share this route. Ordinary revert restores the prior renderer; stored original
content needs no migration.
