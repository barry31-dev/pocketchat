# Local CSV workbench

Import a UTF-8 comma-separated CSV through the existing material upload or CLI.
In **Materials & drafts**, choose **CSV table** beside that saved copy. Its
citation, SHA-256, BOM status, total rows/columns and displayed range are shown.
This stays local and does not change material selected for a model request.

Preview preserves cell strings: leading zeros, case, spaces, blank cells, quoted commas,
doubled quotes and quoted newlines are preserved. There is no encoding,
delimiter, numeric or date inference. A leading UTF-8 BOM is disclosed and
excluded from the first header; the source hash still covers the original.
Headers preserve case and whitespace. Empty, whitespace-only or identical
headers are refused. Quotes must enclose a full field.

Each source remains limited to 12 KiB, with at most 2,000 data rows, 32 columns
and 2,048 Unicode characters per cell, including headers. Rows must match the
header width. Errors identify the original logical row/column when known
without echoing cell contents. A quoted newline stays inside one logical row.
Displayed original row 2 is the first data row. Blank physical records are
refused; use explicit empty fields.

Enter zero-based column indexes in desired order (for example `2,0`) and an
inclusive data-row range (first data row is 1). **Preview selection** reads
that range. **Reopen all rows** resets the temporary selection and retries a
failed read. Header-only CSV uses first row 1 / last row 0. At least one distinct
column is required. The table is keyboard-focusable and scrolls horizontally.
**Close CSV** or Escape closes it. Closing, changing conversations or reloading
clears the selection; reapply explicit parameters to reproduce it.

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv preview \
  --conversation CONVERSATION_ID --source SOURCE_ID
pocketchat office --data-dir PRIVATE_DIR --json csv preview \
  --conversation CONVERSATION_ID --source SOURCE_ID \
  --source-sha256 SOURCE_SHA256 --column 2 --column 0 \
  --row-start 2 --row-end 3
```

The result schema is `pocketchat-csv-preview.v1`. All selection fields must be
supplied together. An old hash, foreign source, invalid range or unknown API
parameter is refused. GET `/api/conversations/CID/sources/SID/csv` reads all
rows; POST to that route accepts exactly `source_sha256`, `columns`,
`row_start`, `row_end`. It is a read projection: no result, run or database
upgrade is created. Archive/restart/backup/new-directory restore retain source
identity; archived sources remain readable.

## Enable saved calculations

Preview remains read-only and needs no upgrade or provider configuration. To
save calculations, explicitly choose **Back up & enable CSV calculations**, or
run:

```sh
pocketchat office --data-dir PRIVATE_DIR --json upgrade --analyses
```

Fresh workspaces remain schema 5. This opt-in upgrades schema 5 or 6 to 7;
schemas 2/3/4 must first use ordinary `upgrade`. It saves and validates the
pre-upgrade backup, reads back the exact bytes and syncs the directory before
one database transaction adds analysis storage. An active or stopping model
request, an unsafe filesystem path or unsupported secure I/O refuses the
upgrade. Schema 7 also retains the existing exact-block report revision
contract. Ordinary `upgrade` is a no-op at 5/6/7/8; it does not enable analyses.
Older writers refuse schema 7. There is no in-place downgrade: restore the
validated pre-upgrade backup into a new directory for an older writer.

## Review, calculate and reopen

After **Preview selection**, declare `text`, `decimal` or `date` for every
selected column. Text is the default. Add up to eight fixed steps in their
intended order. Step indexes address the current table, so a grouping step
changes the columns available to later steps and to the optional chart.
Choose **Review range and recipe**, inspect the source hash, range, types,
steps and chart, then separately choose **Run and save exact result**. Changing
any parameter invalidates the review. Closing before Run saves no result.

All calculations are bounded local operations. They do not call a model,
execute Python, SQL, macros or formulas, or change material selected for a
model request. Every declared input cell and the complete recipe validate
before any step executes; filtering cannot hide a malformed decimal or date.
A refusal saves no partial analysis. Formula-like and HTML-like text stays
literal. Explicit selection of a saved result for a model-written report is a
separate, confirmed action described below; calculating or reopening a result
does not select or send it.

Each success saves an immutable result with the source identity, explicit
range, original declared types, ordered recipe, chart settings, exact table,
original logical row lineage, row counts, rules and input/output digests.
**Materials & drafts → Saved CSV results → Open exact result** reopens it
after closing or restarting. Reading a saved result recomputes it from its
owned source and compares the complete document; hashes alone do not certify
an altered calculation. Changing inputs means creating a new result.

For the six-data-row T01 fixture, select columns 0 and 1, declare text and
decimal, deduplicate both columns, then group by column 0 and aggregate column
1:

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv run \
  --conversation CID --source SID --source-sha256 SOURCE_SHA256 \
  --column 0 --column 1 --row-start 1 --row-end 6 --types text,decimal \
  --step-json '{"op":"deduplicate","columns":[0,1]}' \
  --step-json '{"op":"group","columns":[0],"value_column":1}' \
  --chart bar --x 0 --y 3 --unit '' --request-id csv-t01-1
pocketchat office --data-dir PRIVATE_DIR --json csv list --conversation CID
pocketchat office --data-dir PRIVATE_DIR --json csv show --conversation CID --result RESULT_ID
```

