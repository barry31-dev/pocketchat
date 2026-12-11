# Local CSV preview

Import a UTF-8 comma-separated CSV through the existing material upload or CLI.
In **Materials & drafts**, choose **CSV table** beside that saved copy. Its
citation, SHA-256, BOM status, total rows/columns and displayed range are shown.
This stays local and does not change material selected for a model request.

Values remain text: leading zeros, case, spaces, blank cells, quoted commas,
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

This increment provides preview/selection. Filtering, sorting, deduplication,
statistics, charts, result persistence and CSV export remain unavailable.
Formula-like and HTML-like text is literal. Export requires its separate,
tested office-software escaping contract before downloads open.
