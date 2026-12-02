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
