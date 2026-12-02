"""Check declared literal UI copy against current source and PRD payload.

Does not discover copy, evaluate templates, prove visibility, or judge prose.
"""
import argparse
import json
from pathlib import Path


def audit(catalog, payload):
    failures, checked = [], []
    items = {}
    for chapter in payload.get('chapters', []):
        for page in chapter.get('pages', []):
            for module in page.get('modules', []):
                for group in module.get('groups', []):
                    for item in group.get('items', []):
                        key = item.get('itemId')
                        if key in items:
                            failures.append({'id': key, 'error': 'duplicate payload itemId'})
                        items[key] = item.get('text', '')
    entries = catalog.get('entries', [])
    if not entries:
        failures.append({'error': 'empty copy catalog'})
    seen, bound = set(), set()
    for entry in entries:
        eid = entry.get('id')
        errors = []
        if not isinstance(eid, str) or not eid.strip() or eid in seen:
            errors.append('missing or duplicate copy id')
        seen.add(eid)
        for key in ('uiLocation', 'displayCondition', 'sourceRole', 'documentRole'):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                errors.append('missing ' + key)
        if entry.get('sourceRole') != entry.get('documentRole'):
            errors.append('source and document roles differ')
        value = entry.get('sourceText')
        if not isinstance(value, str) or not value:
            errors.append('sourceText must be a nonempty exact literal')
        try:
            source = entry['source']
            path = Path(source['path'])
            start, end = source['startLine'], source['endLine']
            if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool) or start < 1 or end < start:
                raise ValueError('invalid source line range')
            lines = path.read_text(encoding='utf-8').splitlines()
            if end > len(lines):
                raise ValueError('source line range exceeds file')
            excerpt = '\n'.join(lines[start - 1:end])
            if value not in excerpt:
                errors.append('exact literal not found in declared source range')
        except (KeyError, OSError, ValueError, TypeError) as exc:
            errors.append('unreadable source: ' + str(exc))
        bindings = entry.get('bindings', [])
        fragments = []
        if not isinstance(bindings, list) or not bindings:
            errors.append('copy requires at least one exact body binding')
            bindings = []
        for binding in bindings:
            iid = binding.get('itemId')
            if iid not in items:
                errors.append('body item not found: ' + str(iid))
                continue
            text = items[iid]
            prefix, suffix = binding.get('prefix', ''), binding.get('suffix', '')
            if not isinstance(prefix, str) or not isinstance(suffix, str):
                errors.append('binding prefix and suffix must be strings')
                continue
            slot = (iid, prefix, suffix)
            if slot in bound:
                errors.append('same body copy binding reused: ' + str(iid))
            bound.add(slot)
            if not text.startswith(prefix) or not text.endswith(suffix):
                errors.append('body wrapper differs: ' + str(iid))
                continue
            stop = len(text) - len(suffix) if suffix else len(text)
            fragments.append(text[len(prefix):stop])
        actual = ''.join(fragments)
        if actual != value:
            errors.append('body copy differs from source literal')
        if errors:
            failures.append({'id': eid, 'errors': errors, 'sourceText': value, 'actualCopy': actual})
        checked.append({'id': eid, 'passed': not errors, 'bodyIds': [b.get('itemId') for b in bindings]})
    return {'passed': not failures, 'entryCount': len(entries), 'checked': checked, 'failures': failures,
            'limit': 'Checks only declared source literals and exact payload bindings. Does not parse UI templates, discover missing copy, verify visibility or dynamic templates, distinguish implied validation, or replace developer-audience review.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog', type=Path)
    parser.add_argument('--payload', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    report = audit(json.loads(args.catalog.read_text()), json.loads(args.payload.read_text()))
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({'passed': report['passed'], 'entryCount': report['entryCount'], 'failures': len(report['failures']), 'report': str(args.out)}, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
