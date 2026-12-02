#!/usr/bin/env python3
"""Synthetic full-document scope and actual-overview regression tests.

Temporary Word files check bookmarks, cells and drawings, not visual acceptance.
No product names, root count, screenshots or business rules are hardcoded.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from zoneinfo import ZoneInfo
from PIL import Image
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from lxml import etree as ET
from delivery_scope_audit import run, bm, W, WP, NS, ancestor

def fixture(count=2):
    roots=[{'id':f'N{i}','title':f'入口{i}','sourceIds':[f'SRC{i}']} for i in range(1,count+1)]
    chapters=[{'id':f'C{i}','title':r['title'],'chapterType':'product','navigationRootId':r['id']} for i,r in enumerate(roots,1)]
    figures=[{'figureId':f'F{i}','sourceIds':[f'SRC{i}'],'caption':f'入口画面{i}'} for i in range(1,count+1)]
    inv={'schemaVersion':'independent-coverage-v1','navigationRoots':roots,
         'deliveryScope':{'artifactType':'full_prd','reason':'独立请求完整稿的合成夹具，不是产品证据','sourceIds':['REQUEST']}}
    model={'schemaVersion':'0.3.4','title':'合成完整产品需求','deliveryScope':{'artifactType':'full_prd'},'chapters':chapters,'figures':figures,
           'productOverview':{'id':'PRODUCT','title':'产品总览','summary':'各入口提供不同的工作内容。','figures':[f['figureId'] for f in figures],
             'overviewCoverage':[{'figureId':f'F{i}','childIds':[f'C{i}'],'locatorText':f'入口{i}的完整画面。'} for i in range(1,count+1)]},'coverageBindings':{}}
    return inv,model

def write_word(model,path,image_path):
    doc=Document(); counter=0
    def mark(p,kind,identity,text=None,picture=False):
        nonlocal counter
        start=OxmlElement('w:bookmarkStart');start.set(qn('w:id'),str(counter));start.set(qn('w:name'),bm(kind,identity))
        end=OxmlElement('w:bookmarkEnd');end.set(qn('w:id'),str(counter));counter+=1;p._p.append(start)
        if picture:p.add_run().add_picture(str(image_path),width=Inches(.25))
        elif text is not None:p.add_run(text)
        p._p.append(end)
    ov=model['productOverview']; oid=ov['id']; table=doc.add_table(rows=1,cols=3);cells=table.rows[0].cells
    mark(cells[0].paragraphs[0],'ov',oid,ov['title']);mark(cells[2].paragraphs[0],'summary',oid,ov['summary'])
    for c in model['chapters']:
        if c['chapterType']=='product':mark(cells[2].add_paragraph(),'child',oid+'__'+c['id'],c['title'])
    for fid in ov['figures']:
        p=cells[1].add_paragraph();mark(p,'img',oid+'__'+fid,picture=True);mark(p,'fig',oid+'__'+fid,'图 '+fid)
    for c in model['chapters']:mark(doc.add_paragraph(),'heading',c['id'],c['title'])
    doc.save(path)

def mutate_word(path,kind):
    with ZipFile(path) as z:parts={name:z.read(name) for name in z.namelist()}
    root=ET.fromstring(parts['word/document.xml'])
    def marker(k,i):return root.xpath('//w:bookmarkStart[@w:name=$n]',namespaces=NS,n=bm(k,i))[0]
    ov=marker('ov','PRODUCT');row=ancestor(ov,'tr');table=row.getparent();cells=row.findall('{'+W+'}tc')
    if kind=='remove_row':table.remove(row)
    elif kind=='remove_table':table.getparent().remove(table)
    elif kind=='remove_overview_marker':ov.getparent().remove(ov)
    elif kind=='remove_picture':
        drawing=cells[1].xpath('.//w:drawing',namespaces=NS)[0];drawing.getparent().remove(drawing)
    elif kind=='move_picture_left':
        p=ancestor(marker('img','PRODUCT__F1'),'p');p.getparent().remove(p);cells[0].append(p)
    elif kind=='remove_caption_marker':
        x=marker('fig','PRODUCT__F1');x.getparent().remove(x)
    elif kind=='move_child_left':
        p=ancestor(marker('child','PRODUCT__C1'),'p');p.getparent().remove(p);cells[0].append(p)
    elif kind=='move_summary_middle':
        p=ancestor(marker('summary','PRODUCT'),'p');p.getparent().remove(p);cells[1].append(p)
    elif kind=='reorder_children':
        p=ancestor(marker('child','PRODUCT__C1'),'p');p.getparent().remove(p);cells[2].append(p)
    elif kind=='overview_after_chapters':
        body=table.getparent();body.remove(table);body.insert(len(body)-1,table)
    parts['word/document.xml']=ET.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        for name,data in parts.items():z.writestr(name,data)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out-dir',type=Path,required=True);args=p.parse_args();results=[]
    with tempfile.TemporaryDirectory(prefix='delivery-scope-regression-') as td:
        work=Path(td); image=work/'fixture.png';Image.new('RGB',(20,20),(72,101,150)).save(image)
        def case(name,change=None,expect=None,count=2,word=False,mutation=None,baseline=False):
            inv,m=fixture(count);case_dir=work/f'case{len(results):02}';case_dir.mkdir()
            if baseline:
                original=case_dir/'baseline.json';original.write_text(json.dumps(m));inv['deliveryScope']['baselineModel']={'path':'baseline.json','sha256':hashlib.sha256(original.read_bytes()).hexdigest()}
            if change:change(inv,m)
            ip=case_dir/'inventory.json';mp=case_dir/'model.json';ip.write_text(json.dumps(inv));m['coverageBindings']['inventorySha256']=hashlib.sha256(ip.read_bytes()).hexdigest();m['coverageInventory']=str(ip);mp.write_text(json.dumps(m))
            if name=='frozen_inventory_changed':m['coverageBindings']['inventorySha256']='0'*64;mp.write_text(json.dumps(m))
            wp=None
            if word:
                wp=case_dir/'actual.docx';write_word(m,wp,image)
                if mutation:mutate_word(wp,mutation)
            report=run(ip,mp,wp);codes=[x['code'] for x in report['errors']]
            passed=(not codes) if expect is None else expect in codes
            results.append({'name':name,'passed':passed,'expectedError':expect,'actualStatus':report['status'],'actualErrors':report['errors']})
        case('full_two_roots');case('full_one_root',count=1);case('full_four_roots',count=4)
        def excerpt(i,m):
            i['deliveryScope']['artifactType']='verification_excerpt';m['deliveryScope']={'artifactType':'verification_excerpt','notice':'非完整PRD'};m['title']='局部验证片段 非完整PRD';m.pop('productOverview')
        case('explicit_excerpt',excerpt)
        case('missing_model_scope',lambda i,m:m.pop('deliveryScope'),'delivery_scope_declared')
        case('missing_request_scope',lambda i,m:i.pop('deliveryScope'),'delivery_scope_declared')
        case('excerpt_cannot_satisfy_full_request',lambda i,m:m['deliveryScope'].update(artifactType='verification_excerpt'),'delivery_scope_matches_request')
        case('missing_product_overview',lambda i,m:m.pop('productOverview'),'full_prd_product_overview_required')
        case('null_product_overview',lambda i,m:m.update(productOverview=None),'full_prd_product_overview_required')
        case('missing_root_coverage',lambda i,m:m['productOverview']['overviewCoverage'].pop(),'product_overview_all_roots_covered')
        case('shared_chapter_in_product_overview',lambda i,m:m['productOverview']['overviewCoverage'][0]['childIds'].append('C_SHARED'),'product_overview_only_product_roots')
        case('no_overview_images',lambda i,m:m['productOverview'].update(figures=[]),'product_overview_figures_required')
        case('unregistered_overview_image',lambda i,m:m['productOverview']['figures'].append('UNKNOWN'),'product_overview_figures_registered')
        case('image_from_other_root',lambda i,m:m['productOverview']['overviewCoverage'][0].update(figureId='F2'),'product_overview_root_figure_source')
        case('empty_summary',lambda i,m:m['productOverview'].update(summary=''),'product_overview_identity_and_summary')
        case('summary_only_repeats_title',lambda i,m:m['productOverview'].update(summary='产品总览'),'product_overview_summary_not_title')
        case('overview_composition_suppressed',lambda i,m:m['productOverview'].update(bodyMode='rules_only'),'product_overview_composition_enabled')
        case('root_order_changed',lambda i,m:m['chapters'].reverse(),'full_prd_roots_match_independent_inventory')
        case('baseline_roots_retained',baseline=True)
        case('baseline_missing',lambda i,m:i['deliveryScope']['baselineModel'].update(path='absent.json'),'scope_baseline_exists',baseline=True)
        case('baseline_fingerprint_changed',lambda i,m:i['deliveryScope']['baselineModel'].update(sha256='0'*64),'scope_baseline_sha',baseline=True)
        def changed_roots(i,m):i['navigationRoots'][1]['id']='N_OTHER';m['chapters'][1]['navigationRootId']='N_OTHER'
        case('baseline_roots_replaced',changed_roots,'baseline_roots_preserved_or_authorized',baseline=True)
        def authorized_change(i,m):changed_roots(i,m);i['deliveryScope']['structureChange']={'reason':'合成用户明确更改入口归属的记录','sourceIds':['CHANGE_REQUEST']}
        case('explicit_authorized_root_change',authorized_change,baseline=True)
        def incomplete_change(i,m):changed_roots(i,m);i['deliveryScope']['structureChange']={'reason':'没有来源的改动'}
        case('untraced_root_change',incomplete_change,'baseline_roots_preserved_or_authorized',baseline=True)
        def renamed_root(i,m):i['navigationRoots'][0]['title']='局部验证专题';m['chapters'][0]['title']='局部验证专题'
        case('baseline_root_title_replaced_with_same_id',renamed_root,'baseline_roots_preserved_or_authorized',baseline=True)
        def authorized_rename(i,m):renamed_root(i,m);i['deliveryScope']['structureChange']={'reason':'合成用户明确修改入口名称的记录','sourceIds':['RENAME_REQUEST']}
        case('explicit_authorized_root_rename',authorized_rename,baseline=True)
        def excerpt_bad_title(i,m):excerpt(i,m);m['title']='正式修订版 非完整PRD'
        case('excerpt_title_not_identified',excerpt_bad_title,'excerpt_title_identified')
        def excerpt_metadata_only(i,m):excerpt(i,m);m['title']='局部验证片段';m['subject']='非完整PRD'
        case('excerpt_notice_only_metadata',excerpt_metadata_only,'excerpt_scope_notice')
        def excerpt_bad_notice(i,m):excerpt(i,m);m['deliveryScope']['notice']='验证片段'
        case('excerpt_notice_without_limit',excerpt_bad_notice,'excerpt_scope_notice')
        case('frozen_inventory_changed',expect='scope_inventory_frozen')
        case('actual_word_full_overview',word=True)
        for name,code in [('remove_row','overview_word_anchor_unique'),('remove_table','overview_word_anchor_unique'),('remove_overview_marker','overview_word_anchor_unique'),('remove_picture','overview_word_image_count'),('move_picture_left','overview_word_figure_in_same_image_cell'),('remove_caption_marker','overview_word_anchor_unique'),('move_child_left','overview_word_root_in_same_detail_cell'),('move_summary_middle','overview_word_summary_right'),('reorder_children','overview_word_root_order'),('overview_after_chapters','overview_word_precedes_product_chapters')]:
            case('actual_word_'+name,expect=code,word=True,mutation=name)
    report={'generatedAt':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'),'status':'passed' if all(x['passed'] for x in results) else 'failed','cases':len(results),'results':results,'limits':['Synthetic declaration and actual Word structure tests. Not product evidence, source completeness, image semantics or pagination acceptance.']}
    args.out_dir.mkdir(parents=True,exist_ok=True);stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%y%m%d_%H%M');path=args.out_dir/f'完整稿与产品总览回归_v0.3.4_{stamp}.json';suffix=1
    while path.exists():path=args.out_dir/f'完整稿与产品总览回归_v0.3.4_{suffix}_{stamp}.json';suffix+=1
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({'status':report['status'],'cases':len(results),'failed':[x['name'] for x in results if not x['passed']],'report':str(path)},ensure_ascii=False));return int(report['status']!='passed')
if __name__=='__main__':raise SystemExit(main())
