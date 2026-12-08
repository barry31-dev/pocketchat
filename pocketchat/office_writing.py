"""Deterministic, editable writing briefs; composition never sends or saves."""
from __future__ import annotations

import copy
import json

from .office_store import OfficeError, text_value

TEMPLATES = (
    dict(id='email', title='Email draft',
         sections=['Subject', 'Greeting', 'Message', 'Requested action', 'Sign-off']),
    dict(id='weekly-report', title='Weekly report',
         sections=['Period', 'Progress', 'Risks', 'Next steps', 'Open questions']),
    dict(id='meeting-minutes', title='Meeting minutes',
         sections=['Date and participants', 'Topics', 'Decisions', 'Actions and owners', 'Open questions']),
    dict(id='project-report', title='Project report',
         sections=['Summary', 'Objectives', 'Progress and evidence', 'Risks', 'Next milestones']),
    dict(id='proposal', title='Proposal',
         sections=['Problem', 'Proposed approach', 'Alternatives', 'Resources and timeline', 'Success criteria']),
)
TONES = ('neutral', 'concise', 'formal', 'friendly')


def catalog():
    return dict(templates=copy.deepcopy(list(TEMPLATES)), tones=list(TONES))


def compose(body):
    if not isinstance(body, dict) or set(body) != {'template', 'audience', 'tone', 'brief'}:
        raise OfficeError('Invalid writing brief fields.')
    template = next((item for item in TEMPLATES if item['id'] == body['template']), None)
    if template is None:
        raise OfficeError('Choose a supported writing template.')
    if body['tone'] not in TONES:
        raise OfficeError('Choose a supported writing tone.')
    audience = text_value(body['audience'], 160, 'Audience')
    brief = text_value(body['brief'], 10000, 'Writing brief')
    prompt = ('Writing brief: ' + template['title'] + '\nAudience: ' + audience +
              '\nTone: ' + body['tone'] + '\n\nUse this structure:\n' +
              '\n'.join('- ' + section for section in template['sections']) +
              '\n\nUse the selected material and its source labels for supported claims. '
              'Do not invent facts, dates, owners, decisions or quantities. '
              'Mark missing information and unresolved questions explicitly. '
              'Follow the language requested in the user brief; otherwise use its language. '
              'Translate headings, labels and descriptions into the requested language; '
              'do not retain duplicate source-language labels unless bilingual output was requested. '
              'Keep proper names, identifiers and exact quotations when needed. '
              'Separate requirements and desired benefits from confirmed capabilities and results. '
              'A requirement is not evidence that an option satisfies it; '
              'mark unconfirmed capabilities explicitly, including in recommendations and tables. '
              'Produce an editable document draft. Do not send any email or take external actions.'
              '\n\nUser brief (JSON string):\n' + json.dumps(brief, ensure_ascii=False))
    return dict(prompt=text_value(prompt, 12000, 'Composed writing brief'))
