#!/usr/bin/env python3
"""Read-only normal-entry scope audit and explicit legacy-ledger projection.

Stable identities, source fingerprints and actual DOCX bookmarks are checked.
Ordinary words are never an exclusion blacklist. Screenshot meaning and normal
path completeness remain human judgements; file/region checks cannot identify UI.
"""
import argparse
import copy
import hashlib
import json
import re
import struct
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile, ZipFile

SCHEMA = 'demo-prd-visible-scope/1'
HEX = re.compile(r'^[0-9a-f]{64}$')
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
BINDINGS = ('routeIds', 'surfaceIds', 'controlIds', 'stateIds', 'factIds',
            'moduleIds', 'ruleIds', 'figureIds', 'decisionIds', 'verificationIds',
            'artifactIds', 'wordAnchors')
REFS = set(BINDINGS) - {'wordAnchors', 'artifactIds'}
REFS |= {x[:-1] for x in REFS} | {'scopeId', 'scopeIds', 'itemId', 'itemIds',
                                'wordAnchor', 'anchor', 'bookmark', 'captionBookmark', 'childIds', 'factIds',
                                'captureIds', 'exclusiveWith', 'sharesVisualWith'}
ACTIONS = {'entry', 'click', 'hover', 'input', 'select', 'scroll', 'keypress', 'wait'}
KEYS = {'Tab', 'Enter', 'Escape', 'Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft',
        'ArrowRight', 'Home', 'End', 'PageUp', 'PageDown', 'Backspace', 'Delete'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class Scope:
    def __init__(self, ledger, base):
        self.ledger, self.base = ledger, Path(base)
        self.failures, self.nodes, self.identities, self.sources = [], {}, {}, []
        self.check_ledger()

    def fail(self, code, owner, detail):
        self.failures.append({'code': code, 'id': owner, 'detail': str(detail)})

    def ids(self, value, owner, field, empty=True):
        if (not isinstance(value, list) or (not value and not empty)
                or any(not nonblank(x) for x in value) or len(value) != len(set(value))):
            self.fail('invalid-id-list', owner, field)
            return []
        return value

    def file(self, desc, owner):
        if not isinstance(desc, dict) or not nonblank(desc.get('path')) or not HEX.fullmatch(str(desc.get('sha256', ''))):
            raise ValueError('path and lowercase sha256 required')
        path = Path(desc['path']).expanduser()
        path = path if path.is_absolute() else self.base / path
        data = path.read_bytes()
        if sha(data) != desc['sha256']:
            raise ValueError('SHA256 mismatch: ' + str(path))
        return path.resolve(), data

    def check_ledger(self):
        if self.ledger.get('schemaVersion') != SCHEMA:
            self.fail('unsupported-schema', 'ledger', self.ledger.get('schemaVersion'))
        try:
            path, _ = self.file(self.ledger.get('baseline'), 'baseline')
            self.baseline = str(path)
        except (OSError, ValueError) as exc:
            self.fail('invalid-baseline', 'baseline', exc)
        entry = self.ledger.get('normalEntry', {})
        if not nonblank(entry.get('url')) or not nonblank(entry.get('description')):
            self.fail('normal-entry-required', 'ledger', 'url and description')
        rows = self.ledger.get('nodes')
        if not isinstance(rows, list) or not rows:
            self.fail('empty-scope', 'ledger', 'nodes must be nonempty')
            rows = []
        for row in rows:
            if not isinstance(row, dict) or not nonblank(row.get('id')) or row.get('id') in self.nodes:
                self.fail('invalid-or-duplicate-node', 'ledger', row)
                continue
            self.nodes[row['id']] = row
        for nid, row in self.nodes.items():
            self.identities.setdefault(nid, set()).add(nid)
            if row.get('kind') not in {'route', 'surface', 'control', 'state'}:
                self.fail('invalid-kind', nid, row.get('kind'))
            status = row.get('status')
            if status not in {'included', 'excluded', 'unverified'}:
                self.fail('invalid-status', nid, status)
            parent = row.get('parentId')
            if 'parentId' not in row or (parent is not None and parent not in self.nodes):
                self.fail('invalid-parent', nid, parent)
            elif status == 'included' and parent is not None and self.nodes[parent].get('status') != 'included':
                self.fail('included-child-of-nonincluded-parent', nid, parent)
            trail, cursor = set(), nid
            while cursor in self.nodes:
                if cursor in trail:
                    self.fail('scope-cycle', nid, cursor)
                    break
                trail.add(cursor)
                cursor = self.nodes[cursor].get('parentId')
            codes = {'normal_entry'} if status == 'included' else ({'unverified'} if status == 'unverified' else {'hidden', 'locked', 'manual_route_only', 'no_normal_path', 'outside_scope'})
            if row.get('reasonCode') not in codes or not nonblank(row.get('reason')):
                self.fail('invalid-reason', nid, 'reasonCode and specific reason required')
            source = row.get('source')
            if not isinstance(source, list) or not source:
                self.fail('source-required', nid, 'nonempty source evidence')
                source = []
            for desc in source:
                try:
                    path, binary = self.file(desc, nid)
                    lines = binary.decode('utf-8').splitlines()
                    start, end, exact = desc.get('startLine'), desc.get('endLine'), desc.get('exactText')
                    if (type(start) is not int or type(end) is not int or start < 1 or end < start
                            or end > len(lines) or not nonblank(exact) or exact not in '\n'.join(lines[start - 1:end])):
                        raise ValueError('source line range or exactText mismatch')
                    self.sources.append({'id': nid, 'path': str(path), 'sha256': desc['sha256']})
                except (OSError, ValueError, TypeError, AttributeError) as exc:
                    self.fail('invalid-source-evidence', nid, exc)
            bindings = row.get('bindings', {})
            if not isinstance(bindings, dict) or set(bindings) - set(BINDINGS):
                self.fail('invalid-bindings', nid, 'only documented binding fields allowed')
                bindings = {}
            for field, values in bindings.items():
                for value in self.ids(values, nid, field):
                    # Shared overview/caption identities may cover several scopes.
                    # Any excluded owner still poisons an actual artifact reference.
                    self.identities.setdefault(value, set()).add(nid)
        for nid, row in self.nodes.items():
            steps = row.get('normalPath', [])
            if not isinstance(steps, list):
                self.fail('invalid-normal-path', nid, 'expected list')
                steps = []
            if row.get('status') == 'included' and not steps:
                self.fail('included-needs-normal-path', nid, 'nonempty normalPath')
            for index, step in enumerate(steps):
                if not isinstance(step, dict) or step.get('action') not in ACTIONS:
                    self.fail('forbidden-path-operation', nid, step)
                    continue
                action, target = step['action'], step.get('target')
                if action == 'entry':
                    if index != 0 or target != entry.get('url') or set(step) - {'action', 'target'}:
                        self.fail('entry-must-be-designated-start', nid, step)
                else:
                    if target not in self.nodes or self.nodes[target].get('status') != 'included':
                        self.fail('path-target-not-included-node', nid, target)
                    allowed = {'action', 'target', 'value'} if action in {'input', 'select'} else ({'action', 'target', 'key'} if action == 'keypress' else {'action', 'target'})
                    if set(step) - allowed or (action == 'keypress' and step.get('key') not in KEYS):
                        self.fail('forbidden-path-operation', nid, step)
                if index == 0 and action != 'entry':
                    self.fail('path-must-start-at-normal-entry', nid, step)

    def owners(self, record, inherited=()):
        result = set()
        if not isinstance(record, dict):
            return set(inherited)
        for field, value in record.items():
            if field in {'scopeId', 'scopeIds'}:
                values = value if isinstance(value, list) else [value]
                for identity in values:
                    if not isinstance(identity, str) or identity not in self.nodes:
                        self.fail('unknown-scope-id', str(record.get('id', 'record')), identity)
                    else:
                        result.add(identity)
            elif field in REFS or field in {'id', 'itemId'}:
                values = value if isinstance(value, list) else [value]
                for identity in values:
                    if isinstance(identity, str) and identity in self.identities:
                        result.update(self.identities[identity])
        return result or set(inherited)

    def check_record_scope(self, record, owner, inherited=(), required=False):
        refs = self.owners(record, inherited)
        if required and not refs:
            self.fail('unmapped-artifact-record', owner, 'provide scopeIds or stable bindings')
        for sid in refs:
            if self.nodes[sid].get('status') != 'included':
                self.fail('nonincluded-artifact-reference', owner, sid)
        return refs

    def scan_json(self, data, label):
        counts = Counter()
        def walk(value, path, inherited=()):
            if isinstance(value, dict):
                # Identity-bearing content records must have an independently declared owner.
                required = any(k in value for k in ('id', 'itemId', 'moduleId', 'stateId', 'figureId', 'decisionId'))
                refs = self.check_record_scope(value, path, inherited, required)
                if required:
                    counts['records'] += 1
                for key, child in value.items():
                    if isinstance(child, (dict, list)):
                        walk(child, path + '.' + key, refs)
            elif isinstance(value, list):
                for i, child in enumerate(value):
                    walk(child, path + '[' + str(i) + ']', inherited)
        walk(data, label)
        return dict(counts)


def docx_audit(scope, path):
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError('DOCX CRC failed')
        parts = {name: archive.read(name) for name in archive.namelist() if name.startswith('word/') and name.endswith('.xml')}
    anchors, rows, scoped_rows = set(), 0, 0
    for part, binary in parts.items():
        root = ET.fromstring(binary)
        parents = {child: parent for parent in root.iter() for child in parent}
        for node in root.iter(W + 'bookmarkStart'):
            name = node.get(W + 'name', '')
            if name.startswith('_'):
                continue
            if name in anchors:
                scope.fail('duplicate-word-anchor', part, name)
            anchors.add(name)
            owners = scope.identities.get(name, set())
            if not owners:
                scope.fail('unmapped-word-anchor', part, name)
            elif any(scope.nodes[sid].get('status') != 'included' for sid in owners):
                scope.fail('nonincluded-word-anchor', part, name)
        for row in root.iter(W + 'tr'):
            if row.find(W + 'trPr/' + W + 'tblHeader') is not None:
                continue
            if not ''.join(x.text or '' for x in row.iter(W + 't')).strip() and not list(row.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}blip')):
                continue
            rows += 1
            names = [x.get(W + 'name') for x in row.iter(W + 'bookmarkStart')]
            if any(scope.identities.get(x) and all(scope.nodes[s]['status'] == 'included' for s in scope.identities[x]) for x in names):
                scoped_rows += 1
            else:
                scope.fail('unscoped-word-content-row', part, 'content row ' + str(rows))
    expected = {a for n in scope.nodes.values() if n.get('status') == 'included'
                for a in n.get('bindings', {}).get('wordAnchors', [])}
    for name in sorted(expected - anchors):
        scope.fail('included-word-anchor-missing', 'docx', name)
    return {'path': str(Path(path).resolve()), 'sha256': sha(Path(path).read_bytes()),
            'anchors': len(anchors), 'contentRows': rows, 'scopedRows': scoped_rows}


def image_size(binary):
    if binary[:8] == b'\x89PNG\r\n\x1a\n' and len(binary) >= 24:
        return struct.unpack('>II', binary[16:24])
    # JPEG dimensions use the same tested reader as the unchanged joint audit.
    from joint_coverage_audit import image_size as read_size
    return read_size(binary)


def captures_audit(scope, data):
    rows = data.get('captures')
    if not isinstance(rows, list):
        raise ValueError('captures must be an array')
    checked = []
    for row in rows:
        cid = str(row.get('id', 'capture'))
        refs = scope.check_record_scope(row, cid, required=True)
        try:
            raw_path, raw = scope.file(row.get('raw'), cid)
            crop_path, crop = scope.file(row.get('crop'), cid)
            rw, rh = image_size(raw)
            cw, ch = image_size(crop)
            review = row.get('scopeReview', {})
            if review.get('status') != 'verified' or not nonblank(review.get('reviewer')):
                raise ValueError('named actual visual scopeReview required')
            if review.get('rawSha256') != sha(raw) or review.get('cropSha256') != sha(crop):
                raise ValueError('scopeReview must bind actual raw and crop fingerprints')
            region = review.get('region', {})
            if (set(region) != {'x', 'y', 'width', 'height'} or any(type(v) is not int for v in region.values())
                    or region['x'] < 0 or region['y'] < 0 or region['width'] <= 0 or region['height'] <= 0
                    or region['x'] + region['width'] > rw or region['y'] + region['height'] > rh
                    or (region['width'], region['height']) != (cw, ch)):
                raise ValueError('region must describe the actual unscaled crop pixel rectangle in raw')
            visible = scope.ids(review.get('visibleScopeIds'), cid, 'visibleScopeIds', False)
            if review.get('excludedScopeIds') != []:
                raise ValueError('scopeReview must explicitly declare excludedScopeIds=[]')
            if not refs <= set(visible):
                raise ValueError('scopeReview does not cover every claimed scope')
            scope.check_record_scope({'scopeIds': visible}, cid, required=True)
            checked.append({'id': cid, 'raw': str(raw_path), 'crop': str(crop_path), 'region': region})
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
            scope.fail('invalid-capture-scope-evidence', cid, exc)
    return checked


def figure_ledger_audit(scope, data, docx=None):
    """Audit the new builder's actual placements plus hash-bound visual declarations."""
    scope.scan_json(data, 'figureLedger')
    placements = data.get('placements')
    if not isinstance(placements, list):
        raise ValueError('figure ledger requires placements array')
    if docx is not None and Path(data.get('docx', '')).resolve() != Path(docx).resolve():
        scope.fail('figure-ledger-docx-mismatch', 'figureLedger', data.get('docx'))
    word_parts = {}
    if docx is not None:
        with ZipFile(docx) as archive:
            word_parts = {name: archive.read(name) for name in archive.namelist()}
    captures = []
    reviews = data.get('scopeReviews', {})
    if not isinstance(reviews, dict):
        raise ValueError('scopeReviews must be an object keyed by instanceId or captureId')
    for row in placements:
        instance = row.get('instanceId')
        review = row.get('scopeReview', reviews.get(instance, reviews.get(row.get('captureId'), {})))
        captures.append({'id': instance, 'scopeIds': row.get('scopeIds', []), 'figureId': row.get('figureId'),
                         'raw': {'path': row.get('rawPath'), 'sha256': row.get('rawSha256')},
                         'crop': {'path': row.get('sourcePath'), 'sha256': row.get('sourceSha256')},
                         'scopeReview': review})
        if docx is not None:
            media = word_parts.get(row.get('mediaPart'))
            if media is None or sha(media) != row.get('mediaSha256') or sha(media) != row.get('sourceSha256'):
                scope.fail('actual-word-media-scope-mismatch', instance, row.get('mediaPart'))
    return captures_audit(scope, {'captures': captures})


def project(scope, data, kind):
    """Return a new legacy-shaped object; never mutate the supplied ledger.

    A mixed included/nonincluded record is rejected, rather than silently changing
    its meaning. Split atomic facts first. Excluded records are reported explicitly.
    """
    omitted = []
    registry_fields = {'bodyRuleIds', 'decisionIds', 'verificationIds'}
    record_lists = {'surfaces', 'coverageRows'} if kind == 'surface' else ({'controls', 'states', 'facts'} if kind == 'joint' else {'items'})
    def walk(value, path, inherited=()):
        if isinstance(value, dict):
            # A hidden state/fact may belong to an included parent control.
            # Its own identity decides omission; parent links do not promote it.
            primary = {}
            for key in ('id', 'itemId', 'scopeId', 'scopeIds'):
                if key in value:
                    primary[key] = value[key]
            own = scope.owners(primary)
            own_statuses = {scope.nodes[s]['status'] for s in own}
            if own_statuses and 'included' not in own_statuses:
                omitted.append({'path': path, 'scopeIds': sorted(own), 'statuses': sorted(own_statuses)})
                return None
            refs = scope.owners(value, inherited)
            statuses = {scope.nodes[s]['status'] for s in refs}
            if 'included' in statuses and statuses - {'included'}:
                scope.fail('mixed-scope-record-cannot-project', path, sorted(refs))
            if statuses and 'included' not in statuses:
                omitted.append({'path': path, 'scopeIds': sorted(refs), 'statuses': sorted(statuses)})
                return None
            result = {}
            for key, child in value.items():
                if key in registry_fields and isinstance(child, list):
                    for identity in child:
                        if identity not in scope.identities:
                            scope.fail('unmapped-projection-registry-id', path + '.' + key, identity)
                        elif any(scope.nodes[s]['status'] != 'included' for s in scope.identities[identity]):
                            omitted.append({'path': path + '.' + key, 'identity': identity,
                                            'scopeIds': sorted(scope.identities[identity]),
                                            'statuses': sorted({scope.nodes[s]['status'] for s in scope.identities[identity]})})
                    result[key] = [x for x in child if scope.identities.get(x) and all(scope.nodes[s]['status'] == 'included' for s in scope.identities[x])]
                elif isinstance(child, list):
                    result[key] = []
                    for i, entry in enumerate(child):
                        if key in record_lists and isinstance(entry, dict) and not scope.owners(entry, refs):
                            scope.fail('unmapped-projection-record', path + '.' + key, entry.get('id'))
                        projected = walk(entry, path + '.' + key + '[' + str(i) + ']', refs)
                        if projected is not None:
                            result[key].append(projected)
                elif isinstance(child, dict):
                    result[key] = walk(child, path + '.' + key, refs)
                else:
                    result[key] = copy.deepcopy(child)
            return result
        if isinstance(value, list):
            return [walk(x, path, inherited) for x in value]
        return copy.deepcopy(value)
    result = walk(data, kind)
    if result is not None:
        scope.scan_json(result, 'projection')
    return result, omitted


def audit(ledger, base, payload=None, docx=None, captures=None, confirmation=None, figure_ledger=None):
    scope = Scope(ledger, base)
    checked = {}
    for label, path in (('payload', payload), ('confirmation', confirmation)):
        if path is not None:
            checked[label] = scope.scan_json(read_json(path), label)
    if docx is not None:
        checked['docx'] = docx_audit(scope, docx)
    if captures is not None:
        checked['captures'] = captures_audit(scope, read_json(captures))
    if figure_ledger is not None:
        checked['figureLedger'] = figure_ledger_audit(scope, read_json(figure_ledger), docx)
    counts = dict(Counter(n.get('status') for n in scope.nodes.values()))
    passed = not scope.failures
    complete = passed and not counts.get('unverified', 0) and all(x is not None for x in (payload, docx, confirmation)) and (captures is not None or figure_ledger is not None)
    return {'passed': passed, 'scopeValidationPassed': passed, 'artifactScopeAuditComplete': complete,
            'scopeCounts': counts, 'checkedArtifacts': checked, 'checkedSources': scope.sources,
            'failures': scope.failures,
            'limits': ['Does not discover omitted nodes or prove normal path feasibility/completeness.',
                       'Stable identity checks do not classify ordinary prose or recognize screenshot UI.',
                       'An unmarked sentence inside an included Word row requires the separate Word/model audit and human source review.',
                       'Capture scopeReview is a hash-bound human declaration, not machine visual recognition.',
                       'Pass is scope validation only; legacy coverage and Word/model audits remain separate gates.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    ap = sub.add_parser('audit')
    ap.add_argument('ledger', type=Path)
    for field in ('payload', 'docx', 'captures', 'confirmation'):
        ap.add_argument('--' + field, type=Path)
    ap.add_argument('--figure-ledger', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    pp = sub.add_parser('project')
    pp.add_argument('ledger', type=Path)
    pp.add_argument('--kind', choices=('surface', 'joint', 'rules', 'confirmation'), required=True)
    pp.add_argument('--input', type=Path, required=True)
    pp.add_argument('--output', type=Path, required=True)
    pp.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    input_paths = [args.ledger] + [getattr(args, f, None) for f in ('payload', 'docx', 'captures', 'confirmation', 'figure_ledger', 'input')]
    outputs = [args.out] + ([args.output] if args.command == 'project' else [])
    if len({p.resolve() for p in outputs}) != len(outputs) or any(p.resolve() == q.resolve() for p in outputs for q in input_paths if q is not None):
        parser.error('outputs must differ from every read-only input and each other')
    if any(p.exists() for p in outputs):
        parser.error('refusing to overwrite an existing output; use a new timestamped path')
    try:
        ledger = read_json(args.ledger)
        if args.command == 'audit':
            report = audit(ledger, args.ledger.resolve().parent, args.payload, args.docx, args.captures, args.confirmation, args.figure_ledger)
        else:
            scope = Scope(ledger, args.ledger.resolve().parent)
            result, omitted = project(scope, read_json(args.input), args.kind)
            report = {'passed': not scope.failures, 'kind': args.kind,
                      'scopeClassificationComplete': not any(n.get('status') == 'unverified' for n in scope.nodes.values()),
                      'scopeLedgerSHA256': sha(args.ledger.read_bytes()),
                      'inputSHA256': sha(args.input.read_bytes()), 'omitted': omitted,
                      'failures': scope.failures, 'limit': 'Projection only; run the unchanged legacy checker on the projected input.'}
            if report['passed']:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                report['outputSHA256'] = sha(args.output.read_bytes())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, BadZipFile, ET.ParseError) as exc:
        report = {'passed': False, 'scopeValidationPassed': False, 'artifactScopeAuditComplete': False,
                  'failures': [{'code': 'invalid-input', 'detail': str(exc)}]}
    if args.ledger.is_file():
        report['scopeLedgerSHA256'] = sha(args.ledger.read_bytes())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'failureCount': len(report.get('failures', [])), 'report': str(args.out)}, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
