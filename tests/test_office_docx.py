"""Real DOCX bytes preserve report text and independently recorded sources."""
import importlib.util
import io
import unittest
import zipfile
from unittest.mock import patch
from pocketchat.office_docx import render_docx
from pocketchat.office_store import OfficeError


class DocxTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('docx'), 'optional office extra not installed')
    def test_unmatched_bold_markers_remain_literal_in_each_paragraph(self):
        from docx import Document
        cases = [
            ('An unmatched **marker stays.', 'An unmatched **marker stays.', 'Normal'),
            ('x ** y', 'x ** y', 'Normal'),
            ('## Heading **open', 'Heading **open', 'Heading 2'),
            ('- Item **open', 'Item **open', 'List Bullet'),
            ('First **open\nSecond **open', 'First **open\nSecond **open', 'Normal'),
        ]
        for content, expected, style in cases:
            with self.subTest(content=content):
                document = Document(io.BytesIO(render_docx(content, [])))
                self.assertEqual('\n'.join(p.text for p in document.paragraphs), expected)
                self.assertTrue(all(p.style.name == style for p in document.paragraphs))
                self.assertTrue(all(not run.bold for p in document.paragraphs for run in p.runs))

    @unittest.skipUnless(importlib.util.find_spec('docx'), 'optional office extra not installed')
    def test_complete_bold_spans_leave_unmatched_tail_unformatted(self):
        from docx import Document
        document = Document(io.BytesIO(render_docx('**Bold** and **again** then **open', [])))
        paragraph = document.paragraphs[0]
        self.assertEqual(paragraph.text, 'Bold and again then **open')
        self.assertEqual([(run.text, run.bold) for run in paragraph.runs if run.text],
                         [('Bold', True), (' and ', False), ('again', True), (' then **open', False)])

    @unittest.skipUnless(importlib.util.find_spec('docx'), 'optional office extra not installed')
    def test_report_is_readable_docx_and_has_source_manifest(self):
        from docx import Document
        data = render_docx('# Weekly report\n\n## Results\nRevenue: **12** [S1]\n- Follow up', [dict(name='notes.txt', sha256='a'*64)])
        document = Document(io.BytesIO(data))
        text = '\n'.join(p.text for p in document.paragraphs)
        self.assertIn('Revenue: 12 [S1]', text)
        self.assertIn('notes.txt', text)
        self.assertIn('a'*64, text)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIn('word/document.xml', z.namelist())

    def test_missing_dependency_is_a_typed_refusal(self):
        with patch.dict('sys.modules', {'docx': None}), self.assertRaises(OfficeError):
            render_docx('Report', [])


