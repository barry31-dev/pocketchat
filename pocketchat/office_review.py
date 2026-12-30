"""Read-only, exact-version prompts for human review of saved reports."""
from __future__ import annotations

import hashlib

from .office_store import OfficeError

SCHEMA = 'pocketchat-report-review.v1'
NOTICE = ('Manual review of this saved version only; this is not automatic fact verification. '
          'Checkboxes are temporary and reset when this preview closes or changes. '
          'No review mark is saved or included in exports.')
CHECKS = (
    ('dates', 'Dates', 'Compare dates and deadlines with the supplied material; mark missing or uncertain dates in the draft.'),
    ('owners', 'Owners', 'Check names, responsibilities and commitments; keep an unassigned owner explicit.'),
    ('numbers', 'Numbers', 'Compare quantities, totals, units and percentages with the original material; do not infer missing values.'),
    ('conclusions', 'Conclusions', 'Check whether the material supports each conclusion and decision; distinguish inference from confirmed facts.'),
    ('requirements', 'Requirements', 'Keep requested features and proposed work distinct from confirmed capabilities and completed results.'),
)


def report_review(store, cid, aid):
    """Read owned source copies without recording a verdict or changing history."""
    with store.lock:
        artifact = store.artifact(cid, aid)
        materials = []
        for reference in artifact['sources']:
            source = store.source(cid, reference['id'])
            digest = hashlib.sha256(source['text'].encode('utf-8')).hexdigest()
            if (digest != reference['sha256'] or source['sha256'] != digest or
                    source['name'] != reference['name'] or
                    store.citation(cid, source['id']) != reference['citation']):
                raise OfficeError('Saved review material does not match its report source identity.', 409)
            materials.append(dict(reference, text=source['text']))
        result = dict(schema_version=SCHEMA, conversation_id=cid, version_id=aid,
                    content_sha256=hashlib.sha256(artifact['content'].encode('utf-8')).hexdigest(),
                    sources=artifact['sources'], materials=materials, notice=NOTICE,
                    checks=[dict(id=key, label=label, guidance=guidance)
                            for key, label, guidance in CHECKS])
        if 'analysis_refs' in artifact:
            from .office_analysis_report import REF_FIELDS, resolve_references
            refs = [{key: reference[key] for key in REF_FIELDS}
                    for reference in artifact['analysis_refs']]
            result.update(analysis_refs=artifact['analysis_refs'],
                          analyses=resolve_references(store, cid, refs))
        return result
