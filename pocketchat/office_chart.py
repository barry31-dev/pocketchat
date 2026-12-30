"""Fixed, inert SVG views of frozen CSV analysis tables."""
from __future__ import annotations

from decimal import Context, Decimal, InvalidOperation, localcontext
from html import escape
import re

from .office_store import OfficeError

_DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z')
_SCALE = Context(prec=4224)
_LEFT, _RIGHT, _TOP, _BOTTOM = 92, 916, 74, 424


def _label(value):
    if not isinstance(value, str):
        raise OfficeError('CSV chart labels must be text.')
    if any(not (ord(c) in (9, 10, 13) or 32 <= ord(c) <= 0xD7FF or
                        0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
           for c in value):
        raise OfficeError('CSV chart label or unit contains a character unsupported by SVG XML.')
    # A literal carriage return is normalized by an XML parser. A character
    # reference retains the exact quoted CSV label and explicit unit instead.
    return escape(value, quote=True).replace('\r', '&#13;')


def _chart(document):
    if not isinstance(document, dict) or document.get('schema_version') != 'pocketchat-csv-analysis.v1':
        raise OfficeError('Select a saved CSV analysis for its chart.')
    frozen, table = document.get('input'), document.get('table')
    chart = frozen.get('chart') if isinstance(frozen, dict) else None
    if chart is None:
        raise OfficeError('This CSV analysis has no chart.')
    if (not isinstance(chart, dict) or set(chart) != {'kind', 'x', 'y', 'unit'} or
            not isinstance(chart['kind'], str) or chart['kind'] not in ('bar', 'line')):
        raise OfficeError('Invalid saved CSV chart fields.')
    if not isinstance(table, dict) or set(table) != {'headers', 'types', 'rows'}:
        raise OfficeError('Invalid saved CSV chart table.')
    headers, types, rows = table['headers'], table['types'], table['rows']
    if (not isinstance(headers, list) or not headers or not isinstance(types, list) or
            len(types) != len(headers) or not isinstance(rows, list)):
        raise OfficeError('Invalid saved CSV chart table.')
    for axis in ('x', 'y'):
        if type(chart[axis]) is not int or not 0 <= chart[axis] < len(types):
            raise OfficeError('CSV chart column index is invalid.')
    if types[chart['y']] != 'decimal':
        raise OfficeError('CSV chart y column must be declared decimal.')
    maximum = 30 if chart['kind'] == 'bar' else 500
    if len(rows) > maximum:
        raise OfficeError('CSV %s chart exceeds %d rows; explicitly filter or group the result.' %
                          (chart['kind'], maximum))
    _label(chart['unit'])
    if len(chart['unit'].encode('utf-8')) > 80:
        raise OfficeError('CSV chart unit exceeds 80 UTF-8 bytes.')
    _label(headers[chart['x']])
    _label(headers[chart['y']])
    numbers = []
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'values', 'source_rows'} or
                not isinstance(row['values'], list) or len(row['values']) != len(headers)):
            raise OfficeError('Invalid saved CSV chart row.')
        _label(row['values'][chart['x']])
        value = row['values'][chart['y']]
        if value == '':
            numbers.append(None)
            continue
        if not isinstance(value, str) or len(value) > 2112 or not _DECIMAL.fullmatch(value):
            raise OfficeError('CSV chart contains an invalid decimal cell.')
        try:
            number = Decimal(value)
        except InvalidOperation as exc:
            raise OfficeError('CSV chart contains an invalid decimal cell.') from exc
        if not number.is_finite():
            raise OfficeError('CSV chart contains an invalid decimal cell.')
        numbers.append(number)
    return chart, table, numbers


def _number(value):
    return '%.3f' % value


