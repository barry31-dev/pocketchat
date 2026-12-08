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

Saved UTF-8 text can contain U+FFFE or U+FFFF, which Word's XML representation
cannot preserve. If either occurs in the report or exported source/version
metadata, the HTTP download returns status 409. The CLI returns exit code 2
with its existing error envelope and no status field. Both advise exporting
Markdown. The renderer does not remove or replace the characters. The Markdown
download retains the exact saved body and frozen source/version identity,
including after reopening or restoring a backup into a new directory. A refused
CLI export creates no partial file. Other valid Unicode text keeps its existing
behavior. See the [text-boundary contract and checks](review-office-word-text-boundary-v1.json).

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

## Structured Word export increment

The [structure export review](review-docx-report-structure-v1.json) records the
next bounded increment. Both existing clients still export the exact selected
completed version. The exporter now consumes the same lossless block boundaries
as report inspection; it does not replay ancestry or inherit inspection's
2048-block limit. Original saved text and Markdown remain authoritative.

Supported presentation syntax becomes editable native Word structure:

- ATX headings at levels one through six become heading paragraphs.
- Unindented flat bullet and decimal items use real Word numbering. Decimal
  starts, explicit discontinuities/restarts, and dot/parenthesis suffixes keep
  their visible values. Indented items and continuation lines remain literal;
  nested-list structure is not inferred.
- Simple rectangular pipe tables with two through eight columns and at most
  2048 cells become native tables within the existing page margins. Alignment
  markers align cell paragraphs; the first row repeats across pages. Separator
  syntax is omitted. Ragged rows, escaped pipes, inline-code pipes, excessive
  columns or excessive cells remain complete literal lines. No row is silently
  truncated, padded or partially converted. An adjacent unsupported pipe row
  keeps the whole candidate literal, including rows that resemble headings or
  lists. The delimiter cells are validated after counting empty edge cells.
- Closed backtick/tilde fences become monospaced code paragraphs, preserving
  their inner text and indentation. Delimiters and language labels are syntax;
  code never becomes headings, lists, tables or bold spans. An unclosed fence
  remains literal, including its opening marker.

Complete supported bold spans outside literal/code blocks keep the prior
behavior; unmatched markers remain text. HTML, links, images, fields and
arbitrary OOXML are never activated from report text. The source manifest and
visible/core-property version identity remain unchanged. DOCX is a presentation
conversion, not a byte-for-byte Markdown representation or full Markdown
implementation. Keep the Markdown export when exact original syntax is needed.

The existing optional `office` extra, create-only CLI file output and ownership
checks remain. Rendering makes no provider request and creates no workspace
state; failures leave the saved report available. Archive, reopen and backup
restore do not change which version is exported. No binary document import,
storage upgrade, PDF output, targeted model revision or complete A11 claim is
introduced. Native-part checks, actual client downloads, bounded rendering and
remaining unverified scope are recorded separately in the review.

## Business page layout

The browser Word download and CLI DOCX export share one fixed layout: Letter
portrait, 0.8-inch top/bottom and 0.9-inch side margins, 11-point body text and
1.15 line spacing. Headings stay with the following content; long body and code
paragraphs may cross pages. Native tables retain repeating headers and request
that rows fitting on a page stay together. A row taller than a page still depends
on the reader's pagination; arbitrary-width content and arbitrary Markdown are
outside the supported subset.

The header contains `PocketChat:` and the first nonempty level-one report
heading, with whitespace collapsed and titles over 64 characters shortened to
63 characters plus an ellipsis. Reports without that heading use `Office report`.
Header shortening affects presentation only. The body, version identifier and
source manifest keep their existing content. The centered footer contains
`Page` and a native PAGE field, with 1 as its saved initial value. The reader
updates that field when paginating; a reader that does not update fields can
show the initial value on later pages. Report text never supplies field
instructions, links or external relationships.

Styles explicitly request Arial for Latin text, PingFang SC for East Asian text
and Courier New for Latin code. Conflicting theme-font attributes are removed;
fonts are neither embedded, bundled nor installed. The receiving reader must
have these fonts or suitable substitutes. Font substitution can change glyphs
and pagination, so a DOCX structural pass does not establish readable rendering
on another machine. Keep Markdown for exact original syntax.

The [layout contract](superpowers/plans/2026-12-07-office-word-layout.md) and
[acceptance record](review-office-layout-acceptance-v1.json) distinguish native
structure, exact-version client delivery, actual reader/font/text checks and
visual inspection. Local acceptance uses the bundled LibreOffice with an
isolated font configuration pointing to already installed fonts; no product
dependency or system setting changes. Pixel inspection and Microsoft Word UI
editing are not certified by headless rendering or library edits. Full A11,
PDF delivery, integration and publication remain separate.
