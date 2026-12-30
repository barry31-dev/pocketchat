"""Immutable, owned CSV results and explicit value-only export copies."""
from __future__ import annotations

import csv
import hashlib
import io
import time
from uuid import uuid4

from .office_csv import csv_preview
from .office_store import OfficeError, encoded, identifier

ANALYSIS_COLUMNS = ('id', 'cid', 'request_id', 'request', 'document', 'created')
MAX_ANALYSES = 250
EXPORT_POLICY = 'office-safe-csv.v1'


def create_analysis_schema(db):
    db.execute('CREATE TABLE analyses(id TEXT PRIMARY KEY,cid TEXT,request_id TEXT UNIQUE,'
               'request TEXT,document TEXT,created REAL)')


def require_analysis_schema(store):
    if store.db.execute('PRAGMA user_version').fetchone()[0] not in (7, 8):
        raise OfficeError('Explicit verified-backup upgrade is required for CSV analyses.', 409)
    if tuple(row[1] for row in store.db.execute('PRAGMA table_info(analyses)')) != ANALYSIS_COLUMNS:
        raise OfficeError('CSV analysis schema is missing or incompatible.')


def request_fields(body):
    fields = {'request_id', 'source_id', 'selection', 'types', 'steps', 'chart'}
    if not isinstance(body, dict) or set(body) != fields:
        raise OfficeError('Invalid CSV analysis request fields.')
    identifier(body['request_id'])
    identifier(body['source_id'])
    if len(encoded(body).encode('utf-8')) > 24 * 1024:
        raise OfficeError('CSV analysis parameters exceed 24 KiB.', 413)
    return {key: value for key, value in body.items() if key != 'request_id'}


def document_for_request(store, cid, request):
    from .office_analysis import analyze
    # Selection is mandatory: calculating never implies accepting a new range.
    if not isinstance(request.get('selection'), dict):
        raise OfficeError('Select an explicit CSV range before calculating.')
    preview = csv_preview(store, cid, request['source_id'], request['selection'])
    return analyze(preview, {k: request[k] for k in ('types', 'steps', 'chart')})


def check_analysis_record(store, row):
    """Recompute from owned source, not from self-reported output hashes."""
    from .json_input import decode_json_bytes, JSONInputError
    if not isinstance(row, dict) or set(row) != set(ANALYSIS_COLUMNS):
        raise OfficeError('Invalid saved CSV analysis fields.')
    for key in ('id', 'cid', 'request_id'):
        identifier(row[key])
    if type(row['created']) not in (int, float) or not 0 <= row['created'] < 1e12:
        raise OfficeError('Invalid saved CSV analysis timestamp.')
    try:
        if (not isinstance(row['request'], str) or not isinstance(row['document'], str) or
                len(row['request'].encode('utf-8')) > 24 * 1024 or
                len(row['document'].encode('utf-8')) > 48 * 1024):
            raise OfficeError('Invalid or oversized saved CSV analysis.')
        request = decode_json_bytes(row['request'].encode('utf-8'), 24 * 1024, 12, 10000)
        document = decode_json_bytes(row['document'].encode('utf-8'), 48 * 1024, 16, 100000)
        if not isinstance(request, dict) or set(request) != {'source_id', 'selection', 'types', 'steps', 'chart'}:
            raise OfficeError('Invalid saved CSV analysis request fields.')
        request_fields(dict(request, request_id=row['request_id']))
    except (TypeError, ValueError, UnicodeError, JSONInputError) as exc:
        raise OfficeError('Invalid saved CSV analysis data.') from exc
    expected = document_for_request(store, row['cid'], request)
    if encoded(expected) != encoded(document):
        raise OfficeError('Saved CSV analysis identity or calculation mismatch.', 409)
    return dict(id=row['id'], conversation_id=row['cid'], request_id=row['request_id'],
                created=row['created'], document=document)


def analysis_result(store, cid, aid):
    with store.lock:
        store._row('conversations', cid)
        require_analysis_schema(store)
        row = store._row('analyses', aid)
        if row['cid'] != cid:
            raise OfficeError('CSV analysis not found in this conversation.', 404)
        return check_analysis_record(store, row)


