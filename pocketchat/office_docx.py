"""Optional Word export; text is never interpreted as code, HTML or OOXML."""
import io
import re

from .office_report import FENCE, iter_blocks, table_cells
from .office_store import MAX_REPLY_BYTES, OfficeError, encoded, text_value

MAX_TABLE_COLUMNS = 8
MAX_TABLE_CELLS = 2048
ITEM = re.compile(r'^([-+*]|([0-9]{1,9})([.)]))[ \t]+(.*)$')


def _font(style, latin='Arial'):
    from docx.oxml.ns import qn
    from docx.shared import RGBColor
    style.font.name = latin
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in list(fonts.attrib):
        if key.lower().endswith('theme'):
            del fonts.attrib[key]
    for script in ('ascii', 'hAnsi', 'cs'):
        fonts.set(qn('w:' + script), latin)
    fonts.set(qn('w:eastAsia'), 'PingFang SC')


def _layout(doc):
    from docx.shared import Inches, Pt
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(0.8)
    section.left_margin = section.right_margin = Inches(0.9)
    section.header_distance = section.footer_distance = Inches(0.3)
    for name in ('Normal', 'Title', 'List Bullet', 'List Number', 'Header', 'Footer',
                 *('Heading ' + str(n) for n in range(1, 7))):
        style = doc.styles[name]
        _font(style)
        flow = style.paragraph_format
        heading = name == 'Title' or name.startswith('Heading ')
        flow.widow_control = True
        flow.keep_together = flow.keep_with_next = heading
        flow.line_spacing = 1.15
        flow.space_after = Pt(6)
    doc.styles['Normal'].font.size = Pt(11)
    for name, size in [('Title', 20), *[('Heading %d' % n, size)
                                      for n, size in enumerate((20, 16, 14, 12, 11, 11), 1)]]:
        doc.styles[name].font.size = Pt(size)
    for name in ('Header', 'Footer'):
        style = doc.styles[name]
        style.font.size = Pt(9)
        style.paragraph_format.line_spacing = 1.0
        style.paragraph_format.space_after = Pt(0)


def _page_furniture(doc):
    """Only the constant PAGE instruction is executable; titles are plain text."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    title = next((p.text for p in doc.paragraphs if p.style.name == 'Heading 1'
                  and p.text.strip()), 'Office report')
    title = ' '.join(title.split())
    if len(title) > 64:
        title = title[:63] + '…'
    section = doc.sections[0]
    section.header.paragraphs[0].add_run('PocketChat: ' + title)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run('Page ')
    begin, separator, end = [OxmlElement('w:fldChar') for _ in range(3)]
    for node, value in ((begin, 'begin'), (separator, 'separate'), (end, 'end')):
        node.set(qn('w:fldCharType'), value)
    begin.set(qn('w:dirty'), 'true')
    instruction = OxmlElement('w:instrText')
    instruction.set(qn('xml:space'), 'preserve')
    instruction.text = ' PAGE '
    for node in (begin, instruction, separator):
        footer.add_run()._r.append(node)
    footer.add_run('1')
    footer.add_run()._r.append(end)


def _inline(paragraph, text):
    for i, part in enumerate(re.split(r'\*\*(.*?)\*\*', text)):
        run = paragraph.add_run(part)
        run.bold = bool(i % 2)


class _Lists:
    """Native one-level numbering; explicit discontinuities start a new series."""
    def __init__(self, doc):
        self.numbering = doc.part.numbering_part.element
        self.abstracts = {}
        self.reset()

    def reset(self):
        self.current = self.previous = self.suffix = None

    def apply(self, paragraph, value, suffix):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        key = suffix if value is not None else 'bullet'
        if key not in self.abstracts:
            aid = max((int(e.get(qn('w:abstractNumId'))) for e in
                       self.numbering.findall(qn('w:abstractNum'))), default=-1) + 1
            abstract = OxmlElement('w:abstractNum')
            abstract.set(qn('w:abstractNumId'), str(aid))
            multi = OxmlElement('w:multiLevelType')
            multi.set(qn('w:val'), 'singleLevel')
            abstract.append(multi)
            level = OxmlElement('w:lvl')
            level.set(qn('w:ilvl'), '0')
            for name, val in [('start', '1'), ('numFmt', 'decimal' if value is not None else 'bullet'),
                              ('lvlText', '%1' + suffix if value is not None else '•'),
                              ('lvlJc', 'left')]:
                child = OxmlElement('w:' + name)
                child.set(qn('w:val'), val)
                level.append(child)
            props = OxmlElement('w:pPr')
            indent = OxmlElement('w:ind')
            indent.set(qn('w:left'), '720')
            indent.set(qn('w:hanging'), '360')
            props.append(indent)
            level.append(props)
            abstract.append(level)
            self.numbering.insert_element_before(abstract, 'w:num')
            self.abstracts[key] = aid
        if (self.current is None or self.suffix != key or
                (value is not None and value != self.previous + 1)):
            num = self.numbering.add_num(self.abstracts[key])
            if value is not None:
                num.add_lvlOverride(0).add_startOverride(value)
            self.current = num.numId
        props = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        props.get_or_add_ilvl().val = 0
        props.get_or_add_numId().val = self.current
        self.previous, self.suffix = value, key


def _table(doc, lines):
    """Validate the whole candidate before creating any Word table cells."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    rows = []
    for line in lines:
        if not table_cells(line):
            return False
        # Strip one optional boundary on each side; adjacent pipes are empty cells.
        raw = line.strip()
        if raw.startswith('|'):
            raw = raw[1:]
        if raw.endswith('|'):
            raw = raw[:-1]
        rows.append([cell.strip() for cell in raw.split('|')])
    columns = len(rows[0])
    if (not 2 <= columns <= MAX_TABLE_COLUMNS or
            any(len(row) != columns for row in rows) or
            (len(rows) - 1) * columns > MAX_TABLE_CELLS or
            any(not re.fullmatch(r':?-{3,}:?', cell) for cell in rows[1])):
        return False
    rule = rows.pop(1)
    alignments = [WD_ALIGN_PARAGRAPH.CENTER if c.startswith(':') and c.endswith(':')
                  else WD_ALIGN_PARAGRAPH.RIGHT if c.endswith(':')
                  else WD_ALIGN_PARAGRAPH.LEFT for c in rule]
    table = doc.add_table(rows=len(rows), cols=columns)
    table.autofit = False
    usable = doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin
    width = int(usable / columns)
    for column in table.columns:
        column.width = width
    total = table._tbl.tblPr.find(qn('w:tblW'))
    total.set(qn('w:type'), 'dxa')
    total.set(qn('w:w'), str(round(usable / 635)))
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        border = OxmlElement('w:' + edge)
        for name, val in [('val', 'single'), ('sz', '4'), ('color', 'D9D9D9')]:
            border.set(qn('w:' + name), val)
        borders.append(border)
    table._tbl.tblPr.append(borders)
    for index, (row, values) in enumerate(zip(table.rows, rows)):
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        if index == 0:
            row._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
        for cell, text, alignment in zip(row.cells, values, alignments):
            cell.width = width
            paragraph = cell.paragraphs[0]
            paragraph.alignment = alignment
            paragraph.paragraph_format.space_before = Pt(3)
            paragraph.paragraph_format.space_after = Pt(3)
            paragraph.paragraph_format.keep_with_next = index == 0
            _inline(paragraph, text)
            if index == 0:
                for run in paragraph.runs:
                    run.bold = True
                shading = OxmlElement('w:shd')
                shading.set(qn('w:fill'), 'F2F2F2')
                cell._tc.get_or_add_tcPr().append(shading)
    return True


