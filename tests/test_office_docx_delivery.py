"""Real clients export owned saved versions without requesting a model."""
import hashlib
import http.client
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from pocketchat.office import OfficeWorkspace
from pocketchat.office_backup import snapshot
from pocketchat.office_service import OfficeConnection
from pocketchat.office_store import OfficeStore
from pocketchat.office_web import create_server
from tests._helpers import subprocess_environment

ROOT = Path(__file__).resolve().parents[1]
SECURE_IO = hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd
NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
WORD_TEXT_ERROR = ('Word export cannot represent this saved text. '
                   'Export Markdown to preserve the original characters.')


def trace_files(workspace):
    return [path for path in (workspace / 'traces').rglob('*') if path.is_file()]


def report_text(label):
    fence = chr(96) * 3
    return ('''# %s report 周报

## Summary
### Decisions
#### Details
##### Evidence
###### Next action

Keep **bold** [S1].

| Item | Owner | Count |
| :--- | :---: | ---: |
| %s | Team | %s |

- Follow up [S1]
* Confirm handover

3. First decision
4. Second decision

9) Later decision
10) Final decision
2) Restart decision

''' % (label, label, '12' if label == 'Original' else '27') + fence + '''text
# literal **code**
- not a list
8. not a list
| A | B |
| --- | --- |
<w:fldSimple>https://example.invalid/</w:fldSimple>
''' + fence + '\n')


class NoProvider:
    """An owned tripwire, never a synthetic provider completion."""
    name = 'docx-export-must-not-call'

    def __init__(self):
        self.calls = []

    def build_payload(self, *args, **kwargs):
        self.calls.append('build_payload')
        raise AssertionError('DOCX delivery must not build a model request')

    def complete(self, *args, **kwargs):
        self.calls.append('complete')
        raise AssertionError('DOCX delivery must not call a provider')


def seed_docx_store(store):
    """Seed two distinct completed versions; no Session or model is involved."""
    cid = store.create('Saved Word structures')['id']
    sources = [store.add_source(cid, 'evidence.md', 'Owned evidence: 12 decisions.')]
    versions = []
    for index, label in enumerate(('Original', 'Revised')):
        if index:
            sources.append(store.add_source(cid, 'update.md', 'Owned update: 27 decisions.'))
        payload = dict(prompt='Report', intent='report', source_ids=[s['id'] for s in sources],
                       revision_id=versions[0]['id'] if versions else None)
        run = store.begin(cid, 'docx-version-%d' % index, payload)
        store.finish(run['id'], 'completed', report_text(label), None)
        aid = next(a['id'] for a in store.get(cid)['artifacts'] if a['run_id'] == run['id'])
        versions.append(store.artifact(cid, aid))
    foreign = store.create('Foreign Word owner')['id']
    return dict(conversation_id=cid, foreign_id=foreign, versions=versions,
                sources=[store.source(cid, source['id']) for source in sources])


def seed_docx_workspace(workspace):
    """Seed through the real store; no provider fixture is needed."""
    store = OfficeStore(workspace)
    try:
        return seed_docx_store(store)
    finally:
        store.close()


