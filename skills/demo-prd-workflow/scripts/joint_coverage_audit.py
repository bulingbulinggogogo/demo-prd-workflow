"""Read source, payload, DOCX and capture files for an independent UI inventory.

Does not discover source facts or recognize image content. See the schema in
references/joint-coverage-audit.md. A validation pass is distinct from complete
coverage; blocked and excluded rows never count as documented completion.
"""
import argparse
import hashlib
import json
import posixpath
import re
import struct
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile, ZipFile

NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'p': 'http://schemas.openxmlformats.org/package/2006/relationships',
}
W = '{' + NS['w'] + '}'
R = '{' + NS['r'] + '}'
HEX = re.compile(r'^[0-9a-f]{64}$')


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def sha(binary):
    return hashlib.sha256(binary).hexdigest()


def text(element):
    return ''.join(x.text or '' for x in element.iter(W + 't'))


def image_size(binary):
    if binary.startswith(b'\x89PNG\r\n\x1a\n') and len(binary) >= 24:
        return struct.unpack('>II', binary[16:24])
    if binary.startswith(b'\xff\xd8'):
        offset = 2
        while offset + 3 < len(binary):
            if binary[offset] != 0xff:
                offset += 1
                continue
            marker = binary[offset + 1]
            offset += 2
            if marker in (0x00, 0x01, 0xd8) or 0xd0 <= marker <= 0xd9:
                continue
            length = struct.unpack('>H', binary[offset:offset + 2])[0]
            if length < 2 or offset + length > len(binary):
                break
            if marker in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7,
                          0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
                height, width = struct.unpack('>HH', binary[offset + 3:offset + 7])
                return width, height
            offset += length
    raise ValueError('capture must be a readable PNG or JPEG')


class Word:
    def __init__(self, path):
        with ZipFile(path) as z:
            if z.testzip() is not None:
                raise ValueError('DOCX CRC failed')
            self.parts = {name: z.read(name) for name in z.namelist()}
        self.root = __import__("docx_logical_rows").canonicalize(ET.fromstring(self.parts['word/document.xml']))
        self.parents = {child: parent for parent in self.root.iter() for child in parent}
        self.anchors = {}
        for bookmark in self.root.iter(W + 'bookmarkStart'):
            name = bookmark.get(W + 'name')
            if name in self.anchors:
                raise ValueError('duplicate DOCX bookmark: ' + str(name))
            self.anchors[name] = bookmark
        rels = ET.fromstring(self.parts['word/_rels/document.xml.rels'])
        self.rels = {}
        for relation in rels:
            if relation.get('TargetMode') == 'External':
                continue
            target = relation.get('Target', '')
            self.rels[relation.get('Id')] = (target.lstrip('/') if target.startswith('/')
                                            else posixpath.normpath('word/' + target))

    def ancestor(self, node, tag):
        while node is not None:
            if node.tag == tag:
                return node
            node = self.parents.get(node)
        return None

    def container(self, module_id=None, anchor=None):
        name = anchor or ('module_' + module_id if nonblank(module_id) else None)
        if not name:
            raise ValueError('moduleId or wordAnchor/anchor is required')
        bookmark = self.anchors.get(name)
        if bookmark is None:
            raise ValueError('DOCX anchor not found: ' + str(name))
        row = self.ancestor(bookmark, W + 'tr')
        if row is None:
            raise ValueError('supported DOCX anchor must be inside its table row: ' + str(name))
        return row

    def has_rule(self, value, module_id=None, anchor=None):
        row = self.container(module_id, anchor)
        return any(text(p) == value for p in row.iter(W + 'p'))

    def placements(self, media_part, caption, module_id=None, anchor=None):
        row = self.container(module_id, anchor)
        matches = []
        for paragraph in row.iter(W + 'p'):
            if caption not in text(paragraph):
                continue
            for blip in paragraph.findall('.//a:blip', NS):
                if self.rels.get(blip.get(R + 'embed')) != media_part:
                    continue
                fill = self.parents.get(blip)
                crop = fill.find('a:srcRect', NS) if fill is not None else None
                rect = {key: int(crop.get(key, '0')) if crop is not None else 0
                        for key in ('l', 't', 'r', 'b')}
                matches.append({'caption': text(paragraph), 'srcRect': rect})
        return matches