The fixture rows are `A/10.10`, `A/20.20`, `B/5.00`, `B/empty`, `A/10.10`,
`B/15.00`. After deduplication, A has 2 rows, 2 valid numbers, sum `30.30`,
mean `15.150000`; B has 3 rows, 2 valid numbers, sum `20.00`, mean `10.000000`.
Aggregating all five retained rows instead gives sum `50.30`. The chart's
`x`/`y` indexes above refer to the final grouped table. CLI `run` performs the
save immediately; inspect the preview and explicit arguments before invoking
it. The interactive office REPL does not compose CSV recipes.

## Types, empty values and fixed steps

Only the empty string is null. Whitespace remains text; it is invalid in a
declared decimal or date. Null numeric cells are never filled with zero.
Text comparison, sorting and equality are case-sensitive, whitespace-sensitive
and use Unicode code-point order; no trimming or normalization occurs.

Decimals use plain ASCII digits with an optional sign and decimal point;
`.5` and `1.` are accepted. Exponents, separators, surrounding whitespace,
nonfinite values and other numeral scripts refuse. Inputs and every exact
intermediate sum allow at most 28 significant digits: leading zeros do not
count, all digits after the first nonzero digit, including trailing zeros,
count, and zero counts as one digit. There is no silent rounding to fit this
limit, including when a later value would cancel an overflowing partial sum.
Input strings retain their original spelling. Dates must be calendar-valid
`YYYY-MM-DD`; neither format nor type is inferred. Invalid cells name the
original logical row and source column, not a reordered selection column,
without echoing the value.

Each step is a closed object; unknown operations, fields, indexes and wrong
types refuse. Indexes are zero-based integers; booleans are not indexes.

| Step | Exact fields and behavior |
|---|---|
| Filter | `{"op":"filter","column":0,"comparison":"eq","value":"A"}`. Comparisons are `eq`, `ne`, `lt`, `le`, `gt`, `ge`, or text-only `contains`. The value uses the current column's declared type. |
| Empty filter | `{"op":"filter","column":1,"comparison":"is_empty"}` or `not_empty`, with no `value` field. Other comparisons, including `ne`, exclude null operands. An empty comparison value is null; an empty `contains` pattern matches nonempty text. |
| Sort | `{"op":"sort","columns":[{"column":0,"descending":false},{"column":1,"descending":true}]}`. At least one distinct key; key order is priority order. Ties retain current row order and nulls remain last in either direction. |
| Deduplicate | `{"op":"deduplicate","columns":[0,1]}`. Nonempty distinct key list; typed equality keeps the first row in the current order. Its original displayed values and lineage survive. |
| Group | `{"op":"group","columns":[0],"value_column":1}`. Distinct keys may be empty to group the whole table. `value_column` is null for row counts only, or indexes a declared decimal column. |

Grouping uses first-encounter order and the first displayed spelling of each
typed key; null keys group together. Output columns are selected keys prefixed
`Group: `, then `Rows`, and, for numeric aggregation, `Valid numbers`, `Sum`,
`Mean`. Key types survive; metric types are decimal. Mean divides the sum by
the valid-number count and rounds half-even to six decimal places. Six-place
padding is display only and does not become extra arithmetic significance in
later aggregation; it is not permission for over-precision original input.
No valid numbers gives count zero and empty sum/mean. An empty whole-table
group emits one row with `Rows=0`; an empty keyed table emits no groups.
Group lineage concatenates retained original rows in current encounter order.
Filtered/deduplicated counts count current rows removed at each step, which
may be aggregate rows after grouping. Deduplication drops the removed rows'
lineage.

The complete `pocketchat-csv-analysis.v1` document must fit 48 KiB UTF-8;
oversize refuses with HTTP 413 rather than truncating rows or saving a partial
result. Parameter requests are limited to 24 KiB, with at most 250 saved
analyses per conversation. The existing model-selection budget remains
separate; analysis operates on one selected CSV. Reports combine selected and
inherited source/result material under the eight-item/48 KiB limit below.

## Lost replies and lifecycle

A CSV save has one atomic commit and no background job or running-state
receipt. The request ID binds the conversation and exact source, selection,
types, steps and chart. Reusing that ID with identical content reads the same
saved result; a different payload refuses. Keep the ID and exact CLI arguments
until the result is known.

