#!/usr/bin/env python3
"""Read-only OOXML list audit. Structural match does not prove app import behavior."""
import argparse
from collections import Counter
import json
import re
import sys
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
W = '{' + NS['w'] + '}'
MANUAL = re.compile(r'^\s*(?:[●○•◦▪▫■□]\s*|(?:[0-9]+[.、)）]|[（(][0-9]+[)）]|[一二三四五六七八九十百]+[、)])\s*)\S')


def val(node, key='val', default=None):
    return node.get(W + key, default) if node is not None else default


def attrs(node):
    return {k.split('}')[-1]: v for k, v in node.attrib.items()} if node is not None else {}


def parse_zip(path):
    with zipfile.ZipFile(path) as z:
        def read(name):
            return ET.fromstring(z.read(name)) if name in z.namelist() else None
        return read('word/document.xml'), read('word/numbering.xml'), read('word/styles.xml')


def definitions(numbering):
    abstracts, nums = {}, {}
    if numbering is None:
        return abstracts, nums
    for a in numbering.findall('w:abstractNum', NS):
        abstracts[val(a, 'abstractNumId')] = {val(l, 'ilvl'): l for l in a.findall('w:lvl', NS)}
    for n in numbering.findall('w:num', NS):
        nums[val(n, 'numId')] = {
            'abstract': val(n.find('w:abstractNumId', NS)),
            'overrides': {val(o, 'ilvl'): o.find('w:lvl', NS) for o in n.findall('w:lvlOverride', NS)}
        }
    return abstracts, nums


def level_signature(level):
    if level is None:
        return None
    return {
        'numFmt': val(level.find('w:numFmt', NS)),
        'lvlText': val(level.find('w:lvlText', NS)),
        'lvlJc': val(level.find('w:lvlJc', NS)),
        'indent': attrs(level.find('w:pPr/w:ind', NS)),
        'tabs': [attrs(x) for x in level.findall('w:pPr/w:tabs/w:tab', NS)],
        'fonts': attrs(level.find('w:rPr/w:rFonts', NS)),
    }


def effective_num_pr(paragraph, styles):
    result, trail = {}, []
    style_id = val(paragraph.find('w:pPr/w:pStyle', NS))
    visited = set()
    while style_id and style_id not in visited and style_id in styles:
        visited.add(style_id)
        style = styles[style_id]
        trail.append((style_id, style.find('w:pPr/w:numPr', NS)))
        style_id = val(style.find('w:basedOn', NS))
    for sid, np in reversed(trail):
        if np is not None:
            for key in ['numId', 'ilvl']:
                node = np.find('w:' + key, NS)
                if node is not None:
                    result[key] = val(node)
                    result[key + 'Source'] = 'style:' + sid
    direct = paragraph.find('w:pPr/w:numPr', NS)
    if direct is not None:
        for key in ['numId', 'ilvl']:
            node = direct.find('w:' + key, NS)
            if node is not None:
                result[key] = val(node)
                result[key + 'Source'] = 'paragraph'
    if result.get('numId') not in (None, '0'):
        result.setdefault('ilvl', '0')
    return result


def composition_reference_bindings(model):
    """Only declared composition child identities can explain numeric labels."""
    from docx_structure_contract_audit import owners, direct_children, has_composition, bookmark_name, composition_text
    result = {}
    for owner in owners(model):
        if not has_composition(model, owner):
            continue
        for child in direct_children(owner):
            name = bookmark_name('child', owner['id'] + '__' + child['id'])
            result[name] = {'ownerId': owner['id'], 'childId': child['id'],
                'text': composition_text(child, model, owner.get("compositionMode")), 'level': '1'}
    return result


def classify_composition_reference(record, bindings):
    """Do not excuse typed bullets merely because a paragraph has numPr."""
    text = record.get('text', '')
    if not MANUAL.match(text) or not re.match(r'^\s*[0-9]+(?:\.[0-9]+)+\s+', text):
        return None
    matches = [(name, bindings[name]) for name in record.get('bookmarkNames', []) if name in bindings]
    if len(matches) != 1:
        return None
    name, expected = matches[0]
    if (record.get('bookmarkCounts', {}).get(name) != 1
            or text != expected['text']
            or record.get('numId') in (None, '0')
            or record.get('ilvl') != expected['level']
            or (record.get('definition') or {}).get('numFmt') != 'bullet'):
        return None
    return {'paragraph': record['paragraph'], 'text': text, 'bookmark': name,
        'ownerId': expected['ownerId'], 'childId': expected['childId'],
        'numId': record['numId'], 'ilvl': record['ilvl'],
        'classification': 'model_bound_composition_reference'}


