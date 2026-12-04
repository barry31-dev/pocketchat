"""Closed exact-version report targets and deterministic immutable splices."""
from __future__ import annotations

import hashlib
import re

from .office_report import report_document
from .office_store import MAX_REPLY_BYTES, OfficeError, identifier, text_value

SCHEMA = 'pocketchat-report-target.v1'
FIELDS = frozenset({'schema_version', 'version_id', 'block_id',
                    'content_sha256', 'block_sha256'})
_HASH = re.compile(r'[0-9a-f]{64}\Z')
_BLOCK = re.compile(r'b_[0-9a-f]{64}\Z')


def _descriptor(target, revision_id):
    if not isinstance(target, dict) or set(target) != FIELDS:
        raise OfficeError('Invalid report target fields.')
    if (target['schema_version'] != SCHEMA or target['version_id'] != revision_id or
            not isinstance(target['block_id'], str) or not _BLOCK.fullmatch(target['block_id']) or
            any(not isinstance(target[key], str) or not _HASH.fullmatch(target[key])
                for key in ('content_sha256', 'block_sha256'))):
        raise OfficeError('Invalid report target identity or digest.')
    identifier(revision_id)


def target_for(store, cid, version_id, block_id):
    """Freeze one non-separator block identity without requiring write capability."""
    identifier(version_id)
    if not isinstance(block_id, str) or not _BLOCK.fullmatch(block_id):
        raise OfficeError('Invalid report target block ID.')
    with store.lock:
        document = report_document(store, cid, version_id)
        matches = [block for block in document['blocks'] if block['id'] == block_id]
        if len(matches) != 1 or matches[0]['kind'] == 'separator':
            raise OfficeError('Choose one exact saved report block, not a separator.', 409)
        block = matches[0]
        return dict(schema_version=SCHEMA, version_id=version_id, block_id=block_id,
                    content_sha256=document['content_sha256'],
                    block_sha256=hashlib.sha256(block['text'].encode('utf-8')).hexdigest())


def resolve_target(store, cid, revision_id, target):
    """Recompute spans from owned saved lineage; never trust caller offsets."""
    _descriptor(target, revision_id)
    with store.lock:
        document = report_document(store, cid, revision_id)
        if document['content_sha256'] != target['content_sha256']:
            raise OfficeError('Saved report target content no longer matches.', 409)
        matches = [block for block in document['blocks'] if block['id'] == target['block_id']]
        if (len(matches) != 1 or matches[0]['kind'] == 'separator' or
                hashlib.sha256(matches[0]['text'].encode('utf-8')).hexdigest() != target['block_sha256']):
            raise OfficeError('Saved report target block no longer matches.', 409)
        return dict(matches[0])


def assemble_report(store, cid, revision_id, target, reply):
    """Return predecessor prefix + literal provider fragment + predecessor suffix."""
    text_value(reply, MAX_REPLY_BYTES, 'Reply')
    with store.lock:
        block = resolve_target(store, cid, revision_id, target)
        previous = store.artifact(cid, revision_id)['content']
        assembled = previous[:block['start']] + reply + previous[block['end']:]
        return text_value(assembled, MAX_REPLY_BYTES, 'Assembled report')


def request_envelope_target(store, cid, revision_id, target):
    """Bind the closed descriptor and exact saved block text in request context."""
    block = resolve_target(store, cid, revision_id, target)
    return dict(descriptor=dict(target), block=block['text'])