def audit(inventory, payload_path, docx_path, capture_index, base_dir):
    failures, blocked_rules, blocked_verifications, excluded = [], [], [], []
    checked_sources, checked_rules, checked_captures = [], [], []
    raw_cache, source_cache = {}, {}

    def fail(code, owner, detail):
        failures.append({'code': code, 'id': owner, 'detail': str(detail)})

    def list_ids(value, owner, field, allow_empty=False):
        if (not isinstance(value, list) or (not value and not allow_empty)
                or any(not nonblank(x) for x in value) or len(value) != len(set(value))):
            fail('invalid-id-list', owner, field)
            return []
        return value

    def index(records, owner):
        result = {}
        if not isinstance(records, list) or not records:
            fail('empty-or-invalid-registry', owner, 'expected a nonempty list')
            return result
        for entry in records:
            if not isinstance(entry, dict):
                fail('invalid-record', owner, 'expected object')
                continue
            key = entry.get('id')
            if not nonblank(key) or key in result:
                fail('missing-or-duplicate-id', owner, key)
            else:
                result[key] = entry
        return result

    def read_file(desc, owner, field, as_image=False):
        if not isinstance(desc, dict) or not nonblank(desc.get('path')):
            raise ValueError(field + ' needs a path and sha256')
        expected = desc.get('sha256')
        if not isinstance(expected, str) or not HEX.fullmatch(expected):
            raise ValueError(field + ' requires a lowercase SHA256')
        path = Path(desc['path']).expanduser()
        if not path.is_absolute():
            path = base_dir / path
        path = path.resolve()
        if path not in raw_cache:
            raw_cache[path] = path.read_bytes()
        binary = raw_cache[path]
        if sha(binary) != expected:
            raise ValueError(field + ' SHA256 mismatch: ' + str(path))
        dimensions = image_size(binary) if as_image else None
        if dimensions is not None and min(dimensions) <= 0:
            raise ValueError(field + ' has invalid image dimensions')
        return path, binary, expected, dimensions

    try:
        payload_binary = payload_path.read_bytes()
        payload = json.loads(payload_binary)
        word = Word(docx_path)
    except (OSError, ValueError, KeyError, BadZipFile, ET.ParseError) as exc:
        return {'passed': False, 'validationPassed': False, 'overallComplete': False,
                'failures': [{'code': 'unreadable-delivery', 'detail': str(exc)}]}
    body = {}
    for chapter in payload.get('chapters', []):
        for page in chapter.get('pages', []):
            for module in page.get('modules', []):
                for group in module.get('groups', []):
                    for item in group.get('items', []):
                        key = item.get('itemId')
                        if not nonblank(key) or key in body:
                            fail('duplicate-or-missing-body-id', key, 'actual payload')
                        else:
                            body[key] = {'text': item.get('text'), 'moduleId': module.get('id')}
    if not body:
        fail('empty-body', 'payload', 'no actual rules in supported chapters/pages/modules/groups/items')
    controls = index(inventory.get('controls'), 'controls')
    facts = index(inventory.get('facts'), 'facts')
    captures = index(capture_index.get('captures'), 'captures')
    states, state_owners = {}, {}
    for control_id, control in controls.items():
        local = index(control.get('states'), control_id + '.states')
        for sid, state in local.items():
            if sid in states:
                fail('duplicate-state-id', sid, 'state IDs must be globally unique')
            states[sid], state_owners[sid] = state, control_id

    for fid, fact in facts.items():
        control_id = fact.get('controlId')
        if control_id not in controls:
            fail('unknown-control', fid, control_id)
        state_ids = list_ids(fact.get('stateIds'), fid, 'stateIds')
        for sid in state_ids:
            if sid not in states or state_owners.get(sid) != control_id:
                fail('unknown-or-other-control-state', fid, sid)
        disposition = fact.get('disposition', 'documented')
        source_refs = fact.get('source')
        if not isinstance(source_refs, list) or not source_refs:
            fail('source-required', fid, 'source must be a nonempty list')
            source_refs = []
        for source in source_refs:
            try:
                path, binary, digest, _ = read_file(source, fid, 'source')
                if path not in source_cache:
                    source_cache[path] = binary.decode('utf-8').splitlines()
                lines = source_cache[path]
                start, end, literal = source.get('startLine'), source.get('endLine'), source.get('exactText')
                if (type(start) is not int or type(end) is not int or start < 1
                        or end < start or end > len(lines) or not nonblank(literal)):
                    raise ValueError('invalid source line range or exactText')
                if literal not in '\n'.join(lines[start - 1:end]):
                    raise ValueError('exactText does not exist in declared source lines')
                checked_sources.append({'factId': fid, 'path': str(path), 'sha256': digest,
                                        'startLine': start, 'endLine': end})
            except (OSError, ValueError, KeyError, TypeError, UnicodeError) as exc:
                fail('source-mismatch', fid, exc)
        bindings = fact.get('ruleBindings', [])
        if disposition == 'documented' and (not isinstance(bindings, list) or not bindings):
            fail('body-binding-required', fid, 'documented fact requires actual ruleBindings')
            bindings = []
        if not isinstance(bindings, list):
            fail('invalid-rule-bindings', fid, 'expected list')
            bindings = []
        for binding in bindings:
            try:
                iid, expected = binding.get('itemId'), binding.get('expectedText')
                if iid not in body or not nonblank(expected) or body[iid]['text'] != expected:
                    raise ValueError('actual payload rule missing or text changed: ' + str(iid))
                module_id, anchor = binding.get('moduleId'), binding.get('wordAnchor')
                if not nonblank(module_id) and not nonblank(anchor):
                    raise ValueError('moduleId or wordAnchor is required')
                if module_id is not None and module_id != body[iid]['moduleId']:
                    raise ValueError('binding module differs from actual payload module')
                if not word.has_rule(expected, module_id, anchor):
                    raise ValueError('exact paragraph absent from actual DOCX module row: ' + str(iid))
                checked_rules.append({'factId': fid, 'itemId': iid,
                                      'moduleId': body[iid]['moduleId'], 'wordAnchor': anchor})
            except (ValueError, KeyError, AttributeError, TypeError) as exc:
                fail('body-or-word-mismatch', fid, exc)

    capture_raw_hashes = {}
    for cid, capture in captures.items():
        try:
            state_ids = list_ids(capture.get('stateIds'), cid, 'stateIds')
            if any(sid not in states for sid in state_ids):
                raise ValueError('capture references unknown state')
            raw_path, _, raw_hash, raw_size = read_file(capture.get('raw'), cid, 'raw', True)
            crop_path, _, crop_hash, crop_size = read_file(capture.get('crop'), cid, 'crop', True)
            if not nonblank(capture.get('figureId')):
                raise ValueError('figureId is required')
            review = capture.get('review', {})
            if review.get('status') != 'verified' or not nonblank(review.get('reviewer')):
                raise ValueError('capture content requires a named verified visual review')
            if review.get('rawSha256') != raw_hash or review.get('cropSha256') != crop_hash:
                raise ValueError('visual review is not bound to actual raw/crop files')
            verified = list_ids(review.get('verifiedStateIds'), cid, 'review.verifiedStateIds')
            if not set(state_ids) <= set(verified):
                raise ValueError('capture content review does not cover every claimed state')
            placement = capture.get('word', {})
            part, caption, use = placement.get('mediaPart'), placement.get('captionText'), placement.get('use')
            if use not in ('raw', 'crop') or not nonblank(caption) or not nonblank(part):
                raise ValueError('word needs mediaPart, captionText and use=raw/crop')
            if part not in word.parts or sha(word.parts[part]) != (raw_hash if use == 'raw' else crop_hash):
                raise ValueError('actual DOCX media missing or differs from declared capture')
            placements = word.placements(part, caption, placement.get('moduleId'), placement.get('anchor'))
            if not placements:
                raise ValueError('media relation and caption absent from declared DOCX table row')
            rect = placement.get('srcRect', {'l': 0, 't': 0, 'r': 0, 'b': 0})
            if (not isinstance(rect, dict) or set(rect) != {'l', 't', 'r', 'b'}
                    or any(type(v) is not int or not 0 <= v <= 100000 for v in rect.values())
                    or rect['l'] + rect['r'] >= 100000 or rect['t'] + rect['b'] >= 100000):
                raise ValueError('invalid word.srcRect')
            if not any(p['srcRect'] == rect for p in placements):
                raise ValueError('actual native crop differs from word.srcRect')
            if any(rect.values()) and review.get('wordCropReviewed') is not True:
                raise ValueError('native crop needs an explicit visual wordCropReviewed check')
            capture_raw_hashes[cid] = raw_hash
            checked_captures.append({'captureId': cid, 'figureId': capture['figureId'],
                                     'stateIds': state_ids, 'raw': str(raw_path), 'crop': str(crop_path),
                                     'rawSize': raw_size, 'cropSize': crop_size, 'mediaPart': part,
                                     'wordAnchor': placement.get('anchor'),
                                     'moduleId': placement.get('moduleId'), 'srcRect': rect})
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
            fail('capture-or-embedding-mismatch', cid, exc)

    successful_captures = {x['captureId'] for x in checked_captures}
    for sid, state in states.items():
        owner = state_owners[sid]
        disposition = state.get('disposition')
        reach = state.get('reachability')
        if disposition not in ('documented', 'blocked_rule', 'blocked_verification', 'excluded'):
            fail('invalid-state-disposition', sid, disposition)
        if reach not in ('reachable', 'unreachable', 'unverified'):
            fail('invalid-reachability', sid, reach)
        fact_ids = list_ids(state.get('factIds'), sid, 'factIds')
        for fid in fact_ids:
            fact = facts.get(fid)
            if fact is None or fact.get('controlId') != owner or sid not in fact.get('stateIds', []):
                fail('state-fact-mapping-mismatch', sid, fid)
            elif disposition == 'documented' and fact.get('disposition', 'documented') != 'documented':
                fail('documented-state-has-unresolved-fact', sid, fid)
        capture_ids = list_ids(state.get('captureIds', []), sid, 'captureIds', True)
        for cid in capture_ids:
            if cid not in captures or sid not in captures[cid].get('stateIds', []):
                fail('state-capture-mapping-mismatch', sid, cid)
            elif cid not in successful_captures:
                fail('state-capture-not-verified', sid, cid)
        if type(state.get('visibleChange')) is not bool:
            fail('visible-change-must-be-boolean', sid, state.get('visibleChange'))
        if disposition == 'documented':
            if reach != 'reachable':
                fail('documented-state-not-reachable', sid, reach)
            if state.get('visibleChange') is True and not capture_ids:
                fail('visible-state-needs-capture', sid, 'captureIds is empty')
            if state.get('visibleChange') is False:
                shared = list_ids(state.get('sharesVisualWith'), sid, 'sharesVisualWith')
                if not nonblank(state.get('reason')):
                    fail('shared-visual-needs-reason', sid, 'explain identical visible representation')
                for other in shared:
                    candidate = states.get(other, {})
                    if (other == sid or state_owners.get(other) != owner
                            or candidate.get('disposition') != 'documented'
                            or not candidate.get('captureIds')):
                        fail('invalid-shared-visual-state', sid, other)
        elif disposition in ('blocked_rule', 'blocked_verification', 'excluded'):
            if not nonblank(state.get('reason')):
                fail('unresolved-state-needs-reason', sid, disposition)
            entry = {'stateId': sid, 'controlId': owner, 'reason': state.get('reason')}
            if disposition == 'blocked_rule':
                if not nonblank(state.get('decisionId')):
                    fail('blocked-rule-needs-decision-id', sid, 'decisionId')
                blocked_rules.append(entry)
            elif disposition == 'blocked_verification':
                if not nonblank(state.get('verificationId')):
                    fail('blocked-verification-needs-id', sid, 'verificationId')
                blocked_verifications.append(entry)
            else:
                if reach != 'unreachable':
                    fail('excluded-state-must-be-unreachable', sid, reach)
                excluded.append(entry)
        exclusive = list_ids(state.get('exclusiveWith', []), sid, 'exclusiveWith', True)
        for other in exclusive:
            if other not in states or state_owners.get(other) != owner or other == sid:
                fail('invalid-exclusive-state', sid, other)
                continue
            own_raw = {capture_raw_hashes[c] for c in capture_ids if c in capture_raw_hashes}
            other_raw = {capture_raw_hashes[c] for c in states[other].get('captureIds', [])
                         if c in capture_raw_hashes}
            if own_raw & other_raw:
                fail('exclusive-states-reuse-static-raw', sid, other)
    for fid, fact in facts.items():
        for sid in fact.get('stateIds', []):
            if sid in states and fid not in states[sid].get('factIds', []):
                fail('fact-not-mapped-back-from-state', fid, sid)

    complete = not failures and not blocked_rules and not blocked_verifications and not excluded
    return {
        'passed': complete, 'validationPassed': not failures, 'overallComplete': complete,
        'sourceScope': inventory.get('scope'), 'sourceInventoryReview': inventory.get('sourceInventoryReview'),
        'actualPayloadSHA256': sha(payload_binary), 'actualDocxSHA256': sha(docx_path.read_bytes()),
        'controlCount': len(controls), 'stateCount': len(states), 'factCount': len(facts),
        'stateDispositions': dict(Counter(s.get('disposition') for s in states.values())),
        'checkedSources': checked_sources, 'checkedActualRules': checked_rules,
        'checkedCaptures': checked_captures, 'blockedRules': blocked_rules,
        'blockedVerifications': blocked_verifications, 'excluded': excluded, 'failures': failures,
        'limits': [
            'Reads actual files and declared source lines; does not discover omitted source branches.',
            'Source inventory independence/completeness and source-to-rule semantics require human review.',
            'Image SHA, native crop and placement checks do not recognize state content or prove useful focus.',
            'Named visual review is a hash-bound declaration; the reviewer must actually inspect the images.',
            'A complete result covers only this independently enumerated scope, not whole-product acceptance.',
        ],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('inventory', type=Path)
    p.add_argument('--payload', required=True, type=Path)
    p.add_argument('--docx', required=True, type=Path)
    p.add_argument('--captures', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    try:
        inventory = json.loads(a.inventory.read_text(encoding='utf-8'))
        captures = json.loads(a.captures.read_text(encoding='utf-8'))
        report = audit(inventory, a.payload, a.docx, captures, a.inventory.resolve().parent)
    except (OSError, ValueError, TypeError, KeyError, BadZipFile, ET.ParseError) as exc:
        report = {'passed': False, 'validationPassed': False, 'overallComplete': False,
                  'failures': [{'code': 'invalid-input', 'detail': str(exc)}]}
    a.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'overallComplete': report['overallComplete'],
                      'failureCount': len(report.get('failures', [])), 'report': str(a.out)},
                     ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
