"""Known answers for the deterministic CSV engine and fixed chart renderer."""
from copy import deepcopy
from decimal import localcontext
import hashlib
import math
import re
import unittest
import xml.etree.ElementTree as ET

from pocketchat.office_analysis import analyze
from pocketchat.office_chart import render_chart
from pocketchat.office_csv import parse_csv
from pocketchat.office_store import OfficeError, encoded


def preview(text, columns=None, start=1, end=None):
    headers, rows, bom = parse_csv(text)
    columns = list(range(len(headers))) if columns is None else columns
    end = len(rows) if end is None else end
    return dict(schema_version='pocketchat-csv-preview.v1',
        source=dict(id='source-1', conversation_id='conversation-1', name='fixture.csv',
                    sha256=hashlib.sha256(text.encode()).hexdigest(), citation='S1'),
        selection=dict(columns=columns, row_start=start, row_end=end), bom=bom,
        total_rows=len(rows), total_columns=len(headers),
        headers=[headers[c] for c in columns], types=['text'] * len(columns),
        rows=[dict(row_number=i + 2, values=[row[c] for c in columns])
              for i, row in enumerate(rows) if start - 1 <= i < end])


def options(types, steps=None, chart=None):
    return dict(types=types, steps=[] if steps is None else steps, chart=chart)


def group(columns, value_column=None):
    return dict(op='group', columns=columns, value_column=value_column)