The browser saves and reads back a tab-local request receipt before submitting.
Closing after Run or losing a reply does not cancel the calculation. Use
**Recover saved result**, or:

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv recover \
  --conversation CID --request-id csv-t01-1
```

Recovery is read-only and never resubmits. A missing-result response means
there is no saved result for that ID; the browser retains the receipt and
offers a separate **Recalculate this exact request** action. The CLI can
explicitly repeat the exact original `run` and ID after that check. An
unavailable recovery path leaves the outcome unresolved. Browser tab storage
may be lost when the tab closes and is excluded from backups; use the saved
results list or the retained request ID to recover across that boundary.

Archived conversations permit preview, saved-result reads, recovery and
exports, and refuse new calculations until restored. Existing sources and
results are retained; this slice adds no analysis deletion or source mutation.
Data-only backup v4 preserves schema-seven analyses; v5 preserves schema-eight
report/result bindings. Both retain source/result/request identities and
lineage. Validation recomputes results before export/restore;
restore always uses a new directory, validates deterministic results and never
replays a model/save request or creates replacement results. External CSV/SVG
copies and browser/CLI UI state are excluded. See
[database and backup formats](formats.md#office-csv-analysis-database-schema-7).

## Use an exact saved result in a report

Enable result references separately, after enabling saved CSV calculations:

```sh
pocketchat office --data-dir PRIVATE_DIR --json upgrade --analysis-reports
```

This explicitly upgrades schema 7 to 8 after a verified durable pre-upgrade
backup and readback. It adds no second mutable result or report-manifest
column. Fresh workspaces remain schema 5, and enabling calculations alone
still targets schema 7. Existing CSV calculations, result reads and block
revisions remain available on schema 8. Repeating this upgrade on 8 is a
no-op. A schema-seven writer refuses schema 8; use the verified pre-upgrade
backup in a new directory to return to older code.

In **Saved CSV results**, choose **Use result in report**, or open an exact
result and choose **Use exact result in report**. The browser preserves the
unsent prompt and separately selected source material, switches to report
mode, and selects that immutable result. It does not send a request. On a
schema-seven workspace, **Back up & enable result references** performs the
explicit upgrade. Selecting a historical result remains valid when a newer
calculation exists. The underlying raw CSV is sent only if separately selected
as material.

Describe the report, then review **Preview request** before confirming. The
preview distinguishes **Explicitly selected** results from **Inherited**
results already disclosed in active history or the predecessor report. It
shows each exact result document, source identity/hash, inclusive range,
declared types, ordered recipe, chart settings, input/output digests and full
table with original logical row lineage. Changing a selection, prompt or model
invalidates the preview and consent. Closing a result or Materials while a
selection is loading, or opening another view, discards that delayed selection.

References receive stable conversation-level citations such as `A1` and `A2`
in saved-result order. They are normalized from active history, predecessor,
then explicit selection; duplicate result IDs are combined only when both
digests agree. Normalized source and result items together may total at most
eight. Complete source text plus canonical full result documents must fit
48 KiB UTF-8, in addition to ordinary context limits. Excess content, foreign
or missing results, and altered digests are refused rather than excerpted.
Removing an explicit selection changes only the unsent draft; inherited
disclosed references remain in the preview.

```sh
pocketchat office --data-dir PRIVATE_DIR --json report create \
  --conversation CID --prompt 'Explain the exact totals and missing information.' \
  --analysis RESULT_ID --source BRIEF_SOURCE_ID --request-id report-1
# Review the complete preview, then repeat the exact arguments with --confirm HASH.
pocketchat office --data-dir PRIVATE_DIR --json report revise \
  --conversation CID --version VERSION_ID --prompt 'Clarify the scope.' \
  --analysis RESULT_ID --request-id report-2