def inspect_docx_delivery(data, artifact):
    """Read actual package parts, resolving list values instead of style names."""
    from docx import Document
    from docx.oxml.ns import qn
    document = Document(io.BytesIO(data))
    version = artifact['id']
    label = 'Original' if artifact['predecessor'] is None else 'Revised'
    expected = [['Item', 'Owner', 'Count'],
                [label, 'Team', '12' if label == 'Original' else '27']]
    assert len(document.tables) == 1, 'A successful download needs one native Word table'
    table = document.tables[0]
    cells = [[cell.text for cell in row.cells] for row in table.rows]
    assert cells == expected, cells
    assert table.rows[0]._tr.xpath('./w:trPr/w:tblHeader'), 'The table header must repeat'
    assert [cell.paragraphs[0].alignment for cell in table.rows[1].cells] == [0, 1, 2]
    available = document.sections[0].page_width - document.sections[0].left_margin - document.sections[0].right_margin
    assert sum(column.width for column in table.columns) <= available + 1270
    assert document.core_properties.identifier == version
    paragraphs = document.paragraphs
    texts = [p.text for p in paragraphs]
    assert 'Report version: ' + version in texts
    assert texts[0] == label + ' report 周报'
    assert document.sections[0].header.paragraphs[0].text == 'PocketChat: ' + texts[0]
    footer = document.sections[0].footer.paragraphs[0]
    assert footer.text == 'Page 1'
    assert [node.text.strip() for node in footer._p.xpath('.//w:instrText')] == ['PAGE']
    expected_headings = [label + ' report 周报', 'Summary', 'Decisions', 'Details', 'Evidence', 'Next action']
    for level, text in enumerate(expected_headings, 1):
        assert any(p.text == text and p.style.name == 'Heading %d' % level for p in paragraphs)
    other = 'Revised report 周报' if label == 'Original' else 'Original report 周报'
    assert other not in texts, 'Selecting an older version must not export the latest body'
    manifest = texts[texts.index('Source manifest') + 1:texts.index('Report version: ' + version)]
    expected_manifest = ['[%s] %s\nSHA-256: %s' % (s['citation'], s['name'], s['sha256'])
                         for s in artifact['sources']]
    assert [text for text in manifest if text.startswith('[')] == expected_manifest
    if label == 'Original':
        assert not any('update.md' in text for text in manifest), 'Sources must use the frozen old manifest'
    assert any(p.text == 'Keep bold [S1].' and [r.text for r in p.runs if r.bold] == ['bold']
               for p in paragraphs)
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        xml = ET.fromstring(package.read('word/document.xml'))
        numbering = ET.fromstring(package.read('word/numbering.xml'))
        assert len(xml.findall('.//w:tbl', NS)) == 1
        assert not xml.findall('.//w:fldSimple', NS)
        assert not xml.findall('.//w:instrText', NS)
        relationships = package.read('word/_rels/document.xml.rels')
        assert b'TargetMode="External"' not in relationships
    counters, resolved = {}, []
    targets = {'Follow up [S1]', 'Confirm handover', 'First decision', 'Second decision',
               'Later decision', 'Final decision', 'Restart decision'}
    for p in paragraphs:
        if p.text not in targets:
            continue
        properties = p._p.find('./w:pPr/w:numPr', NS)
        assert properties is not None, 'List item needs explicit native numbering: ' + p.text
        num_id = properties.find('w:numId', NS).get(qn('w:val'))
        level = properties.find('w:ilvl', NS).get(qn('w:val'))
        assert level == '0', 'Only flat list level zero is supported'
        instance = next(n for n in numbering.findall('w:num', NS) if n.get(qn('w:numId')) == num_id)
        abstract_id = instance.find('w:abstractNumId', NS).get(qn('w:val'))
        abstract = next(n for n in numbering.findall('w:abstractNum', NS)
                        if n.get(qn('w:abstractNumId')) == abstract_id)
        definition = next(n for n in abstract.findall('w:lvl', NS) if n.get(qn('w:ilvl')) == level)
        override = next((n for n in instance.findall('w:lvlOverride', NS)
                         if n.get(qn('w:ilvl')) == level), None)
        start = int(definition.find('w:start', NS).get(qn('w:val')))
        if override is not None:
            value = override.find('w:startOverride', NS)
            if value is not None:
                start = int(value.get(qn('w:val')))
        key = (num_id, level)
        counters[key] = counters.get(key, start - 1) + 1
        resolved.append(dict(text=p.text, kind=definition.find('w:numFmt', NS).get(qn('w:val')),
                             pattern=definition.find('w:lvlText', NS).get(qn('w:val')),
                             value=counters[key]))
    assert len(resolved) == 7, resolved
    assert [item['kind'] for item in resolved[:2]] == ['bullet', 'bullet']
    assert all(item['kind'] == 'decimal' for item in resolved[2:])
    assert [(item['value'], item['pattern']) for item in resolved[2:]] == [
        (3, '%1.'), (4, '%1.'), (9, '%1)'), (10, '%1)'), (2, '%1)')], resolved
    code_lines = ['# literal **code**', '- not a list', '8. not a list', '| A | B |',
                  '| --- | --- |', '<w:fldSimple>https://example.invalid/</w:fldSimple>']
    rendered_lines = '\n'.join(texts).splitlines()
    beginning = rendered_lines.index(code_lines[0])
    assert rendered_lines[beginning:beginning + len(code_lines)] == code_lines
    for p in paragraphs:
        if any(line in p.text.splitlines() for line in code_lines):
            assert p._p.find('./w:pPr/w:numPr', NS) is None
            assert not p.style.name.startswith('Heading')
            assert not any(run.bold for run in p.runs)
            assert all((run.font.name or p.style.font.name) in
                       ('Consolas', 'Courier New', 'Courier', 'Liberation Mono', 'Menlo')
                       for run in p.runs if run.text)
    assert not any(chr(96) * 3 in text for text in texts), 'Closed fence syntax is not code content'
    return dict(version_id=version, source_manifest=artifact['sources'], tables=cells,
                headings=expected_headings, lists=resolved, code=code_lines,
                paragraphs=texts, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))