class CsvAnalysisTests(unittest.TestCase):
    def test_preview_requires_the_supported_schema_version(self):
        source = preview('N\n1')
        for version in [None, 'pocketchat-csv-preview.v2', 'pocketchat-csv-analysis.v1', 1]:
            with self.subTest(version=version), self.assertRaises(OfficeError):
                analyze(dict(source, schema_version=version), options(['decimal']))
        del source['schema_version']
        with self.assertRaises(OfficeError):
            analyze(source, options(['decimal']))

    def test_t01_first_row_dedup_group_known_answers(self):
        source = preview('Team,Amount\nA,10.10\nA,20.20\nB,5.00\nB,\nA,10.10\nB,15.00\n')
        steps = [dict(op='deduplicate', columns=[0, 1]), group([0], 1)]
        result = analyze(source, options(['text', 'decimal'], steps))
        self.assertEqual(result['table'], dict(
            headers=['Group: Team', 'Rows', 'Valid numbers', 'Sum', 'Mean'],
            types=['text', 'decimal', 'decimal', 'decimal', 'decimal'],
            rows=[dict(values=['A', '2', '2', '30.30', '15.150000'], source_rows=[2, 3]),
                  dict(values=['B', '3', '2', '20.00', '10.000000'], source_rows=[4, 5, 7])]))
        self.assertEqual(result['summary']['input_rows'], 6)
        self.assertEqual(result['summary']['output_rows'], 2)
        self.assertEqual(result['summary']['deduplicated_rows'], 1)
        self.assertEqual(result['summary']['filtered_rows'], 0)
        self.assertEqual(result['summary']['steps'], [
            dict(op='deduplicate', before=6, after=5), dict(op='group', before=5, after=2)])
        whole = analyze(source, options(['text', 'decimal'], [steps[0], group([], 1)]))
        self.assertEqual(whole['table']['rows'][0]['values'], ['5', '4', '50.30', '12.575000'])

    def test_exact_document_digests_and_inputs_are_copied(self):
        source = preview('ID,Amount\n001,10.10\n002,-2\n')
        recipe = options(['text', 'decimal'])
        original = deepcopy((source, recipe))
        result = analyze(source, recipe)
        self.assertEqual(set(result), {'schema_version', 'input', 'input_sha256',
                                     'table', 'summary', 'output_sha256'})
        self.assertEqual(result['schema_version'], 'pocketchat-csv-analysis.v1')
        self.assertEqual(result['input'], dict(source=source['source'],
            selection=source['selection'], **recipe))
        self.assertEqual(result['input_sha256'],
                         hashlib.sha256(encoded(result['input']).encode()).hexdigest())
        self.assertEqual(result['output_sha256'], hashlib.sha256(encoded(dict(
            table=result['table'], summary=result['summary'])).encode()).hexdigest())
        self.assertEqual((source, recipe), original)
        self.assertEqual(analyze(source, recipe), result)
        source['source']['name'] = 'changed.csv'
        source['selection']['columns'][0] = 1
        recipe['types'][0] = 'date'
        self.assertEqual(result['input']['source']['name'], 'fixture.csv')
        self.assertEqual(result['input']['selection']['columns'], [0, 1])
        self.assertEqual(result['input']['types'], ['text', 'decimal'])

    def test_all_declared_inputs_validate_before_a_filter_can_remove_them(self):
        source = preview('ID,Unused,Amount\n001,x,1.00\n002,y,PRIVATE\n', [2, 0], 2, 2)
        recipe = options(['decimal', 'text'], [dict(op='filter', column=1,
            comparison='eq', value='no match')])
        with self.assertRaises(OfficeError) as caught:
            analyze(source, recipe)
        self.assertIn('row 3, column 3', str(caught.exception))
        self.assertNotIn('PRIVATE', str(caught.exception))

    def test_sort_is_stable_multikey_and_null_last_even_descending(self):
        source = preview('ID,Team,Amount\none,A,2\ntwo,A,2.0\nthree,A,\nfour,B,4\nfive,B,1\nsix,,9\n')
        recipe = options(['text', 'text', 'decimal'], [dict(op='sort', columns=[
            dict(column=1, descending=True), dict(column=2, descending=True)])])
        result = analyze(source, recipe)
        self.assertEqual([r['values'][0] for r in result['table']['rows']],
                         ['four', 'five', 'one', 'two', 'three', 'six'])
        self.assertEqual([r['source_rows'] for r in result['table']['rows']],
                         [[5], [6], [2], [3], [4], [7]])

    def test_text_and_typed_dedup_use_exact_distinct_rules_and_keep_first(self):
        source = preview('ID,Value\n001,1.00\n1,1\n001,1.0\n 001,1\n001,\n001,\n')
        result = analyze(source, options(['text', 'decimal'],
            [dict(op='deduplicate', columns=[0, 1])]))
        self.assertEqual([r['values'] for r in result['table']['rows']],
                         [['001', '1.00'], ['1', '1'], [' 001', '1'], ['001', '']])
        self.assertEqual([r['source_rows'] for r in result['table']['rows']],
                         [[2], [3], [5], [6]])
        ordered = analyze(preview('Name\na\nA\n a\na \n'), options(['text'],
            [dict(op='sort', columns=[dict(column=0, descending=False)])]))
        self.assertEqual([r['values'][0] for r in ordered['table']['rows']],
                         [' a', 'A', 'a', 'a '])

    def test_filter_nulls_and_typed_comparisons(self):
        source = preview('ID,Amount,Date\n001,,2024-02-29\n002,2.00,2024-03-01\n003,10,2023-12-31\n')
        for comparison, value, expected in [('eq', '2', ['002']), ('ne', '2', ['003']),
                ('lt', '3', ['002']), ('le', '2', ['002']),
                ('gt', '2', ['003']), ('ge', '10', ['003'])]:
            with self.subTest(comparison=comparison):
                result = analyze(source, options(['text', 'decimal', 'date'],
                    [dict(op='filter', column=1, comparison=comparison, value=value)]))
                self.assertEqual([r['values'][0] for r in result['table']['rows']], expected)
                self.assertEqual(result['summary']['filtered_rows'], 3 - len(expected))
        for comparison, expected in [('is_empty', ['001']), ('not_empty', ['002', '003'])]:
            result = analyze(source, options(['text', 'decimal', 'date'],
                [dict(op='filter', column=1, comparison=comparison)]))
            self.assertEqual([r['values'][0] for r in result['table']['rows']], expected)
        result = analyze(source, options(['text', 'decimal', 'date'],
            [dict(op='filter', column=2, comparison='lt', value='2024-03-01')]))
        self.assertEqual([r['values'][0] for r in result['table']['rows']], ['001', '003'])
        result = analyze(preview('Text\nAda\nada\n Ada \n'), options(['text'],
            [dict(op='filter', column=0, comparison='contains', value='Ada')]))
        self.assertEqual([r['values'][0] for r in result['table']['rows']], ['Ada', ' Ada '])

    def test_empty_comparison_operands_require_explicit_null_checks(self):
        source = preview('Text,N\n,\na,1\n')
        for column in [0, 1]:
            for comparison in ['eq', 'ne', 'lt', 'le', 'gt', 'ge']:
                with self.subTest(column=column, comparison=comparison):
                    result = analyze(source, options(['text', 'decimal'], [dict(
                        op='filter', column=column, comparison=comparison, value='')]))
                    self.assertEqual(result['table']['rows'], [])
        result = analyze(source, options(['text', 'decimal'], [dict(
            op='filter', column=0, comparison='contains', value='')]))
        self.assertEqual(result['table']['rows'], [dict(values=['a', '1'], source_rows=[3])])

    def test_entire_recipe_is_validated_before_any_step_executes(self):
        source = preview('N\n9999999999999999999999999999\n1')
        with self.assertRaises(OfficeError) as caught:
            analyze(source, options(['decimal'], [group([], 0), dict(op='unknown')]))
        self.assertIn('Unknown CSV analysis operation', str(caught.exception))

    def test_group_empty_tables_null_keys_and_numeric_count(self):
        source = preview('Team,Amount\n')
        whole = analyze(source, options(['text', 'decimal'], [group([], 1)]))
        self.assertEqual(whole['table']['rows'],
                         [dict(values=['0', '0', '', ''], source_rows=[])])
        self.assertEqual(analyze(source, options(['text', 'decimal'],
                         [group([0], 1)]))['table']['rows'], [])
        self.assertEqual(analyze(source, options(['text', 'decimal'],
                         [group([])]))['table']['rows'], [dict(values=['0'], source_rows=[])])
        result = analyze(preview('Team,Amount\n,\n,0\nA,\n'),
                         options(['text', 'decimal'], [group([0], 1)]))
        self.assertEqual([r['values'] for r in result['table']['rows']],
                         [['', '2', '1', '0', '0.000000'], ['A', '1', '0', '', '']])

    def test_group_can_feed_more_typed_steps_and_preserves_lineage(self):
        source = preview('Team,Amount\nB,1.00\nA,3.00\nB,2.00\n')
        steps = [group([0], 1), dict(op='filter', column=3, comparison='ge', value='3'),
                 dict(op='sort', columns=[dict(column=0, descending=False)]), group([], 3)]
        result = analyze(source, options(['text', 'decimal'], steps))
        self.assertEqual(result['table']['rows'], [dict(
            values=['2', '2', '6.00', '3.000000'], source_rows=[3, 2, 4])])

    def test_bom_quoted_multiline_dates_and_leading_zero_ids_are_preserved(self):
        source = preview('﻿ID,Date,Note\r\n001,2024-02-29,"one\r\ntwo"\r\n0002,2023-12-31,"a,b"\r\n')
        result = analyze(source, options(['text', 'date', 'text'],
            [dict(op='sort', columns=[dict(column=1, descending=False)])]))
        self.assertEqual([r['values'] for r in result['table']['rows']],
            [['0002', '2023-12-31', 'a,b'], ['001', '2024-02-29', 'one\r\ntwo']])
        self.assertEqual(result['table']['rows'][1]['source_rows'], [2])

    def test_mean_six_places_half_even_and_no_float_arithmetic(self):
        for cell, expected in [('0.0000005', '0.000000'), ('0.0000015', '0.000002'),
                ('-0.0000015', '-0.000002'), ('1.0000005', '1.000000'),
                ('9999999999999999999999999999', '9999999999999999999999999999.000000')]:
            with self.subTest(cell=cell):
                result = analyze(preview('N\n' + cell), options(['decimal'], [group([], 0)]))
                self.assertEqual(result['table']['rows'][0]['values'][3], expected)
        recipe = options(['decimal'], [group([], 0)])
        source = preview('N\n0.10\n0.20')
        with localcontext() as context:
            context.prec = 2
            self.assertEqual(analyze(source, recipe)['table']['rows'][0]['values'],
                             ['2', '2', '0.30', '0.150000'])

    def test_mean_display_padding_does_not_become_arithmetic_significance(self):
        largest = '9999999999999999999999999999'
        source = preview('N\n' + largest)
        expected = [dict(values=['1', '1', largest, largest + '.000000'], source_rows=[2])]
        for value_column in [2, 3]:
            with self.subTest(value_column=value_column):
                with localcontext() as context:
                    context.prec = 2
                    result = analyze(source, options(['decimal'], [group([], 0), group([], value_column)]))
                self.assertEqual(result['table']['rows'], expected)
        fractional = analyze(preview('N\n0.000002'), options(['decimal'],
            [group([], 0), group([], 3), group([], 3)]))
        self.assertEqual(fractional['table']['rows'][0]['values'], ['1', '1', '0.000002', '0.000002'])

    def test_repeated_mean_aggregation_feeds_stable_typed_filter_and_sort(self):
        largest = '9999999999999999999999999999'
        source = preview('Team,N\nB,' + largest + '\nA,' + largest + '\nC,\nD,1')
        aggregate = [group([0], 1), group([0], 4), group([0], 4)]
        result = analyze(source, options(['text', 'decimal'], aggregate + [
            dict(op='filter', column=4, comparison='ge', value='1'),
            dict(op='sort', columns=[dict(column=4, descending=True)])]))
        self.assertEqual([r['values'] for r in result['table']['rows']], [
            ['B', '1', '1', largest, largest + '.000000'],
            ['A', '1', '1', largest, largest + '.000000'],
            ['D', '1', '1', '1', '1.000000']])
        self.assertEqual([r['source_rows'] for r in result['table']['rows']], [[2], [3], [5]])
        all_rows = analyze(source, options(['text', 'decimal'], aggregate + [
            dict(op='sort', columns=[dict(column=4, descending=True)])]))
        self.assertEqual([r['values'][0] for r in all_rows['table']['rows']], ['B', 'A', 'D', 'C'])

    def test_original_and_sum_trailing_digits_keep_the_precision_limit(self):
        # Each input has at most 28 digits. Their common scale makes the exact
        # accumulated result have 29 digits, and those are arithmetic digits.
        with self.assertRaises(OfficeError) as caught:
            analyze(preview('N\n9999999999999999999999999999\n0.0'),
                    options(['decimal'], [group([], 0)]))
        self.assertIn('28 significant digits', str(caught.exception))
        with self.assertRaises(OfficeError):
            analyze(preview('N\n1.0000000000000000000000000000'), options(['decimal']))

    def test_decimal_grammar_significant_digit_limit_and_content_free_errors(self):
        for cell in [' 1', '1 ', '1e2', 'NaN', 'Infinity', '1,2', '１２', '+', '.',
                     '12345678901234567890123456789', '1.0000000000000000000000000000']:
            source = preview('N\n"' + cell + '"')
            with self.subTest(cell=cell), self.assertRaises(OfficeError) as caught:
                analyze(source, options(['decimal']))
            self.assertIn('row 2, column 1', str(caught.exception))
        for cell in ['.5', '1.', '+001.20', '-0', '000000000000000000000000000000000',
                     '0.0000000000000000000000000001', '1234567890123456789012345678']:
            with self.subTest(cell=cell):
                self.assertEqual(analyze(preview('N\n' + cell), options(['decimal']))
                                 ['table']['rows'][0]['values'], [cell])

    def test_exact_intermediate_accumulation_overflow_refuses(self):
        for text in ['N\n9999999999999999999999999999\n1\n-1',
                     'N\n1\n0.0000000000000000000000000001']:
            with self.subTest(text=text), self.assertRaises(OfficeError) as caught:
                analyze(preview(text), options(['decimal'], [group([], 0)]))
            self.assertIn('28 significant digits', str(caught.exception))
            self.assertNotIn('9999999999999999999999999999', str(caught.exception))

    def test_date_validation_uses_exact_calendar_format(self):
        for cell in ['2023-02-29', '2024-2-01', '2024-02-30', '0000-01-01',
                     '2024-01-01 ', 'PRIVATE']:
            with self.subTest(cell=cell), self.assertRaises(OfficeError) as caught:
                analyze(preview('D\n' + cell), options(['date']))
            self.assertIn('row 2, column 1', str(caught.exception))
            self.assertNotIn('PRIVATE', str(caught.exception))

    def test_options_and_all_step_shapes_are_closed_and_boolean_indexes_refused(self):
        source = preview('A,N\nx,1')
        bad = [dict(op='python', code='PRIVATE'), dict(op='filter', column=0, comparison='eq'),
            dict(op='filter', column=True, comparison='eq', value='x'),
            dict(op='filter', column=0, comparison='eq', value=1),
            dict(op='filter', column=0, comparison='eq', value='x', sql='PRIVATE'),
            dict(op='filter', column=0, comparison='is_empty', value=''),
            dict(op='filter', column=0, comparison='like', value='x'),
            dict(op='filter', column=1, comparison='contains', value='1'),
            dict(op='filter', column=1, comparison='eq', value='NaN'),
            dict(op='sort', columns=[]),
            dict(op='sort', columns=[dict(column=0, descending=1)]),
            dict(op='sort', columns=[dict(column=0, descending=False, extra=1)]),
            dict(op='sort', columns=[dict(column=0, descending=False)] * 2),
            dict(op='deduplicate', columns=[]), dict(op='deduplicate', columns=[0, 0]),
            dict(op='deduplicate', columns=[True]), dict(op='deduplicate', columns=[2]),
            dict(op='group', columns=[0]), group([0, 0], 1), group([True], 1),
            group([], True), group([], 0),
            group([0], 1) | {'extra': 1},
            # Later indexes must address the current, narrower output.
            ]
        for step in bad:
            with self.subTest(step=step), self.assertRaises(OfficeError):
                analyze(source, options(['text', 'decimal'], [step]))
        with self.assertRaises(OfficeError):
            analyze(source, options(['text', 'decimal'], [group([]),
                dict(op='deduplicate', columns=[1])]))
        for recipe in [{}, options(['text']), options(['float', 'text']),
                       dict(options(['text', 'decimal']), extra=True),
                       options(('text', 'decimal')), options(['text', 'decimal'], {})]:
            with self.subTest(recipe=recipe), self.assertRaises(OfficeError):
                analyze(source, recipe)

    def test_step_and_document_limits_never_truncate(self):
        source = preview('A\nx')
        step = dict(op='deduplicate', columns=[0])
        self.assertEqual(len(analyze(source, options(['text'], [step] * 8))
                             ['summary']['steps']), 8)
        with self.assertRaises(OfficeError):
            analyze(source, options(['text'], [step] * 9))
        with self.assertRaises(OfficeError) as caught:
            analyze(preview('A\n' + 'x\n' * 2000), options(['text']))
        self.assertEqual(caught.exception.status, 413)
        self.assertIn('48 KiB', str(caught.exception))