```

Repeat `--analysis RESULT_ID` for distinct explicit results. It can accompany
`--block BLOCK_ID` for an exact-block revision; the target must still be the
latest active version. Keep the request ID, exact arguments and original
confirmation through an interrupted send. Recovery uses the original receipt;
it never silently falls back to sending an unconfirmed or different report.

The interactive office entrance lists results with `/analyses`. First choose
`/report` or `/revise VERSION_ID`, then `/analyses RESULT_ID [RESULT_ID…]` to
select exact descriptors. `/analyses none` clears explicit selection;
`/chat` clears explicit result references. `/send` discloses the normalized
inherited and explicit material before requiring the full confirmation hash.
These commands select existing results; they do not generate recipes.

Each saved report version retains its original result identities through
whole-report and block revisions. **Fact review** displays the traced recipe
and exact table separately from temporary manual checklist marks. Marks mean
only that a person reviewed an item; a calculation or citation does not
certify model-written claims. Markdown and Word exports of that exact version
add result identity, provenance and exact tables while preserving the saved
model body. Charts remain separately exportable SVGs and are not embedded or
rasterized into reports. Archive permits inspection/export and refuses new
writes. Sources, results and report versions remain immutable; no deletion
endpoint is available. Schema-eight data-only backups use
`pocketchat-office-backup.v5` and preserve the same owned bindings when
restored to a new directory, without replaying requests.

## Fixed charts

A saved chart is either null or exactly
`{"kind":"bar","x":0,"y":3,"unit":""}` (`line` is also accepted).
Both indexes address the final table; `y` must be decimal, while `x` may be
any type. Unit is explicit, may be empty and is limited to 80 UTF-8 bytes.
Bar charts allow at most 30 rows and line charts at most 500, including empty
numeric rows. Explicitly filter or group before requesting an oversize chart;
nothing is silently omitted.

Use **Show saved chart** beside the complete exact table. SVG uses ordinal
row positions in preserved order; full labels and exact values are in mark
titles and the table. Axis labels are display approximations. Negative and
zero values are supported; empty numeric cells leave gaps, and line charts
break at them. Units are never guessed. The renderer escapes labels and units,
preserves quoted newlines and uses fixed SVG elements without scripts,
external resources or `foreignObject`. XML-unrepresentable label/unit
characters receive a named refusal. A result without a saved chart refuses
SVG export. Export the same chart through CLI:

```sh
pocketchat office --data-dir PRIVATE_DIR csv export \
  --conversation CID --result RESULT_ID --format svg --out chart.svg
```

## Reviewed office-safe CSV copy

In a saved result choose **Preview safe CSV export**. Inspect the encoding,
policy, every affected cell's original/exported strings and copy digest; then
choose **Download reviewed CSV copy**. The immutable source and result never
change. The CLI uses the same two stages:

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv export-preview \
  --conversation CID --result RESULT_ID
pocketchat office --data-dir PRIVATE_DIR csv export \
  --conversation CID --result RESULT_ID --format csv \
  --confirmation CONFIRMATION_SHA256 --out result.csv
```

Policy `office-safe-csv.v1` prefixes one apostrophe to a text header/cell
starting with tab, CR or LF, or whose first non-whitespace character is
`=`, `+`, `-` or `@`. The latter check does not trim exported text. All headers
are text; data cells follow their declared final column type. Decimal and
date cells stay unchanged, including legitimate negative decimals. This is a
value-only CSV copy, not a formula evaluator. CSV quoting alone is not the
protection. The output is UTF-8 without BOM with CRLF records and ordinary
CSV quoting for commas, quotes and embedded newlines. Apostrophes intentionally
change text; the copy does not round-trip to original source bytes.

The preview binds the exact result ID, output digest, policy, all changed
cells, encoding/rule and CSV-byte SHA-256 into a confirmation hash. CSV export
requires that hash even when no cells change. A missing or mismatched hash
refuses. The browser also checks the downloaded bytes against the preview's
digest before offering them. CLI destinations are new `.csv` or `.svg` files
matching the selected format, created privately and never overwritten. These
contracts do not establish native Excel acceptance or behavior in every
spreadsheet reader.

## Local API

These routes use the existing authenticated loopback service and browser CSRF
rules. `CID` is the owning conversation; `AID` is an immutable analysis ID.

| Method and route | Request/result |
|---|---|
| POST `/api/analysis-upgrade` | Exactly `{}`; verified-backup schema-seven opt-in. |
| POST `/api/analysis-report-upgrade` | Exactly `{}`; verified-backup schema-seven to eight opt-in; returns `database_version`, `upgraded` and, when upgraded, `backup`/`sha256`. |
| GET `/api/conversations/CID/analyses` | `{items:[{id,request_id,created},...]}`, newest first. |
| POST `/api/conversations/CID/analyses` | Exactly `request_id`, `source_id`, `selection`, `types`, `steps`, `chart`; selection has `source_sha256`, `columns`, `row_start`, `row_end`. Returns the saved record. |
| GET `/api/conversations/CID/analyses/AID` | Read and validate the exact saved record. |
| GET `/api/conversations/CID/analysis-requests/REQUEST_ID` | Read-only receipt recovery, or 404 when no result exists in this conversation. |
| GET `/api/conversations/CID/analyses/AID/export-preview` | Exact safe-copy policy, changed cells, digests and confirmation. |
| POST `/api/conversations/CID/analyses/AID/csv` | Exactly `{"confirmation":"HASH"}`; reviewed `text/csv` bytes. |
| GET `/api/conversations/CID/analyses/AID/svg` | Fixed `image/svg+xml` bytes for the saved chart. |

An analysis record contains `id`, `conversation_id`, `request_id`, `created`,
`document`. Cross-conversation IDs, unknown fields, unsupported schemas and
identity/calculation mismatches refuse. Downloads include an
`X-Content-SHA256` header. See [formats](formats.md#office-csv-analysis-database-schema-7)
for canonical hashes and backup representation.
