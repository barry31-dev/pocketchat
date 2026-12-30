"""Lossless report blocks and exact text changes rebuilt from saved lineage."""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from difflib import SequenceMatcher

from .office_store import MAX_REPLY_BYTES, OfficeError, encoded, text_value

SCHEMA = 'pocketchat-report-document.v1'
MAX_ANCESTORS = 256
MAX_LINEAGE_BYTES = 8 * 1024 * 1024
MAX_BLOCKS = 2048
FENCE = re.compile(r' {0,3}(`{3,}|~{3,})')
HEADING = re.compile(r' {0,3}#{1,6}(?:[ \t]|$)')
LIST = re.compile(r' {0,3}(?:[-+*]|[0-9]{1,9}[.)])[ \t]')


def table_cells(line):
    # Deliberately recognize only simple pipe tables; keep all other text opaque.
    line = line.strip()
    if '|' not in line or '\\|' in line or '`' in line:
        return []
    return [cell.strip() for cell in line.strip('|').split('|')]


def _table_start(lines, index):
    if index + 1 >= len(lines):
        return False
    header, rule = table_cells(lines[index]), table_cells(lines[index + 1])
    return (len(header) >= 2 and len(rule) == len(header) and
            all(re.fullmatch(r':?-{3,}:?', cell) for cell in rule))


def _kind(lines, index):
    line = lines[index].rstrip('\r\n')
    if not line.strip():
        return 'separator'
    if FENCE.match(line):
        return 'code'
    if HEADING.match(line):
        return 'heading'
    if _table_start(lines, index):
        return 'table'
    if LIST.match(line):
        return 'list'
    return 'paragraph'


def iter_blocks(content):
    """Partition raw text for inspection/export without imposing lineage budgets."""
    text_value(content, MAX_REPLY_BYTES, 'Saved report')
    lines = content.splitlines(keepends=True)
    index = cursor = 0
    while index < len(lines):
        start = index
        kind = _kind(lines, index)
        index += 1
        if kind == 'code':
            marker = FENCE.match(lines[start]).group(1)
            closing = re.compile(r' {0,3}' + re.escape(marker[0]) +
                                 '{%d,}[ \t]*' % len(marker))
            while index < len(lines):
                line = lines[index].rstrip('\r\n')
                index += 1
                if closing.fullmatch(line):
                    break
        elif kind == 'table':
            index += 1  # Header rule is part of this one immutable table block.
            while index < len(lines) and table_cells(lines[index]):
                index += 1
        elif kind != 'heading':
            while index < len(lines):
                following = _kind(lines, index)
                if following != kind and not (kind == 'list' and following == 'paragraph'):
                    break
                index += 1
        text = ''.join(lines[start:index])
        yield dict(kind=kind, start=cursor, end=cursor + len(text), text=text)
        cursor += len(text)


def _blocks(content, cid, aid):
    blocks = []
    for block in iter_blocks(content):
        bid = hashlib.sha256(encoded([SCHEMA, cid, aid, len(blocks)]).encode('utf-8')).hexdigest()
        blocks.append(dict(id='b_' + bid, **block))
        if len(blocks) > MAX_BLOCKS:
            raise OfficeError('Report structure budget exceeded; use the saved preview or export.', 413)
    return blocks


def _signatures(blocks):
    return [(block['kind'], block['text']) for block in blocks]


def _inherit(previous, blocks):
    before, after = _signatures(previous), _signatures(blocks)
    if before == after:
        for old, new in zip(previous, blocks):
            new['id'] = old['id']
        return
    old_counts, new_counts = Counter(before), Counter(after)
    unique = {key: block['id'] for key, block in zip(before, previous)
              if old_counts[key] == 1 and new_counts[key] == 1}
    for key, block in zip(after, blocks):
        if key in unique:
            block['id'] = unique[key]


def report_document(store, cid, aid):
    """Read an owned immutable lineage; never persist a projection or send."""
    with store.lock:
        chain, seen, total = [], set(), 0
        current = aid
        while current is not None:
            if current in seen:
                raise OfficeError('Saved report lineage is invalid; comparison unavailable.', 409)
            if len(chain) >= MAX_ANCESTORS:
                raise OfficeError('Report lineage budget exceeded; use the saved preview or export.', 413)
            seen.add(current)
            artifact = store.artifact(cid, current)
            total += len(artifact['content'].encode('utf-8'))
            if total > MAX_LINEAGE_BYTES:
                raise OfficeError('Report lineage budget exceeded; use the saved preview or export.', 413)
            chain.append(artifact)
            current = artifact['predecessor']
        previous, blocks = [], []
        for artifact in reversed(chain):
            previous = blocks
            blocks = _blocks(artifact['content'], cid, artifact['id'])
            _inherit(previous, blocks)
        selected = chain[0]
        comparison = None
        if selected['predecessor'] is not None:
            matcher = SequenceMatcher(None, _signatures(previous), _signatures(blocks), autojunk=False)
            comparison = dict(base_version_id=selected['predecessor'], changes=[dict(
                kind=kind, before=previous[i:j], after=blocks[k:l])
                for kind, i, j, k, l in matcher.get_opcodes()])
        result = dict(schema_version=SCHEMA, conversation_id=cid, version_id=aid,
                    predecessor=selected['predecessor'],
                    content_sha256=hashlib.sha256(selected['content'].encode('utf-8')).hexdigest(),
                    sources=selected['sources'], blocks=blocks, comparison=comparison)
        if 'analysis_refs' in selected:
            result['analysis_refs'] = selected['analysis_refs']
        return result