def _export_blocks(content):
    """Keep an adjacent unsupported pipe row with its entire rejected table."""
    blocks = iter(iter_blocks(content))
    pending = next(blocks, None)
    while pending is not None:
        block, pending = pending, next(blocks, None)
        if block['kind'] == 'table':
            while pending is not None and '|' in pending['text'].splitlines()[0]:
                lines = pending['text'].splitlines(keepends=True)
                count = 0
                for line in lines:
                    if '|' not in line:
                        break
                    count += 1
                # Never reinterpret the remainder of a fence whose opener was a row.
                if pending['kind'] == 'code':
                    count = len(lines)
                block = dict(kind='literal', text=block['text'] + ''.join(lines[:count]))
                if count < len(lines):
                    pending = dict(pending, text=''.join(lines[count:]))
                    break
                pending = next(blocks, None)
        yield block


def _body(doc, content):
    from docx.enum.style import WD_STYLE_TYPE
    from docx.shared import Pt
    code = doc.styles.add_style('Report Code', WD_STYLE_TYPE.PARAGRAPH)
    code.base_style = doc.styles['Normal']
    _font(code, 'Courier New')
    code.font.size = Pt(10)
    code.paragraph_format.space_after = Pt(0)
    code.paragraph_format.widow_control = True
    code.paragraph_format.keep_together = code.paragraph_format.keep_with_next = False
    lists = _Lists(doc)
    after_heading = False
    for block in _export_blocks(content):
        kind, lines = block['kind'], block['text'].splitlines()
        if kind != 'list':
            lists.reset()
        if kind == 'table':
            if _table(doc, lines):
                continue
            for line in lines:
                doc.add_paragraph().add_run(line)
        elif kind == 'separator':
            for _ in lines:
                paragraph = doc.add_paragraph()
                if after_heading:
                    paragraph.paragraph_format.keep_with_next = True
            continue
        elif kind == 'literal':
            for line in lines:
                doc.add_paragraph().add_run(line)
        elif kind == 'code':
            marker = FENCE.match(lines[0]).group(1)
            closing = re.compile(r' {0,3}' + re.escape(marker[0]) + '{%d,}[ \t]*' % len(marker))
            closed = len(lines) > 1 and closing.fullmatch(lines[-1])
            for line in lines[1:-1] if closed else lines:
                doc.add_paragraph(style='Report Code').add_run(line)
        else:
            for line in lines:
                heading = re.match(r' {0,3}(#{1,6})(?:[ \t]+(.*)|$)', line) if kind == 'heading' else None
                item = ITEM.match(line) if kind == 'list' else None
                if heading:
                    paragraph, text = doc.add_heading(level=len(heading[1])), heading[2] or ''
                elif item:
                    number = int(item[2]) if item[2] is not None else None
                    paragraph = doc.add_paragraph(style='List Number' if number is not None else 'List Bullet')
                    lists.apply(paragraph, number, item[3])
                    text = item[4]
                else:
                    lists.reset()
                    paragraph, text = doc.add_paragraph(), line
                    if kind == 'list' or '|' in line:
                        paragraph.add_run(text)
                        continue
                _inline(paragraph, text)
        after_heading = kind == 'heading'


