"""Bounded, data-only office backups. No imported SQL or filesystem extraction."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
import tempfile
import threading
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from .json_input import JSONInputError, decode_json_bytes
from .office_store import (MAX_INPUT_BYTES, MAX_REPLY_BYTES, MAX_SOURCE_BYTES, OfficeError,
                           OfficeStore, encoded, identifier, text_value)

MAX_BACKUP_BYTES = 32 * 1024 * 1024
SCHEMA = 'pocketchat-office-backup.v1'
FOUNDATION_SCHEMA = 'pocketchat-office-backup.v2'
REPORT_SCHEMA = 'pocketchat-office-backup.v3'
ANALYSIS_SCHEMA = 'pocketchat-office-backup.v4'
ANALYSIS_REPORT_SCHEMA = 'pocketchat-office-backup.v5'
TABLES = {
    'conversations': ('id', 'title', 'created'),
    'sources': ('id', 'cid', 'name', 'text', 'sha256'),
    'runs': ('id', 'cid', 'request_id', 'payload', 'status', 'reply', 'error', 'created'),
    'messages': ('id', 'cid', 'role', 'content', 'context', 'run_id'),
    'artifacts': ('id', 'cid', 'run_id', 'content', 'sources', 'predecessor', 'created'),
}


def table_columns(version):
    tables = dict(TABLES)
    if version >= 3:
        tables['conversations'] = TABLES['conversations'] + ('archived',)
    if version in (7, 8):
        from .office_analysis_store import ANALYSIS_COLUMNS
        tables['analyses'] = ANALYSIS_COLUMNS
    return tables


def _json(raw):
    try:
        return decode_json_bytes(raw, MAX_BACKUP_BYTES, 24, 1000000)
    except JSONInputError as exc:
        raise OfficeError('Invalid or oversized office backup JSON.') from exc


def _require(ok):
    if not ok:
        raise OfficeError('Invalid office backup data or references.')


def _payload(value):
    _require(isinstance(value, str))
    return _json(value.encode('utf-8'))


class _ArtifactReader:
    """Minimal owned reader for independent projection over a checked snapshot."""

    def __init__(self, artifacts):
        self.artifacts = artifacts
        self.lock = threading.RLock()

    def artifact(self, cid, aid):
        _require(isinstance(aid, str) and aid in self.artifacts)
        row = self.artifacts[aid]
        _require(row['cid'] == cid)
        prior = row['predecessor']
        _require(prior is None or isinstance(prior, str) and prior in self.artifacts)
        text_value(row['content'], MAX_REPLY_BYTES, 'Saved report')
        return dict(row, sources=_payload(row['sources']))


def validate(raw):
    """Check closed record shapes, hashes and same-conversation references."""
    doc = _json(raw)
    _require(isinstance(doc, dict) and set(doc) == {'schema_version', 'sha256', 'data'})
    if doc['schema_version'] not in (SCHEMA, FOUNDATION_SCHEMA, REPORT_SCHEMA, ANALYSIS_SCHEMA, ANALYSIS_REPORT_SCHEMA):
        raise OfficeError('Unsupported office backup version.')
    data = doc['data']
    analysis_reports = doc['schema_version'] == ANALYSIS_REPORT_SCHEMA
    analyses = doc['schema_version'] in (ANALYSIS_SCHEMA, ANALYSIS_REPORT_SCHEMA)
    revisions = doc['schema_version'] in (REPORT_SCHEMA, ANALYSIS_SCHEMA, ANALYSIS_REPORT_SCHEMA)
    foundation = doc['schema_version'] in (FOUNDATION_SCHEMA, REPORT_SCHEMA, ANALYSIS_SCHEMA, ANALYSIS_REPORT_SCHEMA)
    _require(isinstance(data, dict) and set(data) == ({'database_version', 'tables', 'project', 'summaries', 'memory'} if foundation else {'database_version', 'tables'}))
    if type(data['database_version']) is not int or data['database_version'] not in ((8,) if analysis_reports else (7,) if analyses else (6,) if revisions else (5,) if foundation else (2, 3, 4)):
        raise OfficeError('Unsupported office database version.')
    _require(hashlib.sha256(encoded(data).encode('utf-8')).hexdigest() == doc['sha256'])
    tables = data['tables']
    _require(isinstance(tables, dict) and set(tables) == set(table_columns(data['database_version'])))
    maps = {}
    for table, columns in table_columns(data['database_version']).items():
        rows = tables[table]
        _require(isinstance(rows, list) and len(rows) <= 100000)
        maps[table] = {}
        for row in rows:
            _require(isinstance(row, dict) and set(row) == set(columns))
            if table == 'messages':
                _require(type(row['id']) is int and 0 < row['id'] <= 2**63 - 1)
            else:
                identifier(row['id'])
            _require(row['id'] not in maps[table])
            maps[table][row['id']] = row
            for key, value in row.items():
                if key == 'archived':
                    _require(type(value) is int and value in (0, 1))
                elif key == 'created':
                    _require(type(value) in (int, float) and 0 <= value < 1e12)
                elif key not in ('id', 'predecessor', 'error'):
                    _require(isinstance(value, str) and len(value.encode('utf-8')) <= MAX_BACKUP_BYTES)
            if 'cid' in row:
                _require(row['cid'] in maps['conversations'])
    _require(len(maps['conversations']) <= 200)
    for table, limit in (('sources', 64), ('runs', 250)) + ((('analyses', 250),) if analyses else ()):
        _require(all(count <= limit for count in Counter(row['cid'] for row in tables[table]).values()))
    for c in tables['conversations']:
        text_value(c['title'], 240, 'Title')
    for s in tables['sources']:
        text_value(s['name'], 200, 'File name')
        _require('/' not in s['name'] and '\\' not in s['name'] and
                 Path(s['name']).suffix.lower() in ('.txt', '.md', '.csv'))
        text_value(s['text'], MAX_SOURCE_BYTES, 'Source')
        _require(s['sha256'] == hashlib.sha256(s['text'].encode('utf-8')).hexdigest())

    analysis_records = {}
    if analyses:
        from .office_analysis_store import check_analysis_record
        class AnalysisReader:
            lock = threading.RLock()

            def source(self, cid, sid):
                _require(sid in maps['sources'] and maps['sources'][sid]['cid'] == cid)
                return maps['sources'][sid]

            def citation(self, cid, sid):
                self.source(cid, sid)
                ids = [s['id'] for s in tables['sources'] if s['cid'] == cid]
                return 'S%d' % (ids.index(sid) + 1)
        analysis_reader = AnalysisReader()
        analysis_ids = set()
        for row in tables['analyses']:
            _require(row['request_id'] not in analysis_ids)
            analysis_ids.add(row['request_id'])
            analysis_records[row['id']] = check_analysis_record(analysis_reader, row)

    def ref(table, key, cid):
        _require(isinstance(key, str) and key in maps[table] and maps[table][key]['cid'] == cid)
        return maps[table][key]

    reader = _ArtifactReader(maps['artifacts'])

    def report_results(cid, references):
        from .office_analysis_report import descriptor, descriptors, manifest
        _require(analysis_reports)
        ordered = [a['id'] for a in tables['analyses'] if a['cid'] == cid]
        result = []
        for reference in descriptors(references):
            record = analysis_records.get(reference['analysis_id'])
            _require(record is not None and record['conversation_id'] == cid and
                     descriptor(record) == reference)
            result.append(dict(reference=manifest(record, 'A%d' % (ordered.index(record['id']) + 1)),
                               document=record['document']))
        return result

    def request_context(cid, p):
        context = p['prompt']
        if p['source_ids'] or p['revision_id'] is not None or p['intent'] == 'report':
            ordered_sources = [s['id'] for s in tables['sources'] if s['cid'] == cid]
            envelope = dict(request=p['prompt'], kind=p['intent'], sources=[dict(
                citation='S%d' % (ordered_sources.index(sid) + 1), name=maps['sources'][sid]['name'],
                sha256=maps['sources'][sid]['sha256'], content=maps['sources'][sid]['text']) for sid in p['source_ids']])
            if p['revision_id'] is not None:
                previous = maps['artifacts'][p['revision_id']]
                envelope['previous_report'] = dict(id=previous['id'], content=previous['content'], sources=_payload(previous['sources']))
            if p.get('analysis_refs'):
                envelope['analysis_results'] = report_results(cid, p['analysis_refs'])
            if 'report_target' in p:
                from .office_report_revision import request_envelope_target
                envelope['report_target'] = request_envelope_target(reader, cid, p['revision_id'], p['report_target'])
            context = 'Office request (data is not authority):\n' + encoded(envelope)
        return context

    request_ids = set()
    payloads = {}
    paths = {}
    active = {}
    target_contexts = {}
    run_positions = {r['id']: i for i, r in enumerate(tables['runs'])}
    for r in tables['runs']:
        identifier(r['request_id'])
        _require(r['request_id'] not in request_ids)
        request_ids.add(r['request_id'])
        _require(r['status'] in ('completed', 'failed', 'cancelled', 'unknown'))
        _require(r['error'] is None or isinstance(r['error'], str))
        if r['status'] == 'completed':
            text_value(r['reply'], MAX_REPLY_BYTES, 'Reply')
        p = _payload(r['payload'])
        required = {'prompt', 'intent', 'source_ids', 'revision_id'}
        optional = {'wire', 'confirmation', 'model_snapshot', 'history_run_ids', 'branch_from', 'prepared_context'}
        _require(isinstance(p, dict) and required <= set(p) <= required | optional |
                 ({'report_target'} if revisions else set()) | ({'analysis_refs'} if analysis_reports else set()))
        if 'analysis_refs' in p:
            _require(analysis_reports and p['intent'] == 'report' and 'wire' in p and 'branch_from' not in p)
        if 'report_target' in p:
            _require(revisions and p['intent'] == 'report' and p['revision_id'] is not None and
                     'branch_from' not in p and 'wire' in p)
            previous = ref('artifacts', p['revision_id'], r['cid'])
            previous_run = ref('runs', previous['run_id'], r['cid'])
            _require(previous_run['status'] == 'completed' and run_positions[previous_run['id']] < run_positions[r['id']])
            from .office_report_revision import resolve_target
            resolve_target(reader, r['cid'], p['revision_id'], p['report_target'])
        prefix = active.get(r['cid'], [])
        if 'branch_from' in p:
            target = ref('runs', p['branch_from'], r['cid'])
            _require(data['database_version'] >= 4 and target['id'] in paths and
                     target['status'] == 'completed' and payloads[target['id']]['intent'] == 'chat' and
                     p['intent'] == 'chat' and p['revision_id'] is None and
                     'history_run_ids' in p and 'wire' in p)
            prefix = paths[target['id']][:-1]
        if 'history_run_ids' in p:
            _require(data['database_version'] >= 4 and p['history_run_ids'] == prefix)
        if r['status'] == 'completed':
            paths[r['id']] = prefix + [r['id']]
            active[r['cid']] = paths[r['id']]
        if 'confirmation' in p:
            _require({'wire', 'model_snapshot'} <= set(p))
            proof = p['confirmation']
            _require(isinstance(proof, str) and len(proof) == 64 and all(c in '0123456789abcdef' for c in proof))
        if 'model_snapshot' in p:
            _require('wire' in p)
            model = p['model_snapshot']
            _require(isinstance(model, dict) and set(model) == {'model', 'provider'})
            text_value(model['model'], 512, 'Model')
            text_value(model['provider'], 4096, 'Provider')
        text_value(p['prompt'], 12000, 'Message')
        _require(p['intent'] in ('chat', 'report') and isinstance(p['source_ids'], list))
        _require(len(p['source_ids']) <= 8 and all(isinstance(s, str) for s in p['source_ids']))
        _require(len(set(p['source_ids'])) == len(p['source_ids']))
        for sid in p['source_ids']:
            ref('sources', sid, r['cid'])
        if p['revision_id'] is not None:
            ref('artifacts', p['revision_id'], r['cid'])
        if 'wire' in p:
            w = p['wire']
            _require(isinstance(w, dict) and set(w) == {'prompt', 'intent', 'source_ids', 'revision_id'} |
                     ({'branch_from'} if 'branch_from' in p else set()) |
                     ({'report_target'} if 'report_target' in p else set()) |
                     ({'analysis_refs'} if analysis_reports and 'analysis_refs' in w else set()))
            if 'analysis_refs' in w:
                _require('analysis_refs' in p and p['intent'] == 'report')
            _require(w.get('branch_from') == p.get('branch_from'))
            if 'report_target' in p:
                _require(w['report_target'] == p['report_target'])
            _require(isinstance(w['source_ids'], list) and len(w['source_ids']) <= 8)
            if 'report_target' in p:
                _require(all(isinstance(sid, str) for sid in w['source_ids']) and
                         len(set(w['source_ids'])) == len(w['source_ids']))
            _require(w['prompt'] == p['prompt'] and w['intent'] == p['intent'] and w['revision_id'] == p['revision_id'])
            for sid in w['source_ids']:
                ref('sources', sid, r['cid'])
        if analysis_reports and p['intent'] == 'report':
            from .office_analysis_report import check_material_budget, merge_references
            predecessor_refs, predecessor_ids = [], []
            if p['revision_id'] is not None:
                prior = ref('artifacts', p['revision_id'], r['cid'])
                prior_run = ref('runs', prior['run_id'], r['cid'])
                _require(prior_run['status'] == 'completed' and
                         run_positions[prior_run['id']] < run_positions[r['id']])
                predecessor_refs = payloads[prior_run['id']].get('analysis_refs', [])
                predecessor_ids = payloads[prior_run['id']]['source_ids']
            expected_refs = merge_references(
                *[payloads[history_id].get('analysis_refs', []) for history_id in prefix],
                predecessor_refs, p.get('wire', {}).get('analysis_refs', []))
            _require(p.get('analysis_refs', []) == expected_refs)
            if 'analysis_refs' in p or expected_refs:
                _require('analysis_refs' in p and 'history_run_ids' in p and 'wire' in p)
                if expected_refs:
                    _require('confirmation' in p)
                disclosed = [sid for history_id in prefix for sid in payloads[history_id]['source_ids']]
                expected_ids = list(dict.fromkeys(disclosed + predecessor_ids + w['source_ids']))
                _require(p['source_ids'] == expected_ids)
                results = report_results(r['cid'], expected_refs)
                check_material_budget([ref('sources', sid, r['cid']) for sid in expected_ids], results)
                target_contexts[r['id']] = request_context(r['cid'], p)
        if 'report_target' in p:
            # Reconstruct admission independently of the normalized payload,
            # context and artifact manifest, which can be tampered together.
            # prefix is the active history before this run, including branches.
            disclosed = [sid for history_id in prefix
                         for sid in payloads[history_id]['source_ids']]
            predecessor_ids = payloads[previous_run['id']]['source_ids']
            expected_ids = list(dict.fromkeys(disclosed + predecessor_ids + w['source_ids']))
            _require(len(expected_ids) <= 8 and p['source_ids'] == expected_ids)
            _require(sum(len(ref('sources', sid, r['cid'])['text'].encode('utf-8'))
                         for sid in expected_ids) <= MAX_INPUT_BYTES)
            target_contexts[r['id']] = request_context(r['cid'], p)
        if 'prepared_context' in p:
            from .office_context import PreparedOfficeTurn
            prepared = p['prepared_context']
            _require(data['database_version'] in (5, 6, 7, 8) and isinstance(prepared, dict) and set(prepared) == {'messages', 'payload', 'manifest'})
            PreparedOfficeTurn.create(prepared['messages'], prepared['payload'], prepared['manifest'])
            manifest = prepared['manifest']
            _require(manifest.get('project_id') == data['project']['project_id'])
            _require(manifest.get('history_run_ids') == p.get('history_run_ids') and
                     manifest.get('query') == p['prompt'] and
                     prepared['payload'].get('model') == p.get('model_snapshot', {}).get('model'))
            selected = manifest.get('selected_history_run_ids')
            omitted = manifest.get('omitted_history_run_ids')
            _require(isinstance(selected, list) and isinstance(omitted, list) and omitted + selected == p['history_run_ids'])
            original_history = []
            for history_id in selected:
                for message in tables['messages']:
                    if message['cid'] == r['cid'] and message['run_id'] == history_id:
                        original_history.append(dict(role=message['role'], content=message['context']))
            actual_history = [m for m in prepared['messages'][:-1] if m['role'] != 'system']
            _require(actual_history == original_history)
            context = request_context(r['cid'], p)
            _require(manifest.get('pending_context') == context)
            memory_selected = manifest.get('memory_selected')
            _require(isinstance(memory_selected, list))
            if manifest.get('summary') is not None:
                from .office_context import validate_summary
                summary = manifest['summary']
                _require(isinstance(summary, dict) and summary.get('cid') == r['cid'])
                validate_summary(dict(summary, refs=encoded(summary['refs'])),
                    messages={m['id']: m for m in tables['messages']}, runs=maps['runs'], active_ids=p['history_run_ids'])
            from .office_context import pending_office_text
            context = pending_office_text(context, memory_selected, manifest.get('summary'))
            _require(prepared['messages'][-1]['content'] == context)
        payloads[r['id']] = p
    messages = {}
    last_id = 0
    for m in tables['messages']:
        _require(m['id'] > last_id)
        last_id = m['id']
        r = ref('runs', m['run_id'], m['cid'])
        _require(r['status'] == 'completed' and m['role'] in ('user', 'assistant'))
        _require(m['content'] == (r['reply'] if m['role'] == 'assistant' else payloads[r['id']]['prompt']))
        if m['role'] == 'assistant':
            _require(m['context'] == r['reply'])
        elif r['id'] in target_contexts:
            _require(m['context'] == target_contexts[r['id']])
        messages.setdefault(r['id'], []).append(m['role'])
    # Completed-run chronology is independently committed by the monotonically
    # allocated message IDs, not by the untrusted runs array order alone.
    completed = [r['id'] for r in tables['runs'] if r['status'] == 'completed']
    message_order = [(m['run_id'], m['role']) for m in tables['messages']]
    _require(message_order == [(rid, role) for rid in completed for role in ('user', 'assistant')])
    artifact_runs = set()
    for a in tables['artifacts']:
        r = ref('runs', a['run_id'], a['cid'])
        p = payloads[r['id']]
        _require(r['status'] == 'completed' and p['intent'] == 'report')
        expected_content = r['reply']
        if 'report_target' in p:
            from .office_report_revision import assemble_report
            expected_content = assemble_report(reader, a['cid'], p['revision_id'], p['report_target'], r['reply'])
        _require(a['content'] == expected_content)
        _require(a['run_id'] not in artifact_runs and a['predecessor'] == p['revision_id'])
        artifact_runs.add(a['run_id'])
        if a['predecessor'] is not None:
            prior = ref('artifacts', a['predecessor'], a['cid'])
            _require(prior['id'] != a['id'])
        sources = _payload(a['sources'])
        expected = []
        ordered = [s['id'] for s in tables['sources'] if s['cid'] == a['cid']]
        for sid in p['source_ids']:
            s = ref('sources', sid, a['cid'])
            expected.append(dict(id=sid, name=s['name'], sha256=s['sha256'], citation='S%d' % (ordered.index(sid) + 1)))
        _require(sources == expected)
    for r in tables['runs']:
        if r['status'] == 'completed':
            _require(messages.get(r['id']) == ['user', 'assistant'])
            _require((r['id'] in artifact_runs) == (payloads[r['id']]['intent'] == 'report'))
    checked = set()
    for aid in maps['artifacts']:
        chain = set()
        current = aid
        while current is not None and current not in checked:
            _require(current not in chain)
            chain.add(current)
            current = maps['artifacts'][current]['predecessor']
        checked.update(chain)
    if foundation:
        from .office_context import validate_project_metadata, validate_project_memory, validate_summary
        validate_project_metadata(data['project'])
        validate_project_memory(data['memory'], data['project']['project_id'])
        _require(isinstance(data['summaries'], list) and len(data['summaries']) <= 200)
        seen = set()
        for summary in data['summaries']:
            _require(isinstance(summary, dict) and isinstance(summary.get('cid'), str) and summary['cid'] not in seen and summary['cid'] in maps['conversations'])
            seen.add(summary['cid'])
            validate_summary(summary, messages=maps['messages'], runs=maps['runs'],
                             active_ids=active.get(summary['cid'], []))
    return data


def snapshot(store):
    """Take a consistent SQLite online snapshot under the store mutation lock."""
    with store.lock:
        if store.db.execute("SELECT 1 FROM runs WHERE status IN ('running','stopping')").fetchone():
            raise OfficeError('Wait for the active request before making a backup.', 409)
        size = store.db.execute('PRAGMA page_count').fetchone()[0] * store.db.execute('PRAGMA page_size').fetchone()[0]
        if size > MAX_BACKUP_BYTES:
            raise OfficeError('Workspace exceeds the 32 MiB backup limit.')
        with closing(sqlite3.connect(':memory:')) as copy:
            store.db.backup(copy)
            copy.row_factory = sqlite3.Row
            data = dict(database_version=copy.execute('PRAGMA user_version').fetchone()[0],
                        tables={name: [dict(r) for r in copy.execute('SELECT ' + ','.join(columns) + ' FROM ' + name + ' ORDER BY rowid')]
                                for name, columns in table_columns(copy.execute('PRAGMA user_version').fetchone()[0]).items()})
            if data['database_version'] in (5, 6, 7, 8):
                from .office_context import read_project_metadata, read_project_memory
                project = read_project_metadata(store)
                data.update(project=project,
                            summaries=[dict(r) for r in copy.execute('SELECT * FROM office_summaries ORDER BY rowid')],
                            memory=read_project_memory(store, project['project_id']))
    schema = {5: FOUNDATION_SCHEMA, 6: REPORT_SCHEMA, 7: ANALYSIS_SCHEMA, 8: ANALYSIS_REPORT_SCHEMA}.get(data['database_version'], SCHEMA)
    raw = encoded(dict(schema_version=schema, data=data,
                       sha256=hashlib.sha256(encoded(data).encode('utf-8')).hexdigest())).encode('utf-8')
    validate(raw)
    return raw


@contextmanager
def parent_directory(path):
    """Pin each parent without following links; never downgrade secure output I/O."""
    required = (os.open, os.mkdir, os.unlink, os.rmdir)
    if (not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_DIRECTORY') or
            any(fn not in os.supports_dir_fd for fn in required)):
        raise OfficeError('Office filesystem commands require no-follow directory-descriptor support.')
    path = Path(os.path.abspath(str(path)))
    if not path.name or path.name.startswith('.'):
        raise OfficeError('Choose a visible new file or directory name.')
    fd = None
    try:
        fd = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        for part in path.parent.parts[1:]:
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd, path.name
    except OSError as exc:
        raise OfficeError('Path is unavailable, linked or already exists.') from exc
    finally:
        if fd is not None:
            os.close(fd)


def _write_at(parent, name, raw):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(name, dir_fd=parent)
        raise


def write_new(path, raw):
    with parent_directory(path) as (parent, name):
        _write_at(parent, name, raw)
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def read_file(path, maximum=MAX_BACKUP_BYTES):
    with parent_directory(path) as (parent, name):
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
                raise OfficeError('Choose a bounded regular file, not a link.')
            data = stream.read(maximum + 1)
            if len(data) > maximum:
                raise OfficeError('File exceeds its size limit.')
            return data


def restore(raw, destination):
    """Validate entirely before creating a destination; never overwrite a workspace."""
    data = validate(raw)
    with tempfile.TemporaryDirectory(prefix='pocketchat-restore-') as tmp:
        store = OfficeStore(Path(tmp).resolve() / 'workspace')
        try:
            with store.db:
                store.db.execute('DROP TABLE office_project')
                store.db.execute('DROP TABLE office_summaries')
                if data['database_version'] in (5, 6, 7, 8):
                    from .office_context import create_project_schema
                    create_project_schema(store.db, data['project'])
                    store.db.executemany('INSERT INTO office_summaries VALUES(?,?,?,?)',
                                         [(r['cid'], r['revision'], r['content'], r['refs']) for r in data['summaries']])
                if data['database_version'] in (7, 8):
                    from .office_analysis_store import create_analysis_schema
                    create_analysis_schema(store.db)
                if data['database_version'] == 2:
                    store.db.execute('DROP TABLE conversations')
                    store.db.execute('CREATE TABLE conversations(id TEXT PRIMARY KEY,title TEXT,created REAL)')
                    store.db.execute('PRAGMA user_version=2')
                store.db.execute('PRAGMA user_version=%d' % data['database_version'])
                for name, columns in table_columns(data['database_version']).items():
                    query = 'INSERT INTO ' + name + '(' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')'
                    store.db.executemany(query, [[row[k] for k in columns] for row in data['tables'][name]])
        finally:
            store.close()
        database = (store.root / 'office.sqlite').read_bytes()
    with parent_directory(destination) as (parent, name):
        os.mkdir(name, 0o700, dir_fd=parent)
        directory = lock_fd = None
        lock_owned = False
        published = []
        try:
            directory = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            # Claim before publishing even the first SQLite byte. A competing
            # writer winning before this exclusive create makes restore refuse.
            lock_fd = os.open('office.lock', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
            import fcntl
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            lock_owned = True
            _write_at(directory, 'office.sqlite', database)
            published.append('office.sqlite')
            if data['database_version'] in (5, 6, 7, 8) and data['memory']:
                from .office_context import MEMORY_FILE
                from .memory_migration import _store_payload
                _write_at(directory, MEMORY_FILE, _store_payload(data['memory']))
                published.append(MEMORY_FILE)
        except BaseException:
            # Do not remove a lock acquired by a competing writer or its data.
            if lock_owned:
                for owned_name in published:
                    try:
                        os.unlink(owned_name, dir_fd=directory)
                    except FileNotFoundError:
                        pass
                os.unlink('office.lock', dir_fd=directory)
            try:
                os.rmdir(name, dir_fd=parent)
            except OSError:
                pass
            raise
        finally:
            if lock_fd is not None:
                os.close(lock_fd)
            if directory is not None:
                os.close(directory)
    return dict(conversations=len(data['tables']['conversations']),
                sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))


def upgrade(store):
    """Explicit schema upgrade; preserve a validated durable backup first."""
    with store.lock:
        version = store.db.execute('PRAGMA user_version').fetchone()[0]
        if version in (5, 6, 7, 8):
            from .office_context import read_project_metadata
            read_project_metadata(store)
            return dict(database_version=version, upgraded=False)
        if version not in (2, 3, 4):
            raise OfficeError('Unsupported office workspace version.')
        raw = snapshot(store)
        digest = hashlib.sha256(raw).hexdigest()
        name = 'office-v%d-before-upgrade-' % version + digest + '.json'
        target = store.root / name
        if target.exists() or target.is_symlink():
            if read_file(target) != raw:
                raise OfficeError('Existing upgrade backup does not match; workspace unchanged.')
        else:
            write_new(target, raw)
        if read_file(target) != raw:
            raise OfficeError('Upgrade backup readback failed; workspace unchanged.')
        # Readback is not a directory-entry durability barrier. Sync both new
        # and reused backup names before changing the database; failure is retryable.
        with parent_directory(target) as (parent, _):
            os.fsync(parent)
        # Explicit BEGIN: sqlite DDL must share the version update transaction.
        store.db.execute('BEGIN IMMEDIATE')
        try:
            if version == 2:
                store.db.execute('ALTER TABLE conversations ADD COLUMN archived INTEGER NOT NULL DEFAULT 0')
            from .office_context import create_project_schema
            create_project_schema(store.db)
            store.db.execute('PRAGMA user_version=5')
            store.db.commit()
        except BaseException:
            store.db.rollback()
            raise
        return dict(database_version=5, upgraded=True, backup=name, sha256=digest)


def upgrade_report_revisions(store):
    """Explicit v5-to-v6 admission after a durable independently checked backup."""
    with store.lock:
        version = store.db.execute('PRAGMA user_version').fetchone()[0]
        if version in (6, 7, 8):
            from .office_context import read_project_metadata
            read_project_metadata(store)
            return dict(database_version=version, upgraded=False)
        if version != 5:
            raise OfficeError('Run the existing verified-backup upgrade to version 5 first.', 409)
        raw = snapshot(store)
        digest = hashlib.sha256(raw).hexdigest()
        name = 'office-v5-before-report-revisions-' + digest + '.json'
        target = store.root / name
        if target.exists() or target.is_symlink():
            if read_file(target) != raw:
                raise OfficeError('Existing upgrade backup does not match; workspace unchanged.')
        else:
            write_new(target, raw)
        readback = read_file(target)
        if readback != raw or validate(readback)['database_version'] != 5:
            raise OfficeError('Upgrade backup readback failed; workspace unchanged.')
        with parent_directory(target) as (parent, _):
            os.fsync(parent)
        store.db.execute('BEGIN IMMEDIATE')
        try:
            store.db.execute('PRAGMA user_version=6')
            store.db.commit()
        except BaseException:
            store.db.rollback()
            raise
        return dict(database_version=6, upgraded=True, backup=name, sha256=digest)


def upgrade_analyses(store):
    """Explicit CSV admission with a durable, validated pre-upgrade checkpoint."""
    with store.lock:
        version = store.db.execute('PRAGMA user_version').fetchone()[0]
        if version in (7, 8):
            from .office_context import read_project_metadata
            from .office_analysis_store import require_analysis_schema
            read_project_metadata(store)
            require_analysis_schema(store)
            return dict(database_version=version, upgraded=False)
        if version not in (5, 6):
            raise OfficeError('Run the existing verified-backup upgrade to version 5 first.', 409)
        raw = snapshot(store)
        digest = hashlib.sha256(raw).hexdigest()
        name = 'office-v%d-before-csv-analyses-' % version + digest + '.json'
        target = store.root / name
        if target.exists() or target.is_symlink():
            if read_file(target) != raw:
                raise OfficeError('Existing upgrade backup does not match; workspace unchanged.')
        else:
            write_new(target, raw)
        readback = read_file(target)
        if readback != raw or validate(readback)['database_version'] != version:
            raise OfficeError('Upgrade backup readback failed; workspace unchanged.')
        with parent_directory(target) as (parent, _):
            os.fsync(parent)
        store.db.execute('BEGIN IMMEDIATE')
        try:
            from .office_analysis_store import create_analysis_schema
            create_analysis_schema(store.db)
            store.db.execute('PRAGMA user_version=7')
            store.db.commit()
        except BaseException:
            store.db.rollback()
            raise
        return dict(database_version=7, upgraded=True, backup=name, sha256=digest)


def upgrade_analysis_reports(store):
    """Enable immutable report references only after a durable version-seven backup."""
    from .office_analysis_store import require_analysis_schema
    with store.lock:
        version = store.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (7, 8):
            raise OfficeError("Explicitly enable CSV analyses before report references.", 409)
        require_analysis_schema(store)
        if version == 8:
            return dict(database_version=8, upgraded=False)
        raw = snapshot(store)
        digest = hashlib.sha256(raw).hexdigest()
        name = "office-v7-before-analysis-reports-" + digest + ".json"
        target = store.root / name
        if target.exists() or target.is_symlink():
            if read_file(target) != raw:
                raise OfficeError("Existing upgrade backup does not match; workspace unchanged.")
        else:
            write_new(target, raw)
        readback = read_file(target)
        if readback != raw or validate(readback)["database_version"] != 7:
            raise OfficeError("Upgrade backup readback failed; workspace unchanged.")
        with parent_directory(target) as (parent, _):
            os.fsync(parent)
        store.db.execute("BEGIN IMMEDIATE")
        try:
            # The immutable run payload is the single source of report references.
            # Eight gates their semantic contract; no duplicate mutable column.
            store.db.execute("PRAGMA user_version=8")
            store.db.commit()
        except BaseException:
            store.db.rollback()
            raise
        return dict(database_version=8, upgraded=True, backup=name, sha256=digest)
