"""Deterministic bounded CSV transformations over an owned preview."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
import hashlib
import re

from .office_csv import MAX_CELL_CHARS, MAX_COLUMNS, MAX_ROWS
from .office_store import OfficeError, encoded

SCHEMA = 'pocketchat-csv-analysis.v1'
MAX_DOCUMENT_BYTES = 48 * 1024
MAX_STEPS = 8
MAX_SIGNIFICANT_DIGITS = 28
DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z')
DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}\Z')
# An input cell has at most 2,048 characters and no exponent. This precision
# covers exact aligned additions and the six-place rounding of bounded means,
# independently of the caller's decimal context. It is not an input allowance.
ARITHMETIC = Context(prec=MAX_CELL_CHARS * 2 + 128, rounding=ROUND_HALF_EVEN)
RULES = {
    'empty_cells': 'null',
    'null_comparisons': 'exclude null operands; use is_empty or not_empty',
    'text_comparison': 'case-sensitive, whitespace-sensitive Unicode code-point order',
    'text_contains': 'case-sensitive substring; an empty pattern matches nonempty text',
    'sort': 'stable, null-last in both directions; keys in declared order',
    'deduplicate': 'typed equality; keep the first row in current order',
    'group_order': 'first encounter; preserve the first displayed key',
    'lineage': 'original logical CSV rows, including the header in numbering',
    'decimal_syntax': 'plain ASCII decimal with optional sign; no exponent or whitespace',
    'decimal_significant_digits': MAX_SIGNIFICANT_DIGITS,
    'decimal_zero_significant_digits': 1,
    'decimal_trailing_digits': 'count all digits after the first nonzero digit',
    'decimal_accumulation': 'exact; refuse each intermediate sum above the precision limit',
    'numeric_empty_aggregate': 'valid count zero; sum and mean empty',
    'mean_decimal_places': 6,
    'mean_rounding': 'half-even; six-place padding is not an input precision allowance',
    'date_format': 'calendar-valid YYYY-MM-DD',
    'chart_x': 'ordinal positions in current row order; full labels in mark titles',
    'chart_empty_y': 'gap; never replaced by zero',
    'chart_unit': 'explicit; no inference',
}


@dataclass
class _Row:
    values: list
    typed: list
    source_rows: list


def _text(value, label, maximum=MAX_CELL_CHARS):
    if not isinstance(value, str):
        raise OfficeError('CSV %s must be text.' % label)
    try:
        value.encode('utf-8')
    except UnicodeError as exc:
        raise OfficeError('CSV %s must be valid UTF-8.' % label) from exc
    if len(value) > maximum or any(ord(c) < 32 and c not in '\n\r\t' for c in value):
        raise OfficeError('CSV %s exceeds its text limit or contains control characters.' % label)
    return value


def _shape(value, fields, label):
    if not isinstance(value, dict) or set(value) != fields:
        raise OfficeError('Invalid CSV %s fields.' % label)


def _index(value, width):
    if type(value) is not int or not 0 <= value < width:
        raise OfficeError('CSV column index must address a current result column.')
    return value


def _columns(value, width, empty=False):
    if not isinstance(value, list) or (not empty and not value) or len(value) > width:
        raise OfficeError('CSV columns must be a bounded list of distinct indexes.')
    for column in value:
        _index(column, width)
    if len(set(value)) != len(value):
        raise OfficeError('CSV columns must be distinct.')
    return list(value)


def _significant_digits(value):
    return 1 if value.is_zero() else len(value.as_tuple().digits)


def _parse(value, kind, location):
    if value == '':
        return None
    if kind == 'text':
        return value
    if kind == 'decimal':
        if not DECIMAL.fullmatch(value):
            raise OfficeError('CSV decimal is invalid at %s.' % location)
        try:
            number = Decimal(value)
        except InvalidOperation as exc:
            raise OfficeError('CSV decimal is invalid at %s.' % location) from exc
        if not number.is_finite() or _significant_digits(number) > MAX_SIGNIFICANT_DIGITS:
            raise OfficeError('CSV decimal exceeds 28 significant digits at %s.' % location)
        return number
    if not DATE.fullmatch(value):
        raise OfficeError('CSV date must be calendar-valid YYYY-MM-DD at %s.' % location)
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise OfficeError('CSV date must be calendar-valid YYYY-MM-DD at %s.' % location) from exc


def _preview(preview):
    if not isinstance(preview, dict):
        raise OfficeError('Select an owned CSV preview.')
    if preview.get('schema_version') != 'pocketchat-csv-preview.v1':
        raise OfficeError('Unsupported CSV preview schema version.')
    source, selection = preview.get('source'), preview.get('selection')
    headers, rows = preview.get('headers'), preview.get('rows')
    if not isinstance(source, dict) or not source or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in source.items()):
        raise OfficeError('Invalid CSV source identity.')
    for value in source.values():
        _text(value, 'source identity')
    _shape(selection, {'columns', 'row_start', 'row_end'}, 'selection')
    if not isinstance(headers, list) or not 1 <= len(headers) <= MAX_COLUMNS:
        raise OfficeError('CSV input requires between one and 32 selected columns.')
    for header in headers:
        _text(header, 'header')
        if not header.strip():
            raise OfficeError('CSV input headers must not be empty.')
    if len(set(headers)) != len(headers):
        raise OfficeError('CSV input headers must be distinct.')
    columns = _columns(selection['columns'], MAX_COLUMNS)
    if len(columns) != len(headers):
        raise OfficeError('CSV selection does not match its headers.')
    start, end = selection['row_start'], selection['row_end']
    if (type(start) is not int or type(end) is not int or
            not (1 <= start <= end <= MAX_ROWS or start == 1 and end == 0)):
        raise OfficeError('CSV selection requires an inclusive data-row range.')
    if not isinstance(rows, list) or len(rows) != max(0, end - start + 1):
        raise OfficeError('CSV preview rows do not match the selected range.')
    for offset, row in enumerate(rows):
        _shape(row, {'row_number', 'values'}, 'preview row')
        if type(row['row_number']) is not int or row['row_number'] != start + offset + 1:
            raise OfficeError('CSV preview has invalid original logical row numbers.')
        if not isinstance(row['values'], list) or len(row['values']) != len(headers):
            raise OfficeError('CSV preview row width does not match the header.')
        for index, value in enumerate(row['values']):
            _text(value, 'cell at row %d, column %d' % (row['row_number'], columns[index] + 1))
    return list(headers), rows, columns


def _group_schema(headers, types, columns, value_column):
    return ([('Group: ' + headers[c]) for c in columns] + ['Rows'] +
            (['Valid numbers', 'Sum', 'Mean'] if value_column is not None else []),
            [types[c] for c in columns] + ['decimal'] * (4 if value_column is not None else 1))


def _recipe(options, headers):
    _shape(options, {'types', 'steps', 'chart'}, 'analysis option')
    types, steps = options['types'], options['steps']
    if (not isinstance(types, list) or len(types) != len(headers) or
            any(not isinstance(t, str) or t not in ('text', 'decimal', 'date') for t in types)):
        raise OfficeError('Declare one text, decimal or date type per selected CSV column.')
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise OfficeError('CSV analysis allows at most eight steps.')
    current_headers, current_types = list(headers), list(types)
    prepared = []
    for ordinal, step in enumerate(steps, 1):
        if not isinstance(step, dict) or not isinstance(step.get('op'), str):
            raise OfficeError('Invalid CSV analysis step.')
        operation = step['op']
        width = len(current_types)
        if operation == 'filter':
            comparison = step.get('comparison')
            if not isinstance(comparison, str) or comparison not in (
                    'eq', 'ne', 'lt', 'le', 'gt', 'ge', 'contains', 'is_empty', 'not_empty'):
                raise OfficeError('Unknown CSV filter comparison.')
            empty = comparison in ('is_empty', 'not_empty')
            _shape(step, {'op', 'column', 'comparison'} | (set() if empty else {'value'}),
                   'filter step')
            column = _index(step['column'], width)
            kind = current_types[column]
            if comparison == 'contains' and kind != 'text':
                raise OfficeError('CSV contains comparison requires a text column.')
            value = None
            if not empty:
                _text(step['value'], 'filter value')
                value = (step['value'] if comparison == 'contains' else
                         _parse(step['value'], kind, 'filter step %d' % ordinal))
            prepared.append((step, value))
        elif operation == 'sort':
            _shape(step, {'op', 'columns'}, 'sort step')
            keys = step['columns']
            if not isinstance(keys, list) or not 1 <= len(keys) <= width:
                raise OfficeError('CSV sort requires at least one distinct column key.')
            columns = []
            for key in keys:
                _shape(key, {'column', 'descending'}, 'sort key')
                columns.append(_index(key['column'], width))
                if type(key['descending']) is not bool:
                    raise OfficeError('CSV sort direction must be a boolean.')
            if len(set(columns)) != len(columns):
                raise OfficeError('CSV sort columns must be distinct.')
            prepared.append((step, None))
        elif operation == 'deduplicate':
            _shape(step, {'op', 'columns'}, 'deduplicate step')
            _columns(step['columns'], width)
            prepared.append((step, None))
        elif operation == 'group':
            _shape(step, {'op', 'columns', 'value_column'}, 'group step')
            columns = _columns(step['columns'], width, empty=True)
            value_column = step['value_column']
            if value_column is not None:
                _index(value_column, width)
                if current_types[value_column] != 'decimal':
                    raise OfficeError('CSV numeric grouping requires a declared decimal value column.')
            current_headers, current_types = _group_schema(
                current_headers, current_types, columns, value_column)
            prepared.append((step, None))
        else:
            raise OfficeError('Unknown CSV analysis operation.')
    chart = options['chart']
    if chart is not None:
        _shape(chart, {'kind', 'x', 'y', 'unit'}, 'chart')
        if not isinstance(chart['kind'], str) or chart['kind'] not in ('bar', 'line'):
            raise OfficeError('CSV chart kind must be bar or line.')
        _index(chart['x'], len(current_types))
        _index(chart['y'], len(current_types))
        if current_types[chart['y']] != 'decimal':
            raise OfficeError('CSV chart y column must be declared decimal.')
        _text(chart['unit'], 'chart unit')
        if len(chart['unit'].encode('utf-8')) > 80:
            raise OfficeError('CSV chart unit exceeds 80 UTF-8 bytes.')
    return prepared


def _matches(value, comparison, reference):
    if comparison == 'is_empty':
        return value is None
    if comparison == 'not_empty':
        return value is not None
    if value is None or reference is None:
        return False
    if comparison == 'contains':
        return reference in value
    if comparison == 'eq':
        return value == reference
    if comparison == 'ne':
        return value != reference
    if comparison == 'lt':
        return value < reference
    if comparison == 'le':
        return value <= reference
    if comparison == 'gt':
        return value > reference
    return value >= reference


def _group(rows, headers, types, step):
    columns, value_column = step['columns'], step['value_column']
    groups = {}
    if not columns:
        groups[()] = []
    for row in rows:
        key = tuple(row.typed[c] for c in columns)
        groups.setdefault(key, []).append(row)
    result = []
    for members in groups.values():
        values = [members[0].values[c] for c in columns]
        typed = [members[0].typed[c] for c in columns]
        count = len(members)
        values.append(str(count))
        typed.append(Decimal(count))
        if value_column is not None:
            numbers = [row.typed[value_column] for row in members if row.typed[value_column] is not None]
            total = Decimal(0)
            for number in numbers:
                total += number
                if _significant_digits(total) > MAX_SIGNIFICANT_DIGITS:
                    raise OfficeError('CSV accumulation exceeds 28 significant digits; no result was saved.')
            mean = (total / Decimal(len(numbers))).quantize(Decimal('0.000001'),
                rounding=ROUND_HALF_EVEN) if numbers else None
            values.extend([str(len(numbers)), format(total, 'f') if numbers else '',
                           format(mean, 'f') if mean is not None else ''])
            # Six-place mean formatting is display padding, not additional
            # arithmetic significance. The surrounding wide context makes this
            # normalization exact; original inputs and sums keep their scale.
            typed.extend([Decimal(len(numbers)), total if numbers else None,
                          mean.normalize() if mean is not None else None])
        result.append(_Row(values, typed, [original for row in members for original in row.source_rows]))
    headers, types = _group_schema(headers, types, columns, value_column)
    return result, headers, types


def _xml_text(value):
    # XML 1.0 cannot represent these two otherwise valid UTF-8 code points.
    if any(c in '\ufffe\uffff' for c in value):
        raise OfficeError('CSV chart label or unit contains a character unsupported by SVG XML.')


def analyze(preview, options):
    """Validate every input and fixed step, then return one complete frozen result.

    No store, provider, filesystem or mutable input is accessed. Refusals return no
    partial document. Original display strings survive typed comparisons.
    """
    headers, source_rows, columns = _preview(preview)
    prepared = _recipe(options, headers)
    types = list(options['types'])
    rows = [_Row(list(row['values']), [_parse(value, types[column], 'row %d, column %d' %
            (row['row_number'], columns[column] + 1)) for column, value in enumerate(row['values'])],
            [row['row_number']]) for row in source_rows]
    summaries, filtered, deduplicated = [], 0, 0
    with localcontext(ARITHMETIC):
        for step, reference in prepared:
            before = len(rows)
            operation = step['op']
            if operation == 'filter':
                rows = [row for row in rows if _matches(row.typed[step['column']],
                                                        step['comparison'], reference)]
                filtered += before - len(rows)
            elif operation == 'sort':
                for key in reversed(step['columns']):
                    column = key['column']
                    present = [row for row in rows if row.typed[column] is not None]
                    missing = [row for row in rows if row.typed[column] is None]
                    rows = sorted(present, key=lambda row: row.typed[column],
                                  reverse=key['descending']) + missing
            elif operation == 'deduplicate':
                retained, seen = [], set()
                for row in rows:
                    key = tuple(row.typed[c] for c in step['columns'])
                    if key not in seen:
                        retained.append(row)
                        seen.add(key)
                rows = retained
                deduplicated += before - len(rows)
            else:
                rows, headers, types = _group(rows, headers, types, step)
            summaries.append(dict(op=operation, before=before, after=len(rows)))
    chart = options['chart']
    if chart is not None:
        maximum = 30 if chart['kind'] == 'bar' else 500
        if len(rows) > maximum:
            raise OfficeError('CSV %s chart exceeds %d rows; explicitly filter or group the result.' %
                              (chart['kind'], maximum))
        for label in [headers[chart['x']], headers[chart['y']], chart['unit']]:
            _xml_text(label)
        for row in rows:
            _xml_text(row.values[chart['x']])
    frozen = dict(source=deepcopy(preview['source']), selection=deepcopy(preview['selection']),
                  types=list(options['types']), steps=deepcopy(options['steps']), chart=deepcopy(chart))
    table = dict(headers=headers, types=types,
                 rows=[dict(values=row.values, source_rows=row.source_rows) for row in rows])
    summary = dict(input_rows=len(source_rows), output_rows=len(rows), filtered_rows=filtered,
                   deduplicated_rows=deduplicated, steps=summaries, rules=deepcopy(RULES))
    document = dict(schema_version=SCHEMA, input=frozen,
        input_sha256=hashlib.sha256(encoded(frozen).encode('utf-8')).hexdigest(),
        table=table, summary=summary,
        output_sha256=hashlib.sha256(encoded(dict(table=table, summary=summary)).encode('utf-8')).hexdigest())
    if len(encoded(document).encode('utf-8')) > MAX_DOCUMENT_BYTES:
        raise OfficeError('CSV analysis exceeds the 48 KiB result limit; no result was saved.', 413)
    return document
