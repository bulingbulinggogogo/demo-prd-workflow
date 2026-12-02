"""Validate rule-resolution ledger shape and reference consistency, not business truth."""
import argparse
import json
from collections import Counter
from pathlib import Path

MAPPING = {
    'known_applicable': {'closed_in_body', 'closed_existing_body'},
    'known_evidence_only': {'closed_evidence_only'},
    'known_change_proposal': {'pending_change'},
    'implementation_conflict': {'pending_conflict'},
    'missing_rule': {'pending_missing'},
    'out_of_scope': {'closed_excluded'},
}


def audit(data):
    failures, seen = [], set()
    body, decisions = set(data.get('bodyRuleIds', [])), set(data.get('decisionIds', []))
    items = data.get('items', [])
    if not isinstance(items, list) or not items:
        return {'passed': False, 'failures': ['items must be a nonempty list']}
    for row in items:
        rid = row.get('id', '')
        def fail(message):
            failures.append({'id': rid, 'message': message})
        for key in ('id', 'originalId', 'moduleId', 'question', 'classification', 'disposition', 'targetStatus'):
            if not isinstance(row.get(key), str) or not row[key].strip():
                fail('missing text field ' + key)
        if rid in seen:
            fail('duplicate atomic id')
        seen.add(rid)
        if rid != row.get('originalId') and not rid.startswith(str(row.get('originalId')) + '-'):
            fail('atomic id does not preserve original id')
        category, disposition = row.get('classification'), row.get('disposition')
        if category not in MAPPING or disposition not in MAPPING.get(category, set()):
            fail('classification and disposition mismatch')
        evidence = row.get('evidence')
        if not isinstance(evidence, list) or not evidence:
            fail('evidence or documented search scope required')
        else:
            for source in evidence:
                for key in ('path', 'location', 'kind', 'scope'):
                    if not isinstance(source.get(key), str) or not source[key].strip():
                        fail('evidence field missing ' + key)
                if not isinstance(source.get('behaviorVerified'), bool):
                    fail('behaviorVerified must be an explicit boolean')
        refs = row.get('bodyRuleIds', [])
        if not isinstance(refs, list) or any(ref not in body for ref in refs):
            fail('body rule reference not found')
        pending = str(disposition).startswith('pending_')
        if pending:
            if row.get('decisionId') not in decisions or not row.get('remainingQuestion'):
                fail('pending item needs actual decision reference and remaining question')
            if row.get('targetStatus') in ('confirmed', '已确认', 'supported_current_rule'):
                fail('pending item cannot be an effective target')
        elif row.get('decisionId') or row.get('remainingQuestion'):
            fail('closed item still asks for a decision')
        if category == 'known_applicable' and (not refs or not row.get('knownFacts')):
            fail('known rule needs known facts and body destination')
        if category == 'known_change_proposal' and not row.get('knownFacts'):
            fail('change proposal must state known current behavior')
        if category == 'known_evidence_only' and (not row.get('knownFacts') or not row.get('dispositionReason')):
            fail('evidence-only item needs known facts and reason for not entering formal rules')
    return {'passed': not failures, 'atomicItems': len(items),
            'categories': dict(Counter(r.get('classification') for r in items)),
            'dispositions': dict(Counter(r.get('disposition') for r in items)),
            'failures': failures,
            'limit': 'Checks declared fields and references only; does not verify source semantics, behavior or user approval.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    report = audit(json.loads(args.ledger.read_text()))
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
