#!/usr/bin/env python3
"""Check declared delivery scope and the actual product overview for v0.3.4.

The independent request record is not inferred from the authored outline. This
gate checks that record; its author must still verify what the user requested.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from zoneinfo import ZoneInfo
from lxml import etree as ET

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
WP = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
NS = {'w': W, 'wp': WP}
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def nonblank(v): return isinstance(v, str) and bool(v.strip())
def idlist(v, required=False):
    return isinstance(v, list) and (bool(v) or not required) and all(nonblank(x) for x in v) and len(v) == len(set(v))
def bm(kind, identity):
    clean = re.sub(r'[^A-Za-z0-9_]', '_', str(identity))[:15]
    return f'prd_{kind}_{clean}_{hashlib.sha256(str(identity).encode()).hexdigest()[:10]}'[:40]
def ancestor(e, name):
    while e is not None and e.tag != '{'+W+'}'+name: e = e.getparent()
    return e

def run(inventory_path, model_path, docx_path=None):
    errors, checks, inputs = [], Counter(), {}
    scope_type = None
    def check(ok, code, **ctx):
        checks[code] += 1
        if not ok: errors.append({'code': code, **ctx})
        return bool(ok)
    def result(required=True):
        return {'schemaVersion':'delivery-scope-report-v1', 'generatedAt':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'),
                'required':required, 'status':('failed' if errors else 'passed') if required else 'not_required',
                'validationPassed':not errors, 'actualWordChecked':'docx' in inputs, 'artifactType':scope_type,
                'inputs':inputs, 'checks':dict(checks), 'errors':errors, 'pending':[],
                'limits':['Checks the independently declared request and baseline; does not establish user authorization by itself.',
                          'Root count and names are not hardcoded. Source semantics and screenshot meaning require review.',
                          'A verification excerpt cannot prove completion of the independently declared full PRD.']}
    try:
        model_path, inventory_path = Path(model_path).resolve(), Path(inventory_path).resolve()
        model = json.loads(model_path.read_text()); inputs['model'] = digest(model_path)
        if model.get('schemaVersion') not in ('0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'): return result(False)
        inv = json.loads(inventory_path.read_text()); inputs['inventory'] = digest(inventory_path)
        check(model.get('coverageBindings',{}).get('inventorySha256') == inputs['inventory'], 'scope_inventory_frozen')
        expected, actual = inv.get('deliveryScope'), model.get('deliveryScope')
        if not check(isinstance(expected,dict) and isinstance(actual,dict),'delivery_scope_declared'): return result()
        scope_type = expected.get('artifactType')
        check(scope_type in ('full_prd','verification_excerpt'),'delivery_scope_type')
        check(actual.get('artifactType') == scope_type,'delivery_scope_matches_request',expected=scope_type,actual=actual.get('artifactType'))
        check(nonblank(expected.get('reason')) and idlist(expected.get('sourceIds'),True),'delivery_scope_request_basis')
        if scope_type == 'verification_excerpt':
            notice = actual.get('notice')
            check(nonblank(notice) and notice in model.get('title','') and bool(re.search(r'非完整|不是完整|不替代完整|not.{0,20}(full|complete)',notice,re.I)),'excerpt_scope_notice')
            check(bool(re.search(r'验证|片段|样稿|verification|excerpt|sample',model.get('title',''),re.I)),'excerpt_title_identified')
        products = [c for c in model.get('chapters',[]) if c.get('chapterType') == 'product']
        root_ids = [r.get('id') for r in inv.get('navigationRoots',[])]
        chapter_ids = [c.get('id') for c in products]
        if scope_type == 'full_prd':
            check(bool(products) and [c.get('navigationRootId') for c in products] == root_ids,'full_prd_roots_match_independent_inventory')
            baseline = expected.get('baselineModel')
            if baseline is not None:
                if check(isinstance(baseline,dict) and nonblank(baseline.get('path')),'scope_baseline_record'):
                    path = Path(baseline['path']); path = path if path.is_absolute() else inventory_path.parent/path
                    if check(path.is_file(),'scope_baseline_exists'):
                        check(digest(path) == baseline.get('sha256'),'scope_baseline_sha')
                        previous = json.loads(path.read_text())
                        old_roots = [{'id':c.get('navigationRootId'),'title':c.get('title')} for c in previous.get('chapters',[]) if c.get('chapterType') == 'product']
                        current_roots = [{'id':r.get('id'),'title':r.get('title')} for r in inv.get('navigationRoots',[])]
                        if old_roots != current_roots:
                            change = expected.get('structureChange',{})
                            check(isinstance(change,dict) and nonblank(change.get('reason')) and idlist(change.get('sourceIds'),True),'baseline_roots_preserved_or_authorized',expected=old_roots,actual=current_roots)
            ov = model.get('productOverview')
            if not check(isinstance(ov,dict),'full_prd_product_overview_required'): return result()
            oid = ov.get('id')
            check(nonblank(oid) and nonblank(ov.get('title')) and nonblank(ov.get('summary')),'product_overview_identity_and_summary')
            check(ov.get('bodyMode') != 'rules_only','product_overview_composition_enabled')
            simplify = lambda x: ''.join(c for c in str(x) if c.isalnum())
            check(simplify(ov.get('summary')) != simplify(ov.get('title')),'product_overview_summary_not_title')
            figures = ov.get('figures',[])
            check(idlist(figures,True),'product_overview_figures_required')
            figure_map = {f.get('figureId'):f for f in model.get('figures',[])}
            figure_ids = set(figure_map)
            root_by_id = {r.get('id'):r for r in inv.get('navigationRoots',[])}
            chapter_by_id = {c.get('id'):c for c in products}
            check(set(figures) <= figure_ids,'product_overview_figures_registered')
            entries = ov.get('overviewCoverage')
            covered = set()
            if check(isinstance(entries,list) and bool(entries),'product_overview_coverage_required'):
                for e in entries:
                    if not check(isinstance(e,dict),'product_overview_coverage_entry'): continue
                    children = e.get('childIds',[])
                    if check(idlist(children,True),'product_overview_child_ids'):
                        check(set(children) <= set(chapter_ids),'product_overview_only_product_roots',actual=children)
                        covered.update(children)
                        for cid in children:
                            rid=chapter_by_id.get(cid,{}).get('navigationRootId')
                            check(bool(set(root_by_id.get(rid,{}).get('sourceIds',[])) & set(figure_map.get(e.get('figureId'),{}).get('sourceIds',[]))),'product_overview_root_figure_source',chapterId=cid,figureId=e.get('figureId'))
                    check(e.get('figureId') in figures and nonblank(e.get('locatorText')),'product_overview_entry_figure_and_locator')
            check(covered == set(chapter_ids),'product_overview_all_roots_covered',expected=chapter_ids,actual=sorted(covered))
            if docx_path is not None:
                docx_path = Path(docx_path).resolve(); inputs['docx'] = digest(docx_path)
                with ZipFile(docx_path) as z: xml = __import__("docx_logical_rows").canonicalize(ET.fromstring(z.read('word/document.xml')))
                starts, ends = {}, {}
                for e in xml.xpath('//w:bookmarkStart',namespaces=NS): starts.setdefault(e.get('{'+W+'}name'),[]).append(e)
                for e in xml.xpath('//w:bookmarkEnd',namespaces=NS): ends[e.get('{'+W+'}id')] = e
                def marker(kind, ident):
                    found=starts.get(bm(kind,ident),[])
                    return found[0] if check(len(found)==1,'overview_word_anchor_unique',kind=kind,id=ident) else None
                def span(start):
                    if start is None:return []
                    end=ends.get(start.get('{'+W+'}id'))
                    if not check(end is not None and start.getparent()==end.getparent(),'overview_word_anchor_range'):return []
                    siblings=list(start.getparent());return siblings[siblings.index(start)+1:siblings.index(end)]
                overview=marker('ov',oid); row=ancestor(overview,'tr'); cells=row.findall('{'+W+'}tc') if row is not None else []
                if check(len(cells)==3,'overview_word_three_column_row'):
                    check(ancestor(overview,'tc')==cells[0],'overview_word_label_left')
                    summary=marker('summary',oid)
                    check(ancestor(summary,'tc')==cells[2],'overview_word_summary_right')
                    actual_summary=''.join(t.text or '' for e in span(summary) for t in e.iter('{'+W+'}t'))
                    check(actual_summary==ov.get('summary','').strip(),'overview_word_summary_exact')
                    child_positions=[]; order={e:i for i,e in enumerate(xml.iter())}
                    for cid in chapter_ids:
                        child=marker('child',oid+'__'+cid)
                        check(ancestor(child,'tc')==cells[2] and bool(span(child)),'overview_word_root_in_same_detail_cell',chapterId=cid)
                        if child is not None:child_positions.append((order[child],cid))
                    check([cid for _,cid in sorted(child_positions)]==chapter_ids,'overview_word_root_order')
                    drawings=cells[1].xpath('.//wp:inline',namespaces=NS)
                    check(len(drawings)==len(figures),'overview_word_image_count')
                    for fid in figures:
                        picture=marker('img',oid+'__'+fid);caption=marker('fig',oid+'__'+fid)
                        check(ancestor(picture,'tc')==cells[1] and ancestor(caption,'tc')==cells[1],'overview_word_figure_in_same_image_cell',figureId=fid)
                        drawings_in_span=[x for e in span(picture) for x in e.iter('{'+WP+'}inline')]
                        check(len(drawings_in_span)==1 and bool(span(caption)),'overview_word_image_and_caption_present',figureId=fid)
                    positions=[order[s] for c in products for s in starts.get(bm('heading',c.get('id')),[])]
                    check(overview is not None and len(positions)==len(products) and order[overview]<min(positions),'overview_word_precedes_product_chapters')
        check(digest(model_path)==inputs['model'] and digest(inventory_path)==inputs['inventory'],'delivery_scope_inputs_stable')
    except (OSError,ValueError,TypeError,KeyError,AttributeError,BadZipFile,ET.XMLSyntaxError) as exc:
        check(False,'delivery_scope_invalid_input',detail=str(exc))
    return result()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inventory',type=Path);p.add_argument('--model',type=Path,required=True);p.add_argument('--docx',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();r=run(a.inventory,a.model,a.docx);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({'status':r['status'],'errors':len(r['errors'])}));return int(not r['validationPassed'])
if __name__=='__main__':raise SystemExit(main())
