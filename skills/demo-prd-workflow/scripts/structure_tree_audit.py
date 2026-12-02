#!/usr/bin/env python3
"""Read-only rule-tree and overview ledger audit; not semantic or image recognition."""
import argparse
import json
import sys
from pathlib import Path


def audit(data, base=Path('.'), check_files=False):
    failures = []

    def fail(code, **fields):
        failures.append({'code': code, **fields})

    def records(key):
        value = data.get(key)
        if not isinstance(value, list):
            fail('missing-or-invalid-collection', collection=key)
            return []
        return value

    def index(rows, collection):
        result = {}
        for n, row in enumerate(rows):
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'].strip():
                fail('invalid-id', collection=collection, index=n)
                continue
            if row['id'] in result:
                fail('duplicate-id', collection=collection, id=row['id'])
            else:
                result[row['id']] = row
        return result

    def ids(row, key, owner):
        value = row.get(key)
        if not isinstance(value, list) or any(not isinstance(x, str) or not x for x in value):
            fail('invalid-id-list', id=owner, field=key)
            return []
        if len(value) != len(set(value)):
            fail('duplicate-in-id-list', id=owner, field=key)
        return value

    nodes = records('nodes')
    module_rows = records('modules')
    overview_rows = records('overviewNodes')
    figure_rows = records('figures')
    node_map = index(nodes, 'nodes')
    modules = index(module_rows, 'modules')
    overviews = index(overview_rows, 'overviewNodes')
    figures = index(figure_rows, 'figures')
    if not nodes:
        fail('empty-rule-tree')

    seen, stack = set(), []
    for row in nodes:
        if not isinstance(row, dict) or row.get('id') not in node_map:
            continue
        nid, parent, level = row['id'], row.get('parentId'), row.get('level')
        if 'parentId' not in row:
            fail('parent-id-absent', id=nid)
        if not isinstance(row.get('text'), str) or not row['text'].strip():
            fail('missing-node-text', id=nid)
        if not isinstance(level, int) or isinstance(level, bool) or level < 0:
            fail('invalid-level', id=nid, level=level)
            seen.add(nid)
            continue
        if parent is None:
            if level != 0:
                fail('root-level-not-zero', id=nid, level=level)
        elif parent not in node_map:
            fail('unknown-parent', id=nid, parentId=parent)
        elif parent not in seen:
            fail('parent-not-before-child', id=nid, parentId=parent)
        else:
            pl = node_map[parent].get('level')
            if not isinstance(pl, int) or isinstance(pl, bool) or level != pl + 1:
                fail('level-not-parent-plus-one', id=nid, parentId=parent, level=level)
        if parent is not None and (level == 0 or level > len(stack) or stack[level - 1] != parent):
            fail('noncontiguous-branch', id=nid, parentId=parent)
        if level <= len(stack):
            stack = stack[:level] + [nid]
        else:
            # Preserve failure reporting without inventing missing ancestors.
            stack = []
        seen.add(nid)

    if 'expectedNodeIds' in data:
        expected = ids(data, 'expectedNodeIds', 'ledger')
        if set(expected) != set(node_map):
            fail('node-coverage-mismatch', missing=sorted(set(expected) - set(node_map)),
                 unexpected=sorted(set(node_map) - set(expected)))

    for fid, figure in figures.items():
        source = figure.get('sourcePath')
        if not isinstance(source, str) or not source:
            fail('missing-figure-source', id=fid)
        elif check_files and not (base / source).is_file():
            fail('figure-source-not-file', id=fid, sourcePath=source)

    for oid, overview in overviews.items():
        if overview.get('placement') != 'table':
            fail('overview-not-in-table', id=oid)
        children = ids(overview, 'childIds', oid)
        if not children:
            fail('empty-overview-children', id=oid)
        actual = [mid for mid, m in modules.items() if m.get('parentId') == oid]
        if children != actual:
            fail('overview-children-mismatch', id=oid, declared=children, actual=actual)
        refs = ids(overview, 'overviewFigureIds', oid)
        if not refs:
            fail('missing-overview-figures', id=oid)
        coverage = set()
        for fid in refs:
            fig = figures.get(fid)
            if fig is None:
                fail('unknown-overview-figure', id=oid, figureId=fid)
                continue
            if fig.get('kind') != 'overview':
                fail('overview-figure-kind-mismatch', id=oid, figureId=fid)
            covered = ids(fig, 'coveredChildIds', fid)
            outside = set(covered) - set(children)
            if outside:
                fail('figure-covers-unlisted-child', id=oid, figureId=fid, childIds=sorted(outside))
            coverage.update(covered)
        if set(children) != coverage:
            fail('overview-figure-coverage-mismatch', id=oid,
                 missing=sorted(set(children) - coverage), unexpected=sorted(coverage - set(children)))

    for mid, module in modules.items():
        parent = module.get('parentId')
        if parent not in overviews:
            fail('module-parent-without-overview', id=mid, parentId=parent)
        trail, cursor = set(), mid
        while cursor in modules:
            if cursor in trail:
                fail('overview-cycle', id=mid, repeatedId=cursor)
                break
            trail.add(cursor)
            cursor = modules[cursor].get('parentId')
        if module.get('kind', 'module') == 'module':
            refs = ids(module, 'detailFigureIds', mid)
            if not refs:
                fail('module-detail-absent', id=mid)
            for fid in refs:
                fig = figures.get(fid)
                if fig is None:
                    fail('unknown-detail-figure', id=mid, figureId=fid)
                elif fig.get('kind') != 'detail' or fig.get('moduleId') != mid:
                    fail('detail-figure-owner-mismatch', id=mid, figureId=fid)

    return {
        'passed': not failures,
        'summary': {'ruleNodes': len(node_map), 'modules': len(modules),
                    'overviewNodes': len(overviews), 'figures': len(figures), 'failures': len(failures)},
        'failures': failures,
        'limit': 'Validates declared tree order, parent levels, expected IDs, table placement and figure references/coverage only. Does not prove semantic parentage, source completeness, actual DOCX placement/levels, image content, rendering, business behavior, or DingTalk import. Human item-by-item semantic and visual review is required.'
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('ledger')
    ap.add_argument('--check-files', action='store_true')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    path = Path(args.ledger).resolve()
    out = Path(args.out).resolve()
    if path == out:
        ap.error('Report path must differ from read-only input ledger')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('Ledger must be a JSON object')
        report = audit(data, path.parent, args.check_files)
    except (OSError, ValueError, TypeError) as error:
        report = {'passed': False, 'summary': {'failures': 1},
                  'failures': [{'code': 'invalid-input', 'message': str(error)}]}
    report['ledger'] = str(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'report': str(out), 'passed': report['passed'], **report['summary']}, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
