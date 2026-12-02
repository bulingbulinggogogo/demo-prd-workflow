"""Check a declared surface/control coverage ledger. Does not discover source UI."""
import argparse
import json
from collections import Counter
from pathlib import Path


def audit(data):
    failures = []

    def nonblank(value):
        return isinstance(value, str) and bool(value.strip())

    def has_source(value):
        return nonblank(value) or (isinstance(value, list) and bool(value)
                                   and all(nonblank(item) for item in value))

    def registry(key):
        values = data.get(key, [])
        if not isinstance(values, list) or any(not nonblank(value) for value in values):
            failures.append({'error': key + ' must be a list of nonblank IDs'})
            return set()
        if len(values) != len(set(values)):
            failures.append({'error': key + ' contains duplicate IDs'})
        return set(values)

    surfaces = data.get('surfaces', [])
    rows = data.get('coverageRows', [])
    body = registry('bodyRuleIds')
    decisions = registry('decisionIds')
    verifications = registry('verificationIds')
    sids, seen, covered_sids = set(), set(), set()
    for surface in surfaces:
        sid = surface.get('id')
        if not nonblank(sid) or sid in sids:
            failures.append({'id': sid, 'error': 'missing or duplicate surface id'})
        if nonblank(sid):
            sids.add(sid)
        for key in ('kind', 'name'):
            if not nonblank(surface.get(key)):
                failures.append({'id': sid, 'error': 'missing surface ' + key})
        if not has_source(surface.get('source')):
            failures.append({'id': sid, 'error': 'missing or invalid surface source'})
    if not rows:
        failures.append({'error': 'coverageRows must not be empty'})
    for row in rows:
        rid = row.get('id')
        def fail(message):
            failures.append({'id': rid, 'error': message})
        if not nonblank(rid) or rid in seen:
            fail('missing or duplicate coverage id')
        if nonblank(rid):
            seen.add(rid)
        sid = row.get('surfaceId')
        if not nonblank(sid) or sid not in sids:
            fail('unknown surfaceId')
        else:
            covered_sids.add(sid)
        for key in ('controlOrState', 'trigger'):
            if not nonblank(row.get(key)):
                fail('missing field ' + key)
        if not has_source(row.get('source')):
            fail('missing or invalid source')
        reach, status = row.get('reachability'), row.get('status')
        if reach not in ('reachable', 'unreachable', 'unverified'):
            fail('invalid reachability')
        if status not in ('documented', 'gap', 'unknown', 'excluded'):
            fail('invalid coverage status')
        refs = row.get('ruleIds', [])
        if not isinstance(refs, list) or any(not nonblank(x) or x not in body for x in refs):
            fail('invalid body rule references')
        if status == 'documented' and not refs:
            fail('documented item needs exact body rule reference')
        if status == 'gap' and reach == 'reachable':
            fail('reachable source-defined item is missing from PRD')
        if status == 'unknown':
            decision, verification = row.get('decisionId'), row.get('verificationId')
            if (decision is None) == (verification is None):
                fail('unknown needs exactly one decisionId or verificationId')
            elif decision is not None and (not nonblank(decision) or decision not in decisions):
                fail('unknown needs a registered decisionId')
            elif verification is not None and (not nonblank(verification) or verification not in verifications):
                fail('unknown needs a registered verificationId')
            if not nonblank(row.get('reason')):
                fail('unknown needs reason describing search scope and remaining uncertainty')
        if status == 'excluded' and (reach != 'unreachable' or not nonblank(row.get('reason'))):
            fail('excluded needs unreachable status and evidence in reason')
    for sid in sorted(sids - covered_sids):
        failures.append({'id': sid, 'error': 'declared surface needs at least one coverage row'})
    return {'passed': not failures, 'surfaceCount': len(surfaces), 'coverageRowCount': len(rows),
            'statuses': dict(Counter(x.get('status') for x in rows)),
            'reachability': dict(Counter(x.get('reachability') for x in rows)),
            'failures': failures,
            'limit': 'Only validates declared ledger and references. Does not prove complete UI discovery, source semantics, browser or product acceptance.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ledger', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    report = audit(json.loads(a.ledger.read_text()))
    a.out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