@unittest.skipUnless(importlib.util.find_spec('docx'), 'optional office extra not installed')
class StructuredDocxTests(unittest.TestCase):
    def document(self, content, sources=None, version=None):
        from docx import Document
        return Document(io.BytesIO(render_docx(content, sources or [], version)))

    def test_rectangular_table_is_native_aligned_and_has_repeating_header(self):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml.ns import qn
        doc = self.document('# Weekly 周报 [S1]\n\n| Item | Value | Status |\n'
                            '| :--- | ---: | :---: |\n| 客户 | **12** [S1] | Done |\n'
                            '| Empty | | Pending |\n\nAfter the table.')
        self.assertEqual(len(doc.tables), 1)
        table = doc.tables[0]
        self.assertEqual([[c.text for c in row.cells] for row in table.rows],
                         [['Item', 'Value', 'Status'], ['客户', '12 [S1]', 'Done'],
                          ['Empty', '', 'Pending']])
        self.assertTrue(table.rows[0]._tr.xpath('./w:trPr/w:tblHeader'))
        self.assertTrue(all(r.bold for c in table.rows[0].cells for r in c.paragraphs[0].runs))
        for row in table.rows:
            self.assertEqual([c.paragraphs[0].alignment for c in row.cells],
                             [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT,
                              WD_ALIGN_PARAGRAPH.CENTER])
        section = doc.sections[0]
        usable = section.page_width - section.left_margin - section.right_margin
        self.assertLessEqual(sum(c.width for c in table.columns), usable + 635)
        self.assertEqual(table._tbl.tblPr.find(qn('w:tblLayout')).get(qn('w:type')), 'fixed')
        self.assertIn('After the table.', [p.text for p in doc.paragraphs])
        self.assertNotIn('| Item | Value | Status |', [p.text for p in doc.paragraphs])

    def test_flat_lists_have_native_numbering_and_explicit_start_restart_suffix(self):
        from docx.oxml.ns import qn
        doc = self.document('4. First [S1]\n5. Second\n1. Restart\n7) Parenthesis\n'
                            '+ Bullet one\n* Bullet two\n  - Nested stays literal\nContinuation stays literal')
        self.assertEqual([p.text for p in doc.paragraphs],
                         ['First [S1]', 'Second', 'Restart', 'Parenthesis',
                          'Bullet one', 'Bullet two', '  - Nested stays literal',
                          'Continuation stays literal'])
        numbered = doc.paragraphs[:6]
        numbers = doc.part.numbering_part.element
        entries = []
        for paragraph in numbered:
            num = paragraph._p.find('./' + qn('w:pPr') + '/' + qn('w:numPr'))
            self.assertIsNotNone(num)
            num_id = num.find(qn('w:numId')).get(qn('w:val'))
            actual = numbers.xpath('./w:num[@w:numId="' + num_id + '"]')[0]
            abstract_id = actual.find(qn('w:abstractNumId')).get(qn('w:val'))
            abstract = numbers.xpath('./w:abstractNum[@w:abstractNumId="' + abstract_id + '"]')[0]
            level = abstract.find(qn('w:lvl'))
            start = actual.find('./' + qn('w:lvlOverride') + '/' + qn('w:startOverride'))
            entries.append((num_id, level.find(qn('w:numFmt')).get(qn('w:val')),
                            level.find(qn('w:lvlText')).get(qn('w:val')),
                            int(start.get(qn('w:val'))) if start is not None else 1))
        self.assertEqual(entries[0], entries[1])
        self.assertEqual([e[1:] for e in entries[:4]],
                         [('decimal', '%1.', 4), ('decimal', '%1.', 4),
                          ('decimal', '%1.', 1), ('decimal', '%1)', 7)])
        self.assertNotEqual(entries[0][0], entries[2][0])
        self.assertEqual([e[1] for e in entries[4:]], ['bullet', 'bullet'])
        self.assertTrue(all(p.style.name == 'Normal' for p in doc.paragraphs[6:]))

    def test_closed_fences_are_literal_code_without_nested_interpretation(self):
        content = ('````markdown\r\n# Literal **heading**\r\n- Literal bullet\r\n'
                   '| A | B |\r\n| --- | --- |\r\n  中文 [S1] <script>inert</script>\r\n'
                   '```\r\n\r\n````\r\n### Actual heading')
        doc = self.document(content)
        code = doc.paragraphs[:-1]
        self.assertEqual([p.text for p in code], ['# Literal **heading**', '- Literal bullet',
                         '| A | B |', '| --- | --- |',
                         '  中文 [S1] <script>inert</script>', '```', ''])
        self.assertFalse(doc.tables)
        self.assertTrue(all(p.style.name == 'Report Code' for p in code))
        self.assertTrue(all(not r.bold for p in code for r in p.runs))
        self.assertEqual(doc.paragraphs[-1].style.name, 'Heading 3')
        self.assertEqual(doc.paragraphs[-1].text, 'Actual heading')

    def test_tilde_fence_and_unclosed_fence_preserve_literal_content(self):
        closed = self.document('~~~text\n**no bold**\n~~~')
        self.assertEqual([p.text for p in closed.paragraphs], ['**no bold**'])
        self.assertFalse(any(r.bold for p in closed.paragraphs for r in p.runs))
        raw = '```unfinished\n# Not heading\n**not bold**\n'
        unclosed = self.document(raw)
        self.assertEqual([p.text for p in unclosed.paragraphs], raw.splitlines())
        self.assertTrue(all(p.style.name == 'Report Code' for p in unclosed.paragraphs))

    def test_all_heading_levels_and_unsupported_tables_remain_complete(self):
        content = '\n'.join('#' * n + ' Heading ' + str(n) for n in range(1, 7))
        doc = self.document(content)
        self.assertEqual([p.style.name for p in doc.paragraphs],
                         ['Heading ' + str(n) for n in range(1, 7)])
        cases = [
            '| A | B |\n| --- | --- |\n| one | two | extra |',
            '| A | B |\n| --- | --- |\n| missing |',
            r'| A \| escaped | B |' + '\n| --- | --- |\n| one | two |',
            '| `a|b` | B |\n| --- | --- |\n| one | two |',
            '| ' + ' | '.join('C' + str(i) for i in range(9)) + ' |\n' +
            '| ' + ' | '.join(['---'] * 9) + ' |\n' +
            '| ' + ' | '.join(['cell'] * 9) + ' |',
            '| A | B |\n| --- | --- |\n' + '| keep | every cell |\n' * 1024,
        ]
        for raw in cases:
            with self.subTest(raw_prefix=raw[:40], size=len(raw)):
                doc = self.document(raw)
                self.assertFalse(doc.tables)
                self.assertEqual([p.text for p in doc.paragraphs], raw.splitlines())

    def test_table_cell_boundary_and_inspection_budget_do_not_disable_export(self):
        raw = '| A | B |\n| --- | --- |\n' + '| one | two |\n' * 1023
        doc = self.document(raw)
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual(len(doc.tables[0].rows), 1024)
        many = self.document('# H\n\n' * 1025)
        self.assertEqual(sum(p.style.name == 'Heading 1' for p in many.paragraphs), 1025)

    def test_edge_empty_cells_are_counted_without_silently_dropping_extra_cells(self):
        doc = self.document('| A | B |\n| --- | --- |\n|| one |\n| two ||')
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual([[c.text for c in r.cells] for r in doc.tables[0].rows],
                         [['A', 'B'], ['', 'one'], ['two', '']])
        raw = '| A | B |\n| --- | --- |\n|| one | two ||'
        doc = self.document(raw)
        self.assertFalse(doc.tables)
        self.assertEqual([p.text for p in doc.paragraphs], raw.splitlines())

    def test_unsupported_table_tail_preserves_literal_rows_of_every_block_kind(self):
        candidates = [
            '- `a|b` | **keep**',
            r'# A \| B | **keep**',
            '4) `a|b` | **keep**',
            '```a|b\n# Code **keep**\n```',
        ]
        for tail in candidates:
            with self.subTest(tail=tail):
                raw = '| A | B |\n| --- | --- |\n' + tail
                doc = self.document(raw + '\n\n# Separate heading')
                self.assertFalse(doc.tables)
                self.assertEqual([p.text for p in doc.paragraphs[:-2]], raw.splitlines())
                self.assertTrue(all(p.style.name == 'Normal' and not any(r.bold for r in p.runs)
                                    for p in doc.paragraphs[:-2]))
                self.assertEqual(doc.paragraphs[-1].style.name, 'Heading 1')
        doc = self.document('| A | B |\n| --- | --- |\n- `a|b` | **keep**\n- Next **bold**')
        self.assertFalse(doc.tables)
        self.assertEqual(doc.paragraphs[-1].text, 'Next bold')
        self.assertEqual(doc.paragraphs[-1].style.name, 'List Bullet')

    def test_delimiter_cells_are_revalidated_after_exact_boundary_splitting(self):
        raw = '|| A | B ||\n|| --- | --- ||\n|| one | two ||'
        doc = self.document(raw)
        self.assertFalse(doc.tables)
        self.assertEqual([p.text for p in doc.paragraphs], raw.splitlines())

    def test_unsupported_link_html_and_source_metadata_create_no_active_content(self):
        from docx.oxml.ns import qn
        raw = '<script>inert</script>\n![image](file:///untrusted)\n[link](https://invalid.test)'
        sources = [dict(name='**Literal** <source>.md', sha256='a'*64, citation='S8')]
        doc = self.document(raw, sources, 'f'*32)
        self.assertEqual([p.text for p in doc.paragraphs[:3]], raw.splitlines())
        self.assertEqual(doc.core_properties.identifier, 'f'*32)
        self.assertIn('[S8] **Literal** <source>.md\nSHA-256: ' + 'a'*64,
                      [p.text for p in doc.paragraphs])
        self.assertFalse(doc.element.findall('.//' + qn('w:fldSimple')))
        for part in doc.part.package.parts:
            self.assertFalse(any(rel.is_external for rel in part.rels.values()))