def _analysis_appendix(doc, item):
    """Use literal editable cells, splitting wide results without omissions."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    reference, document = item['reference'], item['document']
    doc.add_heading('Exact analysis [' + reference['citation'] + ']', level=2)
    doc.add_paragraph('Saved deterministic result; review its scope and rules alongside the report.')
    doc.add_paragraph('Analysis provenance: ' + encoded(reference))
    doc.add_paragraph('Calculation summary and rules: ' + encoded(document['summary']))
    headers, rows = document['table']['headers'], document['table']['rows']
    # Two identity columns plus at most six result columns fit the supported
    # eight-column Word layout. Every column and source row remains present.
    for offset in range(0, len(headers), MAX_TABLE_COLUMNS - 2):
        end = min(len(headers), offset + MAX_TABLE_COLUMNS - 2)
        doc.add_paragraph('Result columns %d–%d of %d' % (offset + 1, end, len(headers)))
        values = [['Result row', 'Source rows'] + headers[offset:end]]
        values += [[str(index), ', '.join(str(n) for n in row['source_rows'])] + row['values'][offset:end]
                   for index, row in enumerate(rows, 1)]
        table = doc.add_table(rows=len(values), cols=len(values[0]))
        table.autofit = False
        usable = doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin
        width = int(usable / len(values[0]))
        for column in table.columns:
            column.width = width
        for index, (row, cells) in enumerate(zip(table.rows, values)):
            if index == 0:
                row._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
            for cell, value in zip(row.cells, cells):
                cell.width = width
                paragraph = cell.paragraphs[0]
                paragraph.paragraph_format.space_after = Pt(3)
                paragraph.paragraph_format.keep_with_next = index == 0
                run = paragraph.add_run(value)
                run.bold = index == 0
                run.font.size = Pt(9)
                if index == 0:
                    shading = OxmlElement('w:shd')
                    shading.set(qn('w:fill'), 'F2F2F2')
                    cell._tc.get_or_add_tcPr().append(shading)
    # Canonical JSON also preserves CR/LF distinctions and exact empty strings
    # that native Word text normalizes visually. This is editable plain text.
    doc.add_paragraph('Exact result JSON (including value types and original line endings):')
    paragraph = doc.add_paragraph(encoded(document))
    for run in paragraph.runs:
        run.font.size = Pt(8)


def render_docx(content, sources, version_id=None, *, analyses=()):
    text_value(content, MAX_REPLY_BYTES, 'Report')
    try:
        from docx import Document
    except ImportError as exc:
        raise OfficeError('Word export requires the optional extra: pip install pocketchat[office]', 409) from exc
    sources = list(sources)
    analyses = list(analyses)
    # UTF-8 text storage admits these characters; DOCX XML cannot represent them.
    values = [content] + [str(source.get(field, '')) for source in sources
                          for field in ('name', 'citation', 'sha256')]
    if version_id is not None:
        values.append(str(version_id))
    values.extend(encoded(item) for item in analyses)
    if any('\ufffe' in value or '\uffff' in value for value in values):
        raise OfficeError('Word export cannot represent this saved text. '
                          'Export Markdown to preserve the original characters.', 409)
    doc = Document()
    _layout(doc)
    doc.core_properties.author = 'PocketChat'
    doc.core_properties.title = 'Office report'
    _body(doc, content)
    _page_furniture(doc)
    if sources:
        doc.add_heading('Source manifest', level=2)
        doc.add_paragraph('These are the supplied source versions, not an independent fact check.')
        for i, source in enumerate(sources, 1):
            doc.add_paragraph('[%s] %s\nSHA-256: %s' % (source.get('citation', 'S%d' % i), source['name'], source['sha256']))
    if version_id is not None:
        doc.core_properties.identifier = version_id
        doc.add_paragraph('Report version: ' + version_id)
    for item in analyses:
        _analysis_appendix(doc, item)
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue()
