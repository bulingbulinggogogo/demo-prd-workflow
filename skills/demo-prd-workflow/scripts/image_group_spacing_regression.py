#!/usr/bin/env python3
"""Exercise real gallery OOXML; rendered/native-app acceptance remains separate."""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile
from zoneinfo import ZoneInfo
from docx import Document
from lxml import etree as ET
from PIL import Image
from build_prd_docx import Builder

NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
      'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'}

def explicit_zero_distances(root):
    images = root.findall('.//wp:inline', NS)
    return bool(images) and all(all(im.get(a) == '0' for a in ('distT', 'distB', 'distL', 'distR')) for im in images)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    results = []
    def check(name, passed, **details):
        results.append({'name': name, 'passed': bool(passed), **details})
    with tempfile.TemporaryDirectory(prefix='image-group-spacing-') as temp:
        work = Path(temp)
        image = work / 'fixture.png'
        Image.new('RGB', (480, 1040), (80, 120, 170)).save(image)
        figures = {f'F{i}': {'figureId': f'F{i}', 'path': str(image), 'rawPath': str(image),
                    'caption': f'合成图{i}', 'scopeIds': ['S'], 'sourceIds': ['E'],
                    'maxWidthCm': 4.35, 'maxHeightCm': 10.4} for i in range(4)}
        owner = {'id': 'MODULE', 'figures': list(figures), 'figureGroups': [list(figures)],
                 'scopeIds': ['S'], 'sourceIds': ['E']}
        def build(gap, name):
            builder = Builder.__new__(Builder)
            builder.model = {'schemaVersion': '0.3.4', 'layout': {'imageGapCm': gap}}
            builder.base = work
            builder.doc = Document()
            builder.figures = deepcopy(figures)
            builder.placements, builder.anchors, builder.row_layout = [], [], []
            builder.bookmark_id = 0
            cell = builder.doc.add_table(rows=1, cols=3).rows[0].cells[1]
            builder.gallery(cell, owner, False)
            path = work / (name + '.docx')
            builder.doc.save(path)
            with ZipFile(path) as z:
                root = ET.fromstring(z.read('word/document.xml'))
            return builder, root
        positive, root = build(.3, 'positive')
        check('all_four_inline_distances_explicit_zero', explicit_zero_distances(root))
        check('four_images_retained', len(root.findall('.//wp:inline', NS)) == 4)
        check('positive_gap_uses_three_two_space_runs', root.xpath('count(//w:t[text()="  "])', namespaces=NS) == 3)
        check('default_positive_reserve_is_point_three_cm', positive.image_gap_reserve_cm() == .3)
        zero, zero_root = build(0, 'zero')
        check('zero_gap_has_no_spacer', not zero_root.xpath('//w:t[text()="  "]', namespaces=NS))
        check('zero_gap_keeps_four_images_and_explicit_distances', len(zero_root.findall('.//wp:inline', NS)) == 4 and explicit_zero_distances(zero_root))
        check('zero_gap_has_zero_reserve', zero.image_gap_reserve_cm() == 0)
        small, _ = build(.01, 'small')
        check('small_positive_reserve_is_clamped', small.image_gap_reserve_cm() == .3)
        owner['figureSpacingBeforeCm'] = {'F0': .7}
        padded, padded_root = build(.3, 'padded')
        before = padded_root.xpath('//w:p[w:r/w:drawing]/w:pPr/w:spacing', namespaces=NS)[0]
        check('local_caption_padding_is_actually_written_after_formatting', before is not None and abs(int(before.get('{'+NS['w']+'}before','0'))-round(.7*1440/2.54))<=1)
        check('padding_preserves_same_actual_row_and_cell', len(padded_root.findall('.//w:tr',NS))==1 and len(padded_root.findall('.//w:tc',NS))==3 and len(padded_root.findall('.//wp:inline',NS))==4)
        owner['figureSpacingBeforeCm'] = {'F0': 3.1}
        rejected=False
        try:build(.3, 'unbounded')
        except ValueError:rejected=True
        check('unbounded_padding_rejected',rejected)
        owner.pop('figureSpacingBeforeCm')
        mutated = deepcopy(root)
        del mutated.find('.//wp:inline', NS).attrib['distL']
        check('missing_distance_negative_detected', not explicit_zero_distances(mutated))
        mutated = deepcopy(root)
        mutated.find('.//wp:inline', NS).set('distR', '114300')
        check('nonzero_distance_negative_detected', not explicit_zero_distances(mutated))
        small.figures = deepcopy(figures)
        for figure in small.figures.values():
            figure['maxWidthCm'] = 4.8
            figure['maxHeightCm'] = 12
        rejected = False
        try:
            small.figure_groups(owner, False)
        except ValueError:
            rejected = True
        check('small_reserve_cannot_admit_oversized_explicit_group', rejected)
        positive.model['layout']['imageGapCm'] = -1
        rejected = False
        try:
            positive.image_gap_reserve_cm()
        except ValueError:
            rejected = True
        check('negative_gap_rejected', rejected)
    report = {'status': 'passed' if all(r['passed'] for r in results) else 'failed',
              'passed': sum(r['passed'] for r in results), 'total': len(results),
              'scope': 'actual generated Word OOXML and gallery width reservation; no native Word or device acceptance',
              'results': results}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%y%m%d_%H%M')
    output = args.out_dir / f'图组间距回归_v0.3.4_{stamp}.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'passed': report['passed'], 'total': report['total'], 'report': str(output)}, ensure_ascii=False))
    return 0 if report['status'] == 'passed' else 1

if __name__ == '__main__':
    raise SystemExit(main())
