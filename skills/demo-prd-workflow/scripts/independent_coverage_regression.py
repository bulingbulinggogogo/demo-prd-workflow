#!/usr/bin/env python3
"""Exercise failures that previously escaped inventory/model-only checks.

Creates only clearly synthetic disposable JSON/PNG fixtures, never product Word
or screenshots. A model-only pass must still report Word not verified.
"""
from __future__ import annotations
import argparse, copy, hashlib, io, json, tempfile
from pathlib import Path
from docx.oxml import OxmlElement
from PIL import Image
from independent_coverage_audit import run
from docx_structure_contract_audit import output_path, now, direct_children, bookmark_name, NS, W, validate_model
from build_prd_docx import Builder
from docx_list_audit import scan as list_scan, MANUAL, composition_reference_bindings, classify_composition_reference

def page_break_enabled(element):
    return element is not None and element.get(f'{{{W}}}val', 'true') in {'true', '1', 'on'}


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out-dir',required=True,type=Path);p.add_argument('--reference-docx',required=True,type=Path);a=p.parse_args(argv);a.out_dir.mkdir(parents=True,exist_ok=True)
    results=[]
    for value, expected in ((None, True), ('true', True), ('1', True), ('on', True),
                            ('false', False), ('0', False), ('off', False)):
        flag = OxmlElement('w:pageBreakBefore')
        if value is not None:
            flag.set(f'{{{W}}}val', value)
        results.append({'name': f'pageBreakBefore XML value {value!r}',
                        'passed': page_break_enabled(flag) == expected})
    results.append({'name': 'absent pageBreakBefore element', 'passed': not page_break_enabled(None)})
    with tempfile.TemporaryDirectory(prefix='coverage-fixture-',dir=a.out_dir) as td:
        t=Path(td);source=t/'fixture-source.js';source.write_text('SYNTHETIC FIXTURE ONLY\n')
        inv={'schemaVersion':'independent-coverage-v1','scope':'SYNTHETIC schema regression only, not actual product validation','sourceFiles':[{'path':str(source),'sha256':sha(source)}],'inventoryReview':{'status':'verified','reviewer':'synthetic-regression','method':'deterministic synthetic records; no real-source completeness or image-semantic claim'},'surfaces':[{'id':'S_MAIN','title':'主页面','kind':'page','disposition':'included','sourceIds':['SRC'],'requiresOwnIdentity':True,'overviewParentId':'S_MAIN'},{'id':'S_HELP','title':'帮助弹窗','kind':'dialog','disposition':'included','sourceIds':['SRC'],'requiresOwnIdentity':True,'overviewParentId':'S_MAIN'}],'states':[{'id':'ST_MAIN','surfaceId':'S_MAIN','disposition':'included','sourceIds':['SRC'],'trigger':'正常进入','expectedVisible':'主页面','visibleChange':True,'overviewRequired':True,'distinctFrom':['ST_CHANGED']},{'id':'ST_HELP','surfaceId':'S_HELP','disposition':'included','sourceIds':['SRC'],'trigger':'点击帮助','expectedVisible':'完整弹窗','visibleChange':True,'overviewRequired':True,'distinctFrom':[]},{'id':'ST_CHANGED','surfaceId':'S_MAIN','disposition':'included','sourceIds':['SRC'],'trigger':'填写后返回','expectedVisible':'已更新值','visibleChange':True,'overviewRequired':False,'requiresChangedValue':True,'distinctFrom':['ST_MAIN']}],'consequences':[{'id':'D_HELP','surfaceId':'S_HELP','disposition':'included','sourceIds':['SRC'],'trigger':'关闭','description':'仅关帮助'},{'id':'D_SHARED','surfaceId':'S_MAIN','disposition':'included','sourceIds':['SRC'],'trigger':'返回','description':'引用当前保留规则'}],'referenceFigureIds':['OLD_HELP']}
        ip=t/'inventory.json';ip.write_text(json.dumps(inv,ensure_ascii=False));mp=t/'model.json'
        def node(id,title,**kw):return {'id':id,'title':title,'summary':title+'的职责','scopeIds':['UI'],'sourceIds':['SRC'],**kw}
        def group(id,itemid,text):return node(id,'规则',items=[{'itemId':itemid,'parentId':id,'level':1,'text':text,'scopeIds':['UI'],'sourceIds':['SRC']}])
        mainm=node('M01','输入区',groups=[group('G_MAIN','R_MAIN','展示当前输入值。')],figures=['F_MAIN','F_CHANGED'],sharedDefinition={'appliesTo':['P01']})
        helpm=node('M02','帮助弹窗',groups=[group('G_HELP','R_HELP','关闭帮助，保留输入。')],figures=['F_HELP'])
        page=node('P01','主页面',modules=[mainm,helpm],sharedRefs=[{'id':'REF_MAIN','targetId':'M01','applicability':'用于当前页面返回后显示。','scopeIds':['UI'],'sourceIds':['SRC']}],figures=['F_MAIN','F_HELP'],overviewCoverage=[{'figureId':'F_MAIN','childIds':['M01','REF_MAIN'],'locatorText':'主区域及输入区。'},{'figureId':'F_HELP','childIds':['M02'],'locatorText':'完整帮助弹窗。'}])
        chapter=node('C01','流程',pages=[page],figures=['F_MAIN','F_HELP'],overviewCoverage=[{'figureId':'F_MAIN','childIds':['P01'],'locatorText':'主页面。'},{'figureId':'F_HELP','childIds':['P01'],'locatorText':'主页面帮助弹窗。'}])
        figs=[]
        for fid,state,color in [('F_MAIN','ST_MAIN','white'),('F_HELP','ST_HELP','blue'),('F_CHANGED','ST_CHANGED','green')]:
            image=t/(fid+'.png');Image.new('RGB',(24,40),color).save(image)
            figs.append({'figureId':fid,'path':str(image),'rawPath':str(image),'caption':'SYNTHETIC '+fid,'scopeIds':['UI'],'sourceIds':['SRC'],'evidenceReview':{'status':'verified','reviewer':'synthetic-regression','method':'synthetic fixture, not a product screenshot','rawSha256':sha(image),'imageSha256':sha(image),'verifiedStateIds':[state],'fullFrameStateIds':[state]}})
        model={'schemaVersion':'0.2.9','title':'合成合同回归','scopeIds':['UI'],'sourceIds':['SRC'],'coverageInventory':str(ip),'chapters':[chapter],'figures':figs,'coverageBindings':{'inventorySha256':sha(ip),'surfaces':[{'surfaceId':'S_MAIN','entityId':'P01'},{'surfaceId':'S_HELP','entityId':'M02'}],'states':[{'stateId':'ST_MAIN','itemIds':['R_MAIN'],'figureIds':['F_MAIN'],'overviewFigureIds':['F_MAIN']},{'stateId':'ST_HELP','itemIds':['R_HELP'],'figureIds':['F_HELP'],'overviewFigureIds':['F_HELP']},{'stateId':'ST_CHANGED','itemIds':['R_MAIN'],'figureIds':['F_CHANGED'],'overviewFigureIds':[],'valueChangeProof':{'beforeStateId':'ST_MAIN','field':'值','before':'A','after':'B'}}],'consequences':[{'consequenceId':'D_HELP','ownerId':'M02','itemIds':['R_HELP'],'sharedRefIds':[]},{'consequenceId':'D_SHARED','ownerId':'P01','itemIds':[],'sharedRefIds':['REF_MAIN'],'context':'适用于当前返回动作及输入值保留'}],'oldFigureDispositions':[{'oldId':'OLD_HELP','disposition':'retained','figureIds':['F_HELP'],'reason':'保留实际独立容器'}]}}
        def trial(name,mutate,expected=None):
            m=copy.deepcopy(model);mutate(m);mp.write_text(json.dumps(m,ensure_ascii=False));r=run(ip,mp);codes={x['code'] for x in r['errors']}
            passed=(r['validationPassed'] and not r['coverageComplete'] and any(x['code']=='actual_word_not_supplied' for x in r['pending'])) if expected is None else (not r['validationPassed'] and expected in codes)
            results.append({'name':name,'passed':passed,'expectedError':expected,'actualErrorCodes':sorted(codes),'status':r['status']})
        trial('基准模型记录有效，但无实际Word不能报覆盖完成',lambda m:None)
        trial('删已冻结状态绑定',lambda m:m['coverageBindings']['states'].pop(1),'independent_entry_missing')
        trial('独立弹窗吞入主页面身份',lambda m:m['coverageBindings']['surfaces'][1].update(entityId='P01'),'independent_container_swallowed')
        trial('父总览有图但弹窗详情图被删',lambda m:m['chapters'][0]['pages'][0]['modules'][1].update(figures=[]),'state_detail_in_own_surface')
        trial('详情有图但父总览未绑定完整弹窗',lambda m:m['coverageBindings']['states'][1].update(overviewFigureIds=[]),'required_parent_overview_missing')
        def fake(m):
            m['coverageBindings']['states'][2]['figureIds']=['F_MAIN'];m['figures'][0]['evidenceReview']['verifiedStateIds'].append('ST_CHANGED')
        trial('同一默认原图冒充返回变化',fake,'distinct_states_share_static_capture')
        trial('回填前后值实际相同',lambda m:m['coverageBindings']['states'][2]['valueChangeProof'].update(after='A'),'visible_value_change_proof')
        trial('删已冻结重要数据后果',lambda m:m['coverageBindings']['consequences'].pop(0),'independent_entry_missing')
        trial('引用不存在的公共规则',lambda m:m['coverageBindings']['consequences'][1].update(sharedRefIds=['REF_MISSING']),'consequence_shared_ref_exists')
        trial('公共引用没有当前动作上下文',lambda m:m['coverageBindings']['consequences'][1].update(context=''),'shared_result_local_context')
        trial('旧图无去向',lambda m:m['coverageBindings'].update(oldFigureDispositions=[]),'old_figure_dispositions_complete')
        trial('完整弹窗review只有局部状态声明',lambda m:m['figures'][1]['evidenceReview'].update(fullFrameStateIds=[]),'overview_full_frame_review')
        trial('使用图换了但复核指纹未更新',lambda m:m['figures'][1]['evidenceReview'].update(imageSha256='0'*64),'figure_review_current_hash')
        # Execute the actual production builder, not a hand-written expansion mock.
        # Everything stays in memory. No Word is saved or delivered by this test.
        mixed=copy.deepcopy(model)
        parent=mixed['chapters'][0]['pages'][0]['modules'][0]
        parent['modules']=[node('M03','后续子模块',groups=[group('G_NESTED','R_NESTED','合成子模块规则。')],figures=['F_MAIN'])]
        parent['overviewCoverage']=[{'figureId':'F_MAIN','childIds':['G_MAIN','M03'],'locatorText':'本行功能组及后续子模块。'}]
        validate_model(mixed)
        builder=Builder(mixed,mp,a.reference_docx.resolve())
        memory_doc=builder.build()
        wanted=[c['id'] for c in direct_children(parent) if c['id'] in ('G_MAIN','M03')]
        def actual_expansion_order():
            names=[e.get('{'+W+'}name') for e in memory_doc._element.xpath('//w:bookmarkStart')]
            positions={name:i for i,name in enumerate(names)}
            return [identity for _,identity in sorted([(positions[bookmark_name('rule','G_MAIN')],'G_MAIN'),(positions[bookmark_name('module','M03')],'M03')])]
        actual=actual_expansion_order()
        results.append({'name':'真实Builder混合功能组及子模块的组成与展开一致','passed':wanted==actual==['G_MAIN','M03'],'declaredOrder':wanted,'actualOrder':actual,'scope':'actual_builder_in_memory'})
        def containing_row(name):
            start=next(e for e in memory_doc._element.xpath('//w:bookmarkStart') if e.get('{'+W+'}name')==name)
            row=start
            while row is not None and row.tag!='{'+W+'}tr':row=row.getparent()
            if row is None:raise ValueError('fixture bookmark has no actual table row')
            return row
        parent_row=containing_row(bookmark_name('module','M01'));child_row=containing_row(bookmark_name('module','M03'))
        table=parent_row.getparent();assert table is child_row.getparent()
        table.remove(child_row);table.insert(table.index(parent_row),child_row)
        corrupted=actual_expansion_order()
        results.append({'name':'故意把子模块行移到功能组前须违反展开不变量','passed':wanted!=corrupted and corrupted==['M03','G_MAIN'],'declaredOrder':wanted,'actualOrder':corrupted,'scope':'actual_builder_memory_row_reorder'})
        # Actual renderer-facing XML contract for the opt-in page break. These
        # fresh in-memory docs preserve all business text and bookmark identities.
        baseline_builder=Builder(copy.deepcopy(mixed),mp,a.reference_docx.resolve());baseline_doc=baseline_builder.build()
        selected_model=copy.deepcopy(mixed)
        selected_model['chapters'][0]['pages'][0]['modules'][0]['modules'][0]['breakBefore']=True
        validate_model(selected_model)
        selected_builder=Builder(selected_model,mp,a.reference_docx.resolve());selected_doc=selected_builder.build()
        def row_in(document,name):
            start=next(e for e in document._element.xpath('//w:bookmarkStart') if e.get('{'+W+'}name')==name)
            row=start
            while row is not None and row.tag!='{'+W+'}tr':row=row.getparent()
            return row
        selected_row=row_in(selected_doc,bookmark_name('module','M03'));selected_table=selected_row.getparent();before_table=selected_table.getprevious()
        body_rows=[tr for tr in selected_table if tr.tag=='{'+W+'}tr' and tr.find('{'+W+'}trPr/{'+W+'}tblHeader') is None]
        has_break = (before_table is not None and before_table.tag == f'{{{W}}}p'
                     and page_break_enabled(before_table.find(f'{{{W}}}pPr/{{{W}}}pageBreakBefore'))
                     and not ''.join(before_table.itertext()))
        results.append({'name':'已选breakBefore模块在新表首行且表前为空换页段落','passed':bool(body_rows and body_rows[0] is selected_row and has_break),'scope':'actual_builder_in_memory_page_break'})
        def product_snapshot(document):
            texts=[]
            for tnode in document._element.xpath('//w:t'):
                ancestor=tnode
                while ancestor is not None and ancestor.tag!='{'+W+'}tr':ancestor=ancestor.getparent()
                if ancestor is not None and ancestor.find('{'+W+'}trPr/{'+W+'}tblHeader') is not None:continue
                texts.append(tnode.text or '')
            return {'texts':texts,'bookmarks':[e.get('{'+W+'}name') for e in document._element.xpath('//w:bookmarkStart')],'images':len(document._element.xpath('//wp:inline'))}
        before_breaks = sum(page_break_enabled(flag) for flag in baseline_doc._element.xpath('//w:pageBreakBefore'))
        after_breaks = sum(page_break_enabled(flag) for flag in selected_doc._element.xpath('//w:pageBreakBefore'))
        baseline_child=row_in(baseline_doc,bookmark_name('module','M03'));baseline_parent=row_in(baseline_doc,bookmark_name('module','M01'));unselected_after=row_in(selected_doc,bookmark_name('module','M02'))
        unchanged=(product_snapshot(baseline_doc)==product_snapshot(selected_doc) and before_breaks==0 and after_breaks==1 and baseline_child.getparent() is baseline_parent.getparent() and unselected_after.getparent() is selected_table and unselected_after is not body_rows[0])
        results.append({'name':'未选默认无换页且全部内容图片书签保留','passed':unchanged,'pageBreaksBefore':before_breaks,'pageBreaksAfter':after_breaks,'scope':'actual_builder_in_memory_content_invariant'})
        # Serialize the real Builder document in memory, then run the production
        # list scanner and classifier. No DOCX fixture is written to disk.
        memory_zip=io.BytesIO();baseline_doc.save(memory_zip);memory_zip.seek(0)
        list_report=list_scan(memory_zip,'right-cell')
        bindings=composition_reference_bindings(mixed)
        candidate=next(x for x in list_report['paragraphs'] if x['text'].startswith('1.1 '))
        confirmed=classify_composition_reference(candidate,bindings)
        results.append({'name':'真实Builder页码引用具名child书签全文与原生层级一致可分类放行','passed':bool(confirmed and confirmed['childId']=='P01'),'scope':'actual_builder_in_memory_native_list'})
        results.append({'name':'无model保持原数字标记严格检测','passed':bool(MANUAL.match(candidate['text']) and classify_composition_reference(candidate,{}) is None),'scope':'native_list_no_model'})
        def list_negative(name,mutate):
            record=copy.deepcopy(candidate);mutate(record)
            results.append({'name':name,'passed':bool(MANUAL.match(record['text']) and classify_composition_reference(record,bindings) is None),'scope':'native_list_marker_classification'})
        list_negative('未绑定实际child书签的页码引用不得放行',lambda r:r.update(bookmarkNames=[]))
        list_negative('child书签对应全文不匹配不得放行',lambda r:r.update(text=r['text']+'额外内容'))
        list_negative('原生层级错误不得放行',lambda r:r.update(ilvl='2'))
        list_negative('缺少原生numPr不得放行',lambda r:r.update(numId=None))
        list_negative('原生层级定义为数字而非项目符号不得放行',lambda r:r['definition'].update(numFmt='decimal'))
        list_negative('已有原生numPr仍拒绝真实手工黑圆符号',lambda r:r.update(text='● 手工重复项目符号'))
        list_negative('已有原生numPr仍拒绝真实手工整数编号',lambda r:r.update(text='1. 手工重复编号'))
        list_negative('重复child书签不能冒充唯一实际绑定',lambda r:r['bookmarkCounts'].update({candidate['bookmarkNames'][0]:2}))
    report={'generatedAt':now(),'status':'passed' if all(x['passed'] for x in results) else 'failed','cases':len(results),'results':results,'limits':['只测试合同可机检的故障；混合层级使用真实Builder内存文档，未保存/交付Word，不证明真实源码完整、图片内容、分页或研发阅读效果。','真实模块、实际Word、渲染和钉钉另按实际验证。']}
    path=output_path(a.out_dir,'独立覆盖门槛负向回归','.json');path.write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({'status':report['status'],'report':str(path),'cases':len(results),'failed':[x['name'] for x in results if not x['passed']]},ensure_ascii=False));return 0 if report['status']=='passed' else 1
if __name__=='__main__':raise SystemExit(main())