@unittest.skipUnless(SECURE_IO and importlib.util.find_spec('docx'),
                     'requires no-follow descriptor I/O and optional office extra')
class DocxDeliveryTests(unittest.TestCase):
    def setUp(self):
        evidence = os.environ.get('OFFICE_DOCX_DELIVERY_OUTPUT')
        if evidence:
            Path(evidence).mkdir(parents=True, exist_ok=True)
            self.base = Path(tempfile.mkdtemp(prefix=self._testMethodName + '-', dir=evidence)).resolve()
        else:
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.base = Path(temporary.name).resolve()
        self.workspace = self.base / 'workspace'
        self.fixture = seed_docx_workspace(self.workspace)
        self.cid = self.fixture['conversation_id']
        self.calls = 0

    def cli(self, *args, workspace=None):
        argv = [sys.executable, '-m', 'pocketchat', 'office', '--data-dir',
                str(workspace or self.workspace), '--json', *args]
        result = subprocess.run(argv, cwd=self.base,
                                env=subprocess_environment({'PYTHONPATH': str(ROOT)}),
                                capture_output=True, text=True, timeout=15)
        self.calls += 1
        (self.base / ('cli-%02d.json' % self.calls)).write_text(json.dumps(dict(
            argv=argv, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr), indent=2))
        self.assertEqual(result.stderr, '')
        payload = json.loads(result.stdout)
        self.assertEqual(payload['schema_version'], 'pocketchat-office-cli.v1')
        return result.returncode, payload

    def read_records(self, workspace=None):
        store = OfficeStore(workspace or self.workspace)
        try:
            return snapshot(store)
        finally:
            store.close()

    def export(self, artifact, label, workspace=None):
        destination = self.base / (label + '.docx')
        code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                 '--format', 'docx', '--out', str(destination), workspace=workspace)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload['result']['version'], artifact['id'])
        self.assertEqual(payload['result']['format'], 'docx')
        return destination.read_bytes()

    def assert_structure(self, data, artifact, label):
        result = inspect_docx_delivery(data, artifact)
        (self.base / (label + '-structure.json')).write_text(json.dumps(result, indent=2))
        return {key: value for key, value in result.items() if key not in ('sha256', 'bytes')}

    def start_server(self):
        adapter = NoProvider()
        app = OfficeWorkspace(self.workspace, dict(model='offline-fixture', requires_api_key=False,
                              base_url='http://127.0.0.1:9/v1', provider_adapter=adapter))
        server = create_server(app)
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()

        def close():
            server.shutdown()
            server.server_close()
            thread.join(3)
            app.close()
            self.assertEqual(adapter.calls, [], 'No real or synthetic model call is allowed')
        self.addCleanup(close)
        return app, server

    def request(self, server, method, path, body=None, cookie='', origin=None):
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        headers = {'Origin': origin or server.origin, 'Cookie': cookie}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        try:
            connection.request(method, path, None if body is None else json.dumps(body), headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def login(self, server):
        status, headers, _ = self.request(server, 'POST', '/api/login', {'token': server.bootstrap_token})
        self.assertEqual(status, 200)
        return headers['Set-Cookie'].split(';')[0]

    def test_real_cli_exports_native_table_from_exact_saved_version(self):
        from docx import Document
        artifact = self.fixture['versions'][0]
        document = Document(io.BytesIO(self.export(artifact, 'original')))
        self.assertEqual(len(document.tables), 1, 'Successful CLI export must contain a native Word table')
        self.assertEqual([[cell.text for cell in row.cells] for row in document.tables[0].rows],
                         [['Item', 'Owner', 'Count'], ['Original', 'Team', '12']])

    def seed_unrepresentable_versions(self, store):
        versions = []
        for index, field in enumerate(('body', 'name')):
            name = 'private-evidence' + ('\uffff' if field == 'name' else '') + '.md'
            source = store.add_source(self.cid, name, 'Original evidence 中文.')
            run = store.begin(self.cid, 'xml-boundary-%d' % index,
                              dict(prompt='Report', intent='report', source_ids=[source['id']],
                                   revision_id=None))
            content = '# Saved report\n\nPrivate body 中文' + ('\ufffe' if field == 'body' else '')
            store.finish(run['id'], 'completed', content, None)
            aid = next(a['id'] for a in store.get(self.cid)['artifacts']
                       if a['run_id'] == run['id'])
            versions.append(store.artifact(self.cid, aid))
        return versions

    def assert_exact_markdown(self, raw, artifact):
        text = raw.decode('utf-8')
        self.assertTrue(text.endswith('\n---\n\n' + artifact['content']))
        fence = chr(96) * 3
        identity = json.loads(text.split(fence + 'json\n', 1)[1].split('\n' + fence, 1)[0])
        self.assertEqual(identity, dict(version_id=artifact['id'], sources=artifact['sources']))

    def test_cli_word_text_refusal_preserves_markdown_reopen_and_restore(self):
        store = OfficeStore(self.workspace)
        try:
            versions = self.seed_unrepresentable_versions(store)
        finally:
            store.close()
        before = self.read_records()
        for index, artifact in enumerate(versions):
            destination = self.base / ('refused-%d.docx' % index)
            code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                     '--format', 'docx', '--out', str(destination))
            self.assertEqual(code, 2, payload)
            self.assertFalse(payload['ok'])
            self.assertEqual(payload['error'], WORD_TEXT_ERROR)
            self.assertFalse(destination.exists(), 'A refused export must not create a partial file')
            markdown = self.base / ('preserved-%d.md' % index)
            code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                     '--format', 'md', '--out', str(markdown))
            self.assertEqual(code, 0, payload)
            self.assert_exact_markdown(markdown.read_bytes(), artifact)
        self.assertEqual(self.read_records(), before)
        backup, restored = self.base / 'text-boundary-backup.json', self.base / 'text-boundary-restored'
        code, payload = self.cli('backup', '--out', str(backup))
        self.assertEqual(code, 0, payload)
        self.assertEqual(backup.read_bytes(), before)
        code, payload = self.cli('restore', '--from', str(backup), workspace=restored)
        self.assertEqual(code, 0, payload)
        store = OfficeStore(restored)
        try:
            for artifact in versions:
                self.assertEqual(store.artifact(self.cid, artifact['id']), artifact)
        finally:
            store.close()
        for index, artifact in enumerate(versions):
            destination = self.base / ('restored-refused-%d.docx' % index)
            code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                     '--format', 'docx', '--out', str(destination), workspace=restored)
            self.assertEqual((code, payload.get('error')), (2, WORD_TEXT_ERROR))
            self.assertFalse(destination.exists())
            markdown = self.base / ('restored-preserved-%d.md' % index)
            code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                     '--format', 'md', '--out', str(markdown), workspace=restored)
            self.assertEqual(code, 0, payload)
            self.assert_exact_markdown(markdown.read_bytes(), artifact)
        self.assertEqual(self.read_records(restored), before)
        self.assertEqual(trace_files(self.workspace), [])
        self.assertEqual(trace_files(restored), [])

    def test_authenticated_http_and_shared_cli_keep_word_refusal_actionable(self):
        app, server = self.start_server()
        versions = self.seed_unrepresentable_versions(app.store)
        before = snapshot(app.store)
        cookie = self.login(server)
        with OfficeConnection(self.workspace) as connection:
            self.assertTrue(connection.remote)
        for index, artifact in enumerate(versions):
            path = '/api/conversations/%s/artifacts/%s/' % (self.cid, artifact['id'])
            status, headers, data = self.request(server, 'GET', path + 'docx', cookie=cookie)
            self.assertEqual(status, 409)
            self.assertEqual(json.loads(data), dict(error=WORD_TEXT_ERROR))
            self.assertNotIn('Content-Disposition', headers)
            destination = self.base / ('shared-refused-%d.docx' % index)
            code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                     '--format', 'docx', '--out', str(destination))
            self.assertEqual((code, payload.get('error')), (2, WORD_TEXT_ERROR))
            self.assertFalse(destination.exists())
            status, _, data = self.request(server, 'GET', path + 'md', cookie=cookie)
            self.assertEqual(status, 200)
            self.assert_exact_markdown(data, artifact)
        self.assertEqual(snapshot(app.store), before)
        self.assertEqual(trace_files(self.workspace), [])

    def test_cli_old_new_versions_frozen_manifest_markdown_and_overwrite_refusal(self):
        before = self.read_records()
        for index, artifact in enumerate(self.fixture['versions']):
            label = 'version-%d' % index
            data = self.export(artifact, label)
            self.assert_structure(data, artifact, label)
            markdown = self.base / (label + '.md')
            code, payload = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                     '--format', 'md', '--out', str(markdown))
            self.assertEqual(code, 0, payload)
            raw = markdown.read_bytes().decode('utf-8')
            self.assertTrue(raw.endswith('\n---\n\n' + artifact['content']))
            fence = chr(96) * 3
            identity = json.loads(raw.split(fence + 'json\n', 1)[1].split('\n' + fence, 1)[0])
            self.assertEqual(identity, dict(version_id=artifact['id'], sources=artifact['sources']))
            code, rejected = self.cli('export', '--conversation', self.cid, '--version', artifact['id'],
                                      '--format', 'docx', '--out', str(self.base / (label + '.docx')))
            self.assertEqual(code, 2, rejected)
            self.assertFalse(rejected['ok'])
            self.assertEqual((self.base / (label + '.docx')).read_bytes(), data)
        self.assertEqual(self.read_records(), before)
        self.assertEqual(trace_files(self.workspace), [])

    def test_authenticated_shared_http_and_cli_export_same_exact_saved_versions(self):
        app, server = self.start_server()
        before = snapshot(app.store)
        cookie = self.login(server)
        with OfficeConnection(self.workspace) as connection:
            self.assertTrue(connection.remote, 'The CLI must use the existing authenticated owner')
        for index, artifact in enumerate(self.fixture['versions']):
            path = '/api/conversations/%s/artifacts/%s/docx' % (self.cid, artifact['id'])
            self.assertEqual(self.request(server, 'GET', path)[0], 401)
            self.assertEqual(self.request(server, 'GET', path, cookie=cookie,
                                          origin='https://foreign.invalid')[0], 403)
            status, headers, data = self.request(server, 'GET', path, cookie=cookie)
            self.assertEqual(status, 200)
            self.assertEqual(headers['Content-Type'],
                             'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
            self.assertEqual(headers['Content-Disposition'], 'attachment; filename="report-%s.docx"' % artifact['id'][:8])
            self.assertEqual(headers['X-Content-SHA256'], hashlib.sha256(data).hexdigest())
            (self.base / ('http-%d.docx' % index)).write_bytes(data)
            http_model = self.assert_structure(data, artifact, 'http-%d' % index)
            cli_model = self.assert_structure(self.export(artifact, 'shared-cli-%d' % index), artifact,
                                               'shared-cli-%d' % index)
            self.assertEqual(cli_model, http_model, 'ZIP timestamps need not be byte-stable')
        self.assertEqual(snapshot(app.store), before)
        self.assertEqual(trace_files(self.workspace), [])

    def test_archive_reopen_new_directory_backup_restore_preserves_records_and_exports(self):
        original = self.read_records()
        code, result = self.cli('conversations', 'archive', '--conversation', self.cid)
        self.assertEqual(code, 0, result)
        archived = self.read_records()
        self.assertNotEqual(archived, original)
        original_data, archived_data = (json.loads(raw)['data'] for raw in (original, archived))
        for row in original_data['tables']['conversations']:
            if row['id'] == self.cid:
                row['archived'] = 1
        self.assertEqual(archived_data, original_data, 'Only the explicit archive flag may change')
        expected = []
        for index, artifact in enumerate(self.fixture['versions']):
            expected.append(self.assert_structure(self.export(artifact, 'archived-%d' % index), artifact,
                                                  'archived-%d' % index))
        backup = self.base / 'backup.json'
        code, payload = self.cli('backup', '--out', str(backup))
        self.assertEqual(code, 0, payload)
        self.assertEqual(backup.read_bytes(), archived)
        restored = self.base / 'restored'
        self.assertFalse(restored.exists())
        code, payload = self.cli('restore', '--from', str(backup), workspace=restored)
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.read_records(restored), archived)
        for index, artifact in enumerate(self.fixture['versions']):
            result = self.assert_structure(self.export(artifact, 'restored-%d' % index, restored), artifact,
                                          'restored-%d' % index)
            self.assertEqual(result, expected[index])
        self.assertEqual(self.read_records(restored), archived)
        self.assertEqual(self.read_records(), archived)
        self.assertEqual(trace_files(restored), [])

    def test_foreign_and_missing_versions_refuse_in_both_clients_without_new_records(self):
        app, server = self.start_server()
        cookie = self.login(server)
        before = snapshot(app.store)
        version = self.fixture['versions'][0]['id']
        for index, (cid, aid) in enumerate(((self.fixture['foreign_id'], version),
                                             (self.cid, 'f' * 32))):
            path = '/api/conversations/%s/artifacts/%s/docx' % (cid, aid)
            status, _, raw = self.request(server, 'GET', path, cookie=cookie)
            self.assertEqual(status, 404)
            destination = self.base / ('refused-%d.docx' % index)
            code, rejected = self.cli('export', '--conversation', cid, '--version', aid,
                                      '--format', 'docx', '--out', str(destination))
            self.assertEqual(code, 2, rejected)
            self.assertFalse(rejected['ok'])
            self.assertFalse(destination.exists())
            for body in (raw.decode(), json.dumps(rejected)):
                self.assertNotIn('Original report', body)
                self.assertNotIn('Owned evidence', body)
                self.assertNotIn(str(self.base), body)
        self.assertEqual(snapshot(app.store), before)
        self.assertEqual(trace_files(self.workspace), [])