def render_chart(document):
    """Render the frozen chart using inert, fixed SVG elements only.

    X is always ordinal. Empty numeric cells retain their positions and break a
    line. Exact original labels and values appear in each mark's title; the
    saved result table remains the exact tabular alternative.
    """
    chart, table, numbers = _chart(document)
    rows, unit = table['rows'], chart['unit']
    present = [number for number in numbers if number is not None]
    low, high = min([Decimal(0)] + present), max([Decimal(0)] + present)
    if low == high:
        low, high = Decimal(-1), Decimal(1)
    count = len(rows)
    band = (_RIGHT - _LEFT) / max(count, 1)
    def x(index):
        return _LEFT + band * (index + 0.5)
    with localcontext(_SCALE):
        span = high - low
        def y(number):
            # Convert only a bounded normalized ratio. Converting tiny raw
            # Decimal values to float first would collapse a whole chart.
            ratio = (number - low) / span
            return _BOTTOM - float(ratio) * (_BOTTOM - _TOP)
        positions = [None if number is None else y(number) for number in numbers]
        zero = y(Decimal(0))
        scale_labels = [format(high, '.2E'), format(low, '.2E')]
    description = (
        'X uses ordinal row positions in the preserved result order. Full labels and exact numeric '
        'values are in each mark title and in the accompanying exact result table. Empty numeric '
        'cells leave gaps and are never replaced by zero. Axis numbers are display approximations. '
        'Unit: %s. X column: %s. Y column: %s.' %
        (unit if unit else '(not specified)', table['headers'][chart['x']], table['headers'][chart['y']]))
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="520" '
           'viewBox="0 0 960 520" role="img" aria-labelledby="chart-title chart-description">',
           '<title id="chart-title">CSV %s chart</title>' % chart['kind'],
           '<desc id="chart-description">%s</desc>' % _label(description),
           '<rect x="0" y="0" width="960" height="520" fill="#ffffff"/>',
           '<g font-family="sans-serif" font-size="13" fill="#1f2937">',
           '<text x="92" y="30" font-size="20">CSV %s chart</text>' % chart['kind'],
           '<text x="92" y="53">Unit: %s</text>' % _label(unit if unit else '(not specified)'),
           '<line x1="92" y1="74" x2="92" y2="424" stroke="#64748b"/>',
           '<line x1="92" y1="%s" x2="916" y2="%s" stroke="#64748b"/>' %
           (_number(zero), _number(zero)),
           '<text x="84" y="79" text-anchor="end">%s</text>' % _label(scale_labels[0]),
           '<text x="84" y="429" text-anchor="end">%s</text>' % _label(scale_labels[1]),
           '<text x="504" y="482" text-anchor="middle">Result row (ordinal)</text>',
           '<text x="504" y="505" text-anchor="middle">Full labels and exact values: mark titles and result table</text>']
    tick_step = max(1, (count + 9) // 10)
    for index in range(count):
        if index % tick_step == 0 or index == count - 1:
            svg.append('<text x="%s" y="447" text-anchor="middle">%d</text>' %
                       (_number(x(index)), index + 1))
    if chart['kind'] == 'line':
        segment = []
        for index, position in enumerate(positions + [None]):
            if position is None:
                if len(segment) > 1:
                    svg.append('<polyline points="%s" fill="none" stroke="#2563eb" stroke-width="2"/>' %
                               ' '.join(segment))
                segment = []
            else:
                segment.append('%s,%s' % (_number(x(index)), _number(position)))
    for index, (row, position) in enumerate(zip(rows, positions)):
        label, value = row['values'][chart['x']], row['values'][chart['y']]
        title = _label('Row %d: %s; %s: %s%s' % (index + 1, label,
            table['headers'][chart['y']], value if value else 'empty', (' ' + unit) if unit else ''))
        if position is None:
            svg.append('<g class="empty"><title>%s</title>'
                       '<text x="%s" y="466" text-anchor="middle" font-size="10">empty</text></g>' %
                       (title, _number(x(index))))
        elif chart['kind'] == 'bar':
            width = min(54, band * 0.72)
            svg.append('<rect class="bar" x="%s" y="%s" width="%s" height="%s" '
                       'fill="#2563eb"><title>%s</title></rect>' %
                       (_number(x(index) - width / 2), _number(min(zero, position)),
                        _number(width), _number(abs(zero - position)), title))
            if numbers[index] == 0:
                svg.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="#2563eb" stroke-width="2"/>' %
                           (_number(x(index) - width / 2), _number(zero),
                            _number(x(index) + width / 2), _number(zero)))
        else:
            svg.append('<circle class="point" cx="%s" cy="%s" r="3" fill="#2563eb">'
                       '<title>%s</title></circle>' % (_number(x(index)), _number(position), title))
    if not present:
        svg.append('<text x="504" y="249" text-anchor="middle">%s</text>' %
                   ('No numeric values' if rows else 'No rows'))
    svg.append('</g></svg>')
    return '\n'.join(svg).encode('utf-8')
