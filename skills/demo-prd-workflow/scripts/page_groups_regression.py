"""Regress legitimate page-owned rules without inventing module rows.

These are neutral contract fixtures, not product evidence or release acceptance.
"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import argparse, importlib.util, json

from lxml import etree as ET
from PIL import Image
from build_prd_docx import Builder
from docx_structure_contract_audit import validate_model, bookmark_name, NS, W, audit


def fixture(path, service_request=False, child=False):
    def meta(identity, title):
        return dict(id=identity, title=title, summary=title+'承担本页面的可见操作。',
                    scopeIds=['scope'], sourceIds=['source'])
    group=meta('GROUP','工单卡片' if service_request else '预约信息')
    labels=['工单信息','处理次数','继续处理'] if service_request else ['联系地址','邮政编码','校验结果']
    group['items']=[]
    parent='GROUP'
    for level,label in enumerate(labels,1):
        identity='RULE'+str(level)
        group['items'].append(dict(itemId=identity,label=label+'：',text=label+'：依当前值更新当前页面。',
             parentId=parent,level=level,scopeIds=['scope'],sourceIds=['source']))
        parent=identity
    page=meta('PAGE','工单中心' if service_request else '预约登记')
    page.update(groups=[group],modules=[],figures=['F'],overviewCoverage=[dict(figureId='F',childIds=['GROUP'],locatorText='可见信息区域。')])
    if child:
        sub=meta('DETAIL','预约确认')
        other=meta('DETAIL_GROUP','确认操作')
        other['items']=[dict(itemId='CONFIRM',label='确认：',text='确认：保存当前预约。',parentId='DETAIL_GROUP',level=1,scopeIds=['scope'],sourceIds=['source'])]
        sub.update(groups=[other],figures=['F'])
        page['modules']=[sub]
        page['compositionScope']='interface_only'
        page['overviewCoverage']=[dict(figureId='F',childIds=['DETAIL'],locatorText='真实确认区域。')]
    chapter=meta('CHAPTER','服务工作台' if service_request else '预约工作台')
    chapter.update(chapterType='product',navigationRootId='NAV',pages=[page],figures=['F'],overviewCoverage=[dict(figureId='F',childIds=['PAGE'],locatorText='真实页面入口。')])
    return dict(schemaVersion='0.3.12',title='页面同格合同回归',scopeIds=['scope'],sourceIds=['source'],
        coverageInventory=str(path/'independent.json'),coverageBindings={'inventorySha256':'0'*64},
        deliveryScope={'artifactType':'verification_excerpt'},chapters=[chapter],figures=[dict(figureId='F',path=str(path/'fixture.png'),caption='合同测试图',scopeIds=['scope'],sourceIds=['source'])])


def run(reference, baseline=None):
    cases=[]
    def good(name, condition):
        assert condition,name
        cases.append(name)
    def accepts(model):
        try:validate_model(model)
        except (ValueError,TypeError,KeyError):return False
        return True
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        Image.new('RGB',(320,180),'white').save(root/'fixture.png')
        models=[fixture(root,True),fixture(root,False),fixture(root,False,True)]
        for label,model in zip(['工单详情页面同格正文','预约页面同格正文','含真实子模块的页面同格正文'],models):
            good(label,accepts(model))
        # Page content remains splittable unless a real content-bound finite-page receipt exists.
        finite=deepcopy(models[0]);page=finite['chapters'][0]['pages'][0];page['keepTogether']=True
        good('不得仅凭页面估算锁整行',not accepts(finite))
        import hashlib
        content_hash=hashlib.sha256(json.dumps(page,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        page['paginationEvidence']={'kind':'rendered_page','ownerId':'PAGE','singlePage':True,'finding':'Synthetic neutral regression fixture; not product acceptance.','ownerContentSha256':content_hash,'path':str(root/'fixture.png'),'sha256':hashlib.sha256((root/'fixture.png').read_bytes()).hexdigest()}
        good('明确有限行可绑定真实文件及内容指纹',accepts(finite))
        page['summary']+='changed'
        good('内容变化后旧单页回执失效',not accepts(finite))
        if baseline:
            spec=importlib.util.spec_from_file_location('baseline_page_groups_contract',baseline/'scripts/docx_structure_contract_audit.py')
            old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
            try:old.validate_model(models[0])
            except ValueError as exc:good('旧版复现合法页面被错误要求拆模块','须有模块或共用引用' in str(exc))
            else:raise AssertionError('旧版错误未复现')
            broken=deepcopy(models[2]);broken['chapters'][0]['pages'][0]['groups'][0]['items'][1]['level']=8
            try:old.validate_model(broken)
            except ValueError:raise AssertionError('旧版遗漏页面规则校验未复现')
            good('旧版复现带模块页面中的错误文字层级漏检',True)
        mutators={
          '空页面仍拒绝':lambda p:p.update(groups=[],modules=[]),
          '非数组页面groups仍拒绝':lambda p:p.update(groups='invalid'),
          '页面文字跳级拒绝':lambda p:p['groups'][0]['items'][1].update(level=8),
          '页面文字错父项拒绝':lambda p:p['groups'][0]['items'][1].update(parentId='GROUP'),
          '页面重复规则ID拒绝':lambda p:p['groups'][0]['items'][1].update(itemId='RULE1'),
          '页面缺来源拒绝':lambda p:p['groups'][0]['items'][1].update(sourceIds=[]),
          '页面标签非正文前缀拒绝':lambda p:p['groups'][0]['items'][1].update(label='错误标签：'),
        }
        for name,change in mutators.items():
            model=deepcopy(models[0]);change(model['chapters'][0]['pages'][0]);good(name,not accepts(model))
        for n,model in enumerate(models):
            builder=Builder(model,root/'fixture.json',reference)
            doc=builder.build();output=root/f'fixture-{n}.docx';doc.save(output)
            with ZipFile(output) as z:
                xml=ET.fromstring(z.read('word/document.xml'));numbering=ET.fromstring(z.read('word/numbering.xml'))
            points={e.get(f'{{{W}}}name'):e for e in xml.xpath('//w:bookmarkStart',namespaces=NS)}
            def ancestor(e,tag):
                while e is not None and e.tag!=f'{{{W}}}'+tag:e=e.getparent()
                return e
            own=ancestor(points[bookmark_name('ov','PAGE')],'tr')
            for item in model['chapters'][0]['pages'][0]['groups'][0]['items']:
                point=points[bookmark_name('rule',item['itemId'])]
                good(f'场景{n+1}规则{item["itemId"]}保持页面同格',ancestor(point,'tr') is own)
                para=ancestor(point,'p');level=int(para.find('w:pPr/w:numPr/w:ilvl',NS).get(f'{{{W}}}val'))
                good(f'场景{n+1}规则{item["itemId"]}原生层级保真',level==item['level'])
            abstract=numbering.xpath('//w:abstractNum[@w:abstractNumId="'+builder.numbering_info['bulletAbstractNumId']+'"]',namespaces=NS)[0]
            good(f'场景{n+1}编号样式覆盖页面三级列表',abstract.find('w:lvl[@w:ilvl="3"]/w:numFmt',NS).get(f'{{{W}}}val')=='bullet')
            if not model['chapters'][0]['pages'][0]['modules']:
                good(f'场景{n+1}没有人工新建模块行',not any(row['kind']=='module' for row in builder.row_layout))
        model=deepcopy(models[2]);page=model['chapters'][0]['pages'][0]
        page['modules'][0]['sharedDefinition']={'appliesTo':['PAGE']}
        page['sharedRefs']=[dict(id='PAGE_REF',targetId='DETAIL',applicability='预约页确认使用共用确认结果规则。',scopeIds=['scope'],sourceIds=['source'])]
        validate_model(model)
        builder=Builder(model,root/'shared-fixture.json',reference);doc=builder.build();output=root/'shared-fixture.docx';doc.save(output)
        result=audit(model,output,root,reference_path=reference)
        relevant={'right_column_exact_sequence','no_unknown_contract_bookmarks','no_unbound_visible_text','shared_reference_same_owner_row'}
        good('页面同格共用引用逐段与书签完整核验',not any(e['code'] in relevant for e in result['errors']))
        # Removing printed reference text must remain a real error, not be ignored.
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        if '预约页确认使用共用确认结果规则' in p.text:p.clear()
        broken=root/'missing-shared-fixture.docx';doc.save(broken)
        result=audit(model,broken,root,reference_path=reference)
        good('删除页面真实共用引用仍被拒绝',any(e['code'] in {'bookmark_exactly_once','exact_text','right_column_exact_sequence'} for e in result['errors']))
    return dict(status='passed',passed=len(cases),cases=cases,limits=['只验证本次通用合同及真实Word结构；不替代V24全稿语义、截图、渲染和正式发布门槛。'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--reference',type=Path,required=True);parser.add_argument('--baseline',type=Path);parser.add_argument('--output',type=Path)
    args=parser.parse_args();result=run(args.reference,args.baseline);text=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(text)
    print(text)