def scan(path, scope):
    doc, numbering, style_xml = parse_zip(path)
    if doc is None:
        raise ValueError('Missing word/document.xml')
    abstracts, nums = definitions(numbering)
    styles = {} if style_xml is None else {val(x, 'styleId'): x for x in style_xml.findall('w:style', NS)}
    para_indexes = {id(p): i for i, p in enumerate(doc.iter(W + 'p'), 1)}
    bookmark_counts = Counter(val(b, 'name') for b in doc.iter(W + 'bookmarkStart'))
    cell_metadata, paragraph_cells = {}, {}
    for table_index, table in enumerate(doc.iter(W + 'tbl'), 1):
        for row_index, tr in enumerate(table.findall('w:tr', NS), 1):
            cells = tr.findall('w:tc', NS)
            if len(cells) < 3:
                continue
            cell_id = f'table{table_index}-row{row_index}'
            label = ''.join(t.text or '' for t in cells[0].iter(W + 't'))
            cell_metadata[cell_id] = {'cellId': cell_id, 'leftCellText': label,
                'tableHeader': tr.find('w:trPr/w:tblHeader', NS) is not None}
            for p in cells[-1].iter(W + 'p'):
                paragraph_cells[id(p)] = cell_id
    if scope == 'right-cell':
        ps = [p for p in doc.iter(W + 'p') if id(p) in paragraph_cells]
    else:
        ps = list(doc.iter(W + 'p'))
    # Nested tables may repeat a paragraph in ancestor cells.
    ps = list({id(p): p for p in ps}.values())
    records, invalid, manual, indent_conflicts = [], [], [], []
    for p in ps:
        text = ''.join(x.text or '' for x in p.iter(W + 't'))
        if not text.strip():
            continue
        n = effective_num_pr(p, styles)
        names = [val(b, 'name') for b in p.iter(W + 'bookmarkStart')]
        row = {'paragraph': para_indexes[id(p)], 'text': text, 'cellId': paragraph_cells.get(id(p)),
            'bookmarkNames': names, 'bookmarkCounts': {name: bookmark_counts[name] for name in names}, **n}
        nid, level = n.get('numId'), n.get('ilvl')
        if MANUAL.match(text):
            manual.append({'paragraph': row['paragraph'], 'text': text, 'hasNativeList': nid not in (None, '0')})
        if nid not in (None, '0'):
            num = nums.get(nid)
            aid = num['abstract'] if num else None
            row['abstractNumId'] = aid
            lvl = (num['overrides'].get(level) if num else None)
            if lvl is None:
                lvl = abstracts.get(aid, {}).get(level)
            row['definition'] = level_signature(lvl)
            row['paragraphIndent'] = attrs(p.find('w:pPr/w:ind', NS))
            base_ind = (row.get('definition') or {}).get('indent', {})
            def canonical(ind):
                d = dict(ind)
                if 'start' in d:
                    d['left'] = d.pop('start')
                return d
            actual_ind, wanted_ind = canonical(row['paragraphIndent']), canonical(base_ind)
            conflicting = {k: {'paragraph': v, 'definition': wanted_ind.get(k)}
                for k, v in actual_ind.items() if k in ('left', 'hanging', 'firstLine')
                and (k in wanted_ind and v != wanted_ind[k] or k == 'firstLine' and 'hanging' in wanted_ind or k == 'hanging' and 'firstLine' in wanted_ind)}
            if conflicting:
                indent_conflicts.append({'paragraph': row['paragraph'], 'cellId': row['cellId'], 'differences': conflicting})
            if not num or lvl is None:
                invalid.append({'paragraph': row['paragraph'], 'reason': 'Unresolved numId or ilvl', 'numId': nid, 'ilvl': level})
        records.append(row)
    per_cell = []
    for cell_id, meta in cell_metadata.items():
        prs = [p for p in records if p['cellId'] == cell_id]
        native = [p for p in prs if p.get('numId') not in (None, '0')]
        per_cell.append({**meta, 'nonemptyParagraphs': len(prs), 'nativeListParagraphs': len(native),
            'levels': {level: sum(x['ilvl'] == level for x in native) for level in sorted({x['ilvl'] for x in native})},
            'nonListParagraphs': [{'paragraph': x['paragraph'], 'text': x['text']} for x in prs if x.get('numId') in (None, '0')]})
    return {'file': str(Path(path).resolve()) if isinstance(path, (str, Path)) else '<in-memory DOCX>', 'scope': scope, 'perCellLevels': per_cell,
        'paragraphIndentConflicts': indent_conflicts, 'numberingDefinitions': {
        nid: {'abstractNumId': n['abstract'], 'levels': {lv: level_signature(n['overrides'].get(lv) if n['overrides'].get(lv) is not None else x) for lv, x in abstracts.get(n['abstract'], {}).items()}}
        for nid, n in nums.items()}, 'paragraphs': records, 'invalidReferences': invalid, 'typedMarkers': manual}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('docx')
    ap.add_argument('--model', help='Optional recursive PRD model; classify only exact child-bookmark/full-text/native-level composition references')
    ap.add_argument('--reference')
    ap.add_argument('--reference-num-id')
    ap.add_argument('--scope', choices=['document', 'right-cell'], default='right-cell')
    ap.add_argument('--require-level', action='append', default=[])
    ap.add_argument('--reject-manual-markers', action='store_true')
    ap.add_argument('--require-cell-level', action='append', default=[], help='Require a level in each non-header right cell')
    ap.add_argument('--reject-indent-conflicts', action='store_true')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    report = scan(args.docx, args.scope)
    bindings = {}
    if args.model:
        from docx_structure_contract_audit import load_model
        bindings = composition_reference_bindings(load_model(Path(args.model)))
        report['model'] = str(Path(args.model).resolve())
    confirmed = [result for row in report['paragraphs']
        if (result := classify_composition_reference(row, bindings)) is not None]
    report['confirmedCompositionReferences'] = confirmed
    confirmed_paragraphs = {x['paragraph'] for x in confirmed}
    report['unconfirmedTypedMarkers'] = [x for x in report['typedMarkers'] if x['paragraph'] not in confirmed_paragraphs]
    failures = list(report['invalidReferences'])
    listed = [x for x in report['paragraphs'] if x.get('numId') not in (None, '0')]
    seen = {x['ilvl'] for x in listed}
    for level in args.require_level:
        if level not in seen:
            failures.append({'reason': 'Required level absent', 'ilvl': level})
    for cell in report['perCellLevels']:
        if cell['tableHeader'] or not cell['nonemptyParagraphs']:
            continue
        for level in args.require_cell_level:
            if level not in cell['levels']:
                failures.append({'reason': 'Required level absent in cell', 'cellId': cell['cellId'], 'leftCellText': cell['leftCellText'], 'ilvl': level})
    if args.reject_indent_conflicts:
        failures.extend({'reason': 'Paragraph indentation overrides list definition', **x} for x in report['paragraphIndentConflicts'])
    if args.reject_manual_markers:
        failures.extend({'reason': 'Typed marker in paragraph text', **x} for x in report['unconfirmedTypedMarkers'])
    if args.reference:
        ref = scan(args.reference, 'document')
        ref_defs = ref['numberingDefinitions']
        if args.reference_num_id:
            ref_defs = {k: v for k, v in ref_defs.items() if k == args.reference_num_id}
            if not ref_defs:
                failures.append({'reason': 'Reference numId absent', 'numId': args.reference_num_id})
        allowed = {}
        for n in ref_defs.values():
            for lv, sig in n['levels'].items():
                allowed.setdefault(lv, []).append(sig)
        mismatches = []
        for p in listed:
            if p.get('definition') not in allowed.get(p['ilvl'], []):
                mismatches.append({'paragraph': p['paragraph'], 'ilvl': p['ilvl'], 'numId': p['numId'], 'reason': 'Level definition differs from reference'})
        report['reference'] = {'file': ref['file'], 'numIdFilter': args.reference_num_id, 'definitions': ref_defs}
        failures.extend(mismatches)
    report['summary'] = {'nonemptyParagraphs': len(report['paragraphs']), 'nativeListParagraphs': len(listed), 'levels': {lv: sum(x['ilvl'] == lv for x in listed) for lv in sorted(seen)}, 'failures': len(failures)}
    report['failures'] = failures
    report['passed'] = not failures
    report['limit'] = 'Read-only DOCX list structure audit. With --model, only a unique actual child bookmark, exact composition text and resolved native bullet level 1 explain a hierarchical numeric reference; native numPr alone never excuses typed markers. Without --model all original marker flags remain strict. Does not prove visual rendering, semantic completeness, full style indentation equivalence, or real DingTalk import.'
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'report': str(out.resolve()), 'passed': report['passed'], **report['summary']}, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
