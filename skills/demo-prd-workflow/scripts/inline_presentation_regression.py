#!/usr/bin/env python3
"""Exercise v0.3.3 inline native-list contracts with a synthetic UI fixture.

The fixture is not evidence of a live product. Word construction requires a valid
reference DOCX and the caller's normal document-authoring preparation.
"""
from __future__ import annotations
import argparse,copy,json,tempfile
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree as ET
from presentation_editorial_regression import fixture as legacy_fixture,sha
from presentation_editorial_audit import run
from docx_structure_contract_audit import bookmark_name,NS,W,now,output_path,validate_model
from build_prd_docx import Builder

def fixture(folder):
 inv,model=legacy_fixture(folder)
 inv['interactionReview']={'status':'verified','reviewer':'synthetic fixture','method':'静态夹具，只展示名称和播放遍数配置，没有实例变体或已定义的流程状态；空清单仅证明不适用声明。'}
 inv['interactionFamilies']=[];inv['flowExpectations']=[];model['interactionFamilyBindings']=[];model['flowBindings']=[]
 model['schemaVersion']='0.3.3';model['title']='同格文字层级合同验证';model['figures']=[f for f in model['figures'] if f['figureId']=='F']
 def item(id,parent,level,text,label):return {'itemId':id,'parentId':parent,'level':level,'text':text,'label':label,'scopeIds':['UI'],'sourceIds':['SRC']}
 group={'id':'G_DETAILS','title':'内部组成（2项）：任务卡、播放设置','summary':'在当前内容区域内说明任务卡和播放设置。','scopeIds':['UI'],'sourceIds':['SRC'],'items':[
  item('R_CARD','G_DETAILS',1,'任务卡：展示当前任务的名称。','任务卡：'),
  item('R_NAME','R_CARD',2,'名称：显示任务名称。','名称：'),
  item('R_ACTION','G_DETAILS',1,'播放设置：提供播放遍数选项。','播放设置：'),
  item('R_MODE','R_ACTION',2,'选项：可选1遍或2遍。','选项：')]}
 card=model['chapters'][0]['pages'][0]['modules'][0]
 card.update(title='内容区域',summary='展示工单信息，并提供播放设置。',groups=[group],modules=[],figures=['F'],overviewCoverage=[])
 model['chapters'][0]['pages'][0]['overviewCoverage'][0]['childIds']=['M01']
 inv['presentationUnits']=[
  {'id':'U_PAGE','title':'内容区域','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'page','presentation':'row','rowBoundary':{'kind':'independent_page','reason':'来源中独立打开的内容页，内部字段以文字层级描述。','sourceIds':['SRC']}},
  {'id':'U_GROUP','title':'内部组成','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'region','presentation':'inline','parentUnitId':'U_PAGE'},
  {'id':'U_CARD','title':'任务卡','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'component','presentation':'inline','parentUnitId':'U_GROUP'},
  {'id':'U_NAME','title':'名称','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'field','presentation':'inline','parentUnitId':'U_CARD'},
  {'id':'U_ACTION','title':'播放设置','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'component','presentation':'inline','parentUnitId':'U_GROUP'},
  {'id':'U_MODE','title':'选项','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'field','presentation':'inline','parentUnitId':'U_ACTION'}]
 model['presentationBindings']=[{'unitId':u,'entityId':e} for u,e in [('U_PAGE','M01'),('U_GROUP','G_DETAILS'),('U_CARD','R_CARD'),('U_NAME','R_NAME'),('U_ACTION','R_ACTION'),('U_MODE','R_MODE')]]
 model['editorialDispositions'][0]['itemIds']=['R_CARD','R_NAME'];model['editorialDispositions'][1]['itemIds']=['R_ACTION','R_MODE']
 return inv,model

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out-dir',type=Path,required=True);parser.add_argument('--reference-docx',type=Path,required=True);a=parser.parse_args(argv);a.out_dir.mkdir(parents=True,exist_ok=True);results=[]
 with tempfile.TemporaryDirectory(prefix='inline-fixture-',dir=a.out_dir) as folder:
  t=Path(folder);inv,model=fixture(t);ip=t/'inventory.json';mp=t/'model.json'
  def save(i,m):ip.write_text(json.dumps(i,ensure_ascii=False));m['coverageInventory']=str(ip);m['coverageBindings']['inventorySha256']=sha(ip);mp.write_text(json.dumps(m,ensure_ascii=False))
  def trial(name,change,expected=None):
   i=copy.deepcopy(inv);m=copy.deepcopy(model);change(i,m);save(i,m);r=run(ip,mp);codes={e['code'] for e in r['errors']};ok=not codes if expected is None else expected in codes;results.append({'name':name,'passed':ok,'expectedError':expected,'actualErrorCodes':sorted(codes)})
  trial('页面一行区域卡片字段在同格多级文字',lambda i,m:None)
  trial('独立行必须提供边界依据',lambda i,m:i['presentationUnits'][0].pop('rowBoundary'),'row_boundary_kind')
  trial('独立边界来源不相交拒绝',lambda i,m:i['presentationUnits'][0]['rowBoundary'].update(sourceIds=['OTHER']),'row_boundary_source_intersection')
  trial('仅字段内容不构成独立页面边界',lambda i,m:i['presentationUnits'][0].update(kind='field'),'field_action_row_requires_user_layout')
  def all_rows(i,m):
   for u in i['presentationUnits']:u['presentation']='row';u.pop('rowBoundary',None)
  trial('旧式所有区域字段强制拆行且无边界理由拒绝',all_rows,'row_boundary_kind')
  trial('inline不得绑定模块冒充同格文字',lambda i,m:m['presentationBindings'][2].update(entityId='M01'),'inline_unit_requires_text_entity')
  trial('两个文字单元不能吞并为同一段',lambda i,m:m['presentationBindings'][3].update(entityId='R_CARD'),'presentation_distinct_entities')
  trial('文字字段错挂页面而非卡片拒绝',lambda i,m:i['presentationUnits'][3].update(parentUnitId='U_PAGE'),'presentation_nearest_parent')
  def flatten(i,m):
   item=m['chapters'][0]['pages'][0]['modules'][0]['groups'][0]['items'][1];item.update(parentId='G_DETAILS',level=1)
  trial('模型把二级文字拍平拒绝',flatten,'presentation_nearest_parent')
  trial('inline没有行祖先拒绝',lambda i,m:i['presentationUnits'][1].update(parentUnitId=None),'inline_nearest_row_required')
  trial('父行无实际总述拒绝',lambda i,m:m['chapters'][0]['pages'][0]['modules'][0].update(summary=''),'row_parent_printed_summary')
  trial('父行仅重复标题拒绝',lambda i,m:m['chapters'][0]['pages'][0]['modules'][0].update(summary='内容区域'),'row_parent_summary_not_title')
  trial('用户明确要求的字段分行可声明',lambda i,m:i['presentationUnits'][0].update(kind='field',rowBoundary={'kind':'user_layout','reason':'本测试明确请求字段单独占行。','sourceIds':['SRC']}))
  def undeclared_module(i,m):
   m['chapters'][0]['pages'][0]['modules'][0]['modules']=[{'id':'M_UNDECLARED','title':'未登记子模块','summary':'该子模块没有呈现清单声明。','sourceIds':['SRC'],'groups':[]}]
  trial('未登记子模块不能绕过独立行边界',undeclared_module,'all_module_rows_declared')
  save(inv,model);validate_model(model)
  builder=Builder(model,mp,a.reference_docx.resolve());doc=builder.build();dp=t/'synthetic.docx';doc.save(dp);r=run(ip,mp,dp)
  rows={u.get('actualWordRow') for u in r['unitsChecked']};results.append({'name':'实际Word六个呈现单元共用一个右侧单元格并保留层级','passed':r['status']=='passed' and len(rows)==1,'errors':r['errors']})
  def paragraph(root,id):
   e=root.xpath('//w:bookmarkStart[@w:name=$name]',namespaces=NS,name=bookmark_name('rule',id))[0]
   while e.tag!='{'+W+'}p':e=e.getparent()
   return e
  def corrupt(name,change,expected):
   with ZipFile(dp) as z:parts={n:z.read(n) for n in z.namelist()}
   root=ET.fromstring(parts['word/document.xml']);change(root);parts['word/document.xml']=ET.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True);bad=t/'bad.docx'
   with ZipFile(bad,'w',ZIP_DEFLATED) as z:
    for n,data in parts.items():z.writestr(n,data)
   r=run(ip,mp,bad);codes={e['code'] for e in r['errors']};results.append({'name':name,'passed':expected in codes,'expectedError':expected,'actualErrorCodes':sorted(codes)})
  def level(root,value):paragraph(root,'R_NAME').find('w:pPr/w:numPr/w:ilvl',NS).set('{'+W+'}val',value)
  corrupt('实际Word二级文字被拍平拒绝',lambda root:level(root,'1'),'inline_native_level')
  corrupt('实际Word文字跳级拒绝',lambda root:level(root,'3'),'inline_actual_direct_level')
  def move_left(root):
   p=paragraph(root,'R_NAME');row=p.getparent().getparent();row.findall('w:tc',NS)[0].append(p)
  corrupt('inline移入左侧模块单元格拒绝',move_left,'inline_actual_right_cell')
  def move_row(root):
   p=paragraph(root,'R_NAME');first=root.xpath('//w:tr[w:tc]',namespaces=NS)[0];first.findall('w:tc',NS)[2].append(p)
  corrupt('inline移入其他行拒绝',move_row,'inline_actual_same_row')
  def remove_num(root):
   p=paragraph(root,'R_NAME');num=p.find('w:pPr/w:numPr',NS);num.getparent().remove(num)
  corrupt('用空格假装列表层级拒绝',remove_num,'inline_native_numbering')
  def child_before_parent(root):
   child=paragraph(root,'R_NAME');parent=paragraph(root,'R_CARD');parent.addprevious(child)
  corrupt('子项排在语义父项之前拒绝',child_before_parent,'inline_parent_before_child')
 report={'generatedAt':now(),'status':'passed' if all(r['passed'] for r in results) else 'failed','cases':len(results),'results':results,'limits':['Synthetic schema and actual OOXML checks only. Meaningful prose, real interaction boundaries and final rendered pages still require independent review.']};path=output_path(a.out_dir,'同格层级门槛回归_v0.3.3','.json');path.write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({'status':report['status'],'report':str(path),'cases':len(results),'failed':[r['name'] for r in results if not r['passed']]},ensure_ascii=False));return int(report['status']!='passed')
if __name__=='__main__':raise SystemExit(main())
