"""Read-only, bounded CSV projections over immutable owned material."""
from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

from .office_store import MAX_SOURCE_BYTES, OfficeError

MAX_ROWS = 2000
MAX_COLUMNS = 32
MAX_CELL_CHARS = 2048
SCHEMA = 'pocketchat-csv-preview.v1'


def _refuse(reason, row, column=None):
    location = 'row %d' % row
    if column is not None:
        location += ', column %d' % column
    raise OfficeError('CSV %s at %s.' % (reason, location))


def _validate_quotes(text):
    # csv.reader accepts quotes inside unquoted fields; this subset refuses them.
    state, row, column, previous = 'start', 1, 1, ''
    for char in text:
        if state == 'quoted':
            if char == '"':
                state = 'after'
        elif state == 'after' and char == '"':
            state = 'quoted'  # doubled quote inside the quoted field
        elif char in '\r\n':
            if char != '\n' or previous != '\r':
                row += 1
            column, state = 1, 'start'
        elif char == ',':
            column += 1
            state = 'start'
        elif state == 'after':
            _refuse('has invalid quoting', row, column)
        elif char == '"':
            if state != 'start':
                _refuse('has invalid quoting', row, column)
            state = 'quoted'
        else:
            state = 'plain'
        previous = char
    if state == 'quoted':
        _refuse('has invalid quoting', row, column)


def parse_csv(text):
    """Preserve exact cell strings; logical row numbers include the header."""
    if not isinstance(text, str):
        raise OfficeError('CSV must be UTF-8 text.')
    try:
        size = len(text.encode('utf-8'))
    except UnicodeError as exc:
        raise OfficeError('CSV must be UTF-8 text.') from exc
    if size > MAX_SOURCE_BYTES:
        raise OfficeError('CSV exceeds the 12 KiB source limit.')
    bom = text.startswith('\ufeff')
    if bom:
        text = text[1:]
    _validate_quotes(text)
    reader = csv.reader(io.StringIO(text, newline=''), delimiter=',', quotechar='"',
                        doublequote=True, skipinitialspace=False, strict=True)
    rows = []
    try:
        for number, cells in enumerate(reader, 1):
            if number > MAX_ROWS + 1:
                _refuse('exceeds the 2,000 data-row limit', number)
            if len(cells) > MAX_COLUMNS:
                _refuse('exceeds the 32-column limit', number, 33)
            for column, cell in enumerate(cells, 1):
                if len(cell) > MAX_CELL_CHARS:
                    _refuse('cell exceeds 2,048 characters', number, column)
                if any(ord(c) < 32 and c not in '\n\r\t' for c in cell):
                    _refuse('cell contains control characters', number, column)
            if not rows:
                if not cells:
                    _refuse('requires a header', 1, 1)
                seen = set()
                for column, cell in enumerate(cells, 1):
                    if not cell.strip():
                        _refuse('header is empty', 1, column)
                    if cell in seen:
                        _refuse('header is duplicated', 1, column)
                    seen.add(cell)
            elif len(cells) != len(rows[0]):
                _refuse('row width does not match the header', number,
                        min(len(cells), len(rows[0])) + 1)
            rows.append(cells)
    except csv.Error:
        # Parser messages may include input data; expose only the logical record.
        _refuse('has invalid quoting', len(rows) + 1)
    if not rows:
        _refuse('requires a header', 1, 1)
    return rows[0], rows[1:], bom


def csv_preview(store, cid, sid, selection=None):
    """Read one source and optionally select explicit columns/data rows, no writes."""
    with store.lock:
        source = store.source(cid, sid)
        if Path(source['name']).suffix.lower() != '.csv':
            raise OfficeError('Select a saved CSV material.')
        sha256 = hashlib.sha256(source['text'].encode('utf-8')).hexdigest()
        if sha256 != source['sha256']:
            raise OfficeError('CSV source identity mismatch.', 409)
        headers, rows, bom = parse_csv(source['text'])
        if selection is None:
            selected = dict(columns=list(range(len(headers))), row_start=1, row_end=len(rows))
        else:
            fields = {'source_sha256', 'columns', 'row_start', 'row_end'}
            if not isinstance(selection, dict) or set(selection) != fields:
                raise OfficeError('Invalid CSV selection fields.')
            if selection['source_sha256'] != sha256:
                raise OfficeError('CSV source identity mismatch.', 409)
            columns = selection['columns']
            if (not isinstance(columns, list) or not 1 <= len(columns) <= len(headers) or
                    any(type(c) is not int or not 0 <= c < len(headers) for c in columns) or
                    len(set(columns)) != len(columns)):
                raise OfficeError('Select distinct CSV column indexes within the header.')
            start, end = selection['row_start'], selection['row_end']
            if (type(start) is not int or type(end) is not int or
                    not ((not rows and start == 1 and end == 0) or 1 <= start <= end <= len(rows))):
                raise OfficeError('Select an inclusive CSV data-row range within the table.')
            selected = dict(columns=list(columns), row_start=start, row_end=end)
        columns, start, end = selected['columns'], selected['row_start'], selected['row_end']
        return dict(schema_version=SCHEMA,
            source=dict(id=sid, conversation_id=cid, name=source['name'], sha256=sha256,
                        citation=store.citation(cid, sid)),
            bom=bom, total_rows=len(rows), total_columns=len(headers), selection=selected,
            headers=[headers[c] for c in columns], types=['text'] * len(columns),
            rows=[dict(row_number=i + 2, values=[rows[i][c] for c in columns])
                  for i in range(start - 1, end)])