class CsvChartTests(unittest.TestCase):
    def document(self, text='Label,Value\nA,1\nB,-2\nC,\nD,0', kind='bar', unit=''):
        return analyze(preview(text), options(['text', 'decimal'],
            chart=dict(kind=kind, x=0, y=1, unit=unit)))

    def test_chart_escapes_every_label_and_unit_in_fixed_svg(self):
        raw = render_chart(self.document('Label,Value\n"<script>&""x",1',
                                         unit='<img onload="bad"> & units'))
        self.assertIsInstance(raw, bytes)
        root = ET.fromstring(raw)
        allowed = {'svg', 'title', 'desc', 'g', 'rect', 'line', 'text', 'circle', 'polyline'}
        self.assertTrue(all(node.tag.split('}')[-1] in allowed for node in root.iter()))
        texts = ' '.join(root.itertext())
        self.assertIn('<script>&"x', texts)
        self.assertIn('<img onload="bad"> & units', texts)
        self.assertNotIn(b'<script>', raw)
        self.assertNotIn(b'<img ', raw)
        self.assertNotIn(b'href=', raw)
        self.assertIn('ordinal', texts.lower())
        self.assertIn('full labels', texts.lower())

    def test_chart_empty_negative_zero_and_tiny_values_are_finite(self):
        for kind in ['bar', 'line']:
            for text in ['Label,Value\nA,1\nB,-2\nC,\nD,0', 'Label,Value',
                         'Label,Value\nA,\nB,', 'Label,Value\nA,0\nB,0',
                         'Label,Value\nA,0.' + '0' * 500 + '1\nB,0.' + '0' * 500 + '2']:
                with self.subTest(kind=kind, text=text[:40]):
                    raw = render_chart(self.document(text, kind)).decode()
                    ET.fromstring(raw)
                    self.assertNotRegex(raw, r'(?i)(?:nan|infinity)')
                    for number in re.findall(r'(?:x|y|cx|cy|width|height|x1|x2|y1|y2)="(-?[0-9.]+)"', raw):
                        self.assertTrue(math.isfinite(float(number)))
        raw = render_chart(self.document(
            'Label,Value\nA,0.' + '0' * 500 + '1\nB,0.' + '0' * 500 + '2')).decode()
        root = ET.fromstring(raw)
        heights = [float(n.attrib['height']) for n in root.iter()
                   if n.tag.endswith('rect') and n.attrib.get('class') == 'bar']
        self.assertEqual(len(heights), 2)
        self.assertGreater(heights[0], 10)
        self.assertAlmostEqual(heights[1] / heights[0], 2.0, places=2)

    def test_chart_limits_and_closed_shapes_are_enforced_before_rendering(self):
        for kind, limit in [('bar', 30), ('line', 500)]:
            self.document('Label,Value\n' + 'A,1\n' * limit, kind)
            with self.assertRaises(OfficeError):
                self.document('Label,Value\n' + 'A,1\n' * (limit + 1), kind)
        source = preview('Label,Value\nA,1')
        for chart in [{}, dict(kind='pie', x=0, y=1, unit=''),
                dict(kind='bar', x=True, y=1, unit=''),
                dict(kind='bar', x=0, y=True, unit=''),
                dict(kind='bar', x=0, y=0, unit=''),
                dict(kind='bar', x=0, y=1, unit=0),
                dict(kind='bar', x=0, y=1, unit='x' * 81),
                dict(kind='bar', x=0, y=1, unit='界' * 27),
                dict(kind='bar', x=0, y=1, unit='', script='PRIVATE')]:
            with self.subTest(chart=chart), self.assertRaises(OfficeError):
                analyze(source, options(['text', 'decimal'], chart=chart))
        result = analyze(source, options(['text', 'decimal']))
        with self.assertRaises(OfficeError) as caught:
            render_chart(result)
        self.assertIn('chart', str(caught.exception).lower())

    def test_chart_refuses_characters_that_xml_cannot_represent(self):
        for text, unit in [('Label,Value\nA\uffff,1', ''),
                           ('Label\ufffe,Value\nA,1', ''),
                           ('Label,Value\nA,1', '\uffff')]:
            with self.subTest(text=text, unit=unit), self.assertRaises(OfficeError) as caught:
                self.document(text, unit=unit)
            self.assertIn('SVG XML', str(caught.exception))
        # A result without a chart retains valid UTF-8 strings exactly.
        plain = analyze(preview('Text\nA\uffff'), options(['text']))
        self.assertEqual(plain['table']['rows'][0]['values'], ['A\uffff'])

    def test_line_breaks_at_null_and_keeps_all_ordinal_labels_and_exact_titles(self):
        document = self.document('Label,Value\nfirst,1\nsecond,2\nmissing,\nfourth,4\nfifth,5',
                                 kind='line', unit='kg')
        root = ET.fromstring(render_chart(document))
        tags = [node.tag.split('}')[-1] for node in root.iter()]
        self.assertEqual(tags.count('polyline'), 2)
        self.assertEqual(tags.count('circle'), 4)
        titles = [node.text for node in root.iter() if node.tag.endswith('title')]
        self.assertEqual(titles[1:], ['Row 1: first; Value: 1 kg',
            'Row 2: second; Value: 2 kg', 'Row 3: missing; Value: empty kg',
            'Row 4: fourth; Value: 4 kg', 'Row 5: fifth; Value: 5 kg'])

    def test_chart_uses_final_schema_and_any_explicit_x_type(self):
        for kind in ['bar', 'line']:
            for x_type, value in [('text', '001'), ('decimal', '-1.20'), ('date', '2024-02-29')]:
                with self.subTest(kind=kind, x_type=x_type):
                    document = analyze(preview('X,N\n' + value + ',2'), options([x_type, 'decimal'],
                        chart=dict(kind=kind, x=0, y=1, unit='')))
                    self.assertIn(value, ''.join(ET.fromstring(render_chart(document)).itertext()))
        document = analyze(preview('X,N\nA,2\nA,3'), options(['text', 'decimal'], [group([0], 1)],
            chart=dict(kind='bar', x=0, y=3, unit='items')))
        self.assertIn('Row 1: A; Sum: 5 items',
                      ''.join(ET.fromstring(render_chart(document)).itertext()))

    def test_chart_titles_preserve_carriage_returns_in_full_labels_and_units(self):
        root = ET.fromstring(render_chart(self.document(
            'Label,Value\r\n"first\r\nsecond",2', unit='x\r\ny')))
        titles = [node.text for node in root.iter() if node.tag.endswith('title')]
        self.assertEqual(titles[-1], 'Row 1: first\r\nsecond; Value: 2 x\r\ny')


if __name__ == '__main__':
    unittest.main()