def analysis_receipt(store, cid, request_id):
    with store.lock:
        store._row('conversations', cid)
        require_analysis_schema(store)
        row = store.db.execute('SELECT * FROM analyses WHERE request_id=?',
                               (identifier(request_id),)).fetchone()
        if row is None or row['cid'] != cid:
            raise OfficeError('CSV analysis request has no saved result in this conversation.', 404)
        return check_analysis_record(store, dict(row))


def analysis_list(store, cid):
    with store.lock:
        store._row('conversations', cid)
        if store.db.execute('PRAGMA user_version').fetchone()[0] not in (7, 8):
            return []
        return [dict(r) for r in store.db.execute(
            'SELECT id,request_id,created FROM analyses WHERE cid=? ORDER BY rowid DESC', (cid,))]


def save_analysis(store, cid, body):
    request = request_fields(body)
    wire = encoded(request)
    with store.lock, store.db:
        store._row('conversations', cid)
        require_analysis_schema(store)
        row = store.db.execute('SELECT * FROM analyses WHERE request_id=?',
                               (body['request_id'],)).fetchone()
        if row is not None:
            if row['cid'] != cid or row['request'] != wire:
                raise OfficeError('CSV request ID is already bound to different content.', 409)
            return check_analysis_record(store, dict(row))
        store.writable(cid)
        if store.db.execute('SELECT count(*) FROM analyses WHERE cid=?', (cid,)).fetchone()[0] >= MAX_ANALYSES:
            raise OfficeError('Conversation CSV analysis limit reached.', 409)
        document = document_for_request(store, cid, request)
        row = dict(id=uuid4().hex, cid=cid, request_id=body['request_id'],
                   request=wire, document=encoded(document), created=time.time())
        store.db.execute('INSERT INTO analyses VALUES(?,?,?,?,?,?)', tuple(row[k] for k in ANALYSIS_COLUMNS))
        return dict(id=row['id'], conversation_id=cid, request_id=row['request_id'],
                    created=row['created'], document=document)


def _unsafe_text(value):
    return (value.startswith(('\t', '\r', '\n')) or
            value.lstrip().startswith(('=', '+', '-', '@')))


def _export(record):
    table = record['document']['table']
    rows = [table['headers']] + [row['values'] for row in table['rows']]
    escaped, output = [], []
    for number, values in enumerate(rows, 1):
        target = []
        for column, value in enumerate(values, 1):
            text = number == 1 or table['types'][column - 1] == 'text'
            changed = text and _unsafe_text(value)
            rendered = "'" + value if changed else value
            target.append(rendered)
            if changed:
                escaped.append(dict(row=number, column=column, original=value, exported=rendered))
        output.append(target)
    buffer = io.StringIO(newline='')
    csv.writer(buffer, lineterminator='\r\n').writerows(output)
    return buffer.getvalue().encode('utf-8'), escaped


def export_preview(record):
    raw, escaped = _export(record)
    value = dict(result_id=record['id'], output_sha256=record['document']['output_sha256'],
        policy=EXPORT_POLICY, encoding='UTF-8 without BOM; CRLF records',
        rule='Prefix text headers/cells with an apostrophe when starting with tab, CR or LF, '
             'or when the first non-whitespace character is =, +, - or @. '
             'Declared decimals and dates stay unchanged. The copy changes text; it does not '
             'round-trip to the original bytes or make claims about every spreadsheet reader.',
        escaped_cells=len(escaped), affected=escaped, csv_sha256=hashlib.sha256(raw).hexdigest())
    return dict(value, confirmation=hashlib.sha256(encoded(value).encode('utf-8')).hexdigest())


def export_csv(record, confirmation):
    if not isinstance(confirmation, str) or confirmation != export_preview(record)['confirmation']:
        raise OfficeError('Review the exact safe CSV export and use its confirmation hash.', 409)
    return _export(record)[0]
