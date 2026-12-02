#!/usr/bin/env python3
"""Synthetic regression of v0.3.2 row, editorial and native-crop contracts."""
from __future__ import annotations
import argparse,copy,json,hashlib,tempfile
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from PIL import Image,ImageDraw
from lxml import etree as ET
from presentation_editorial_audit import run
from independent_coverage_audit import run as coverage
from docx_structure_contract_audit import audit,validate_model,bookmark_name,NS,W,now,output_path
from build_prd_docx import Builder,image_dimensions

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fixture(t):
 source=t/'synthetic-source.txt';source.write_text('SYNTHETIC: name field; mode choices 1/2; a sample value is evidence only.')
 raw=t/'synthetic.png';im=Image.new('RGB',(120,180),'white');draw=ImageDraw.Draw(im);draw.rectangle((10,10,90,35),fill='navy');draw.rectangle((60,100,110,150),fill='green');im.save(raw)
 review={'status':'verified','reviewer':'synthetic-test','method':'deterministic fixture only, not real UI acceptance'}
 inv={'schemaVersion':'independent-coverage-v1','scope':'synthetic contract test','sourceFiles':[{'path':str(source),'sha256':sha(source)}],'inventoryReview':review,'structureBasis':{'mode':'navigation','description':'Synthetic one-root fixture','sourceIds':['SRC']},'structureReview':review,'navigationRoots':[{'id':'ROOT','title':'任务','entrySurfaceId':'S_ROOT','sourceIds':['SRC']}],'surfaces':[{'id':'S_ROOT','title':'任务','kind':'page','disposition':'included','sourceIds':['SRC'],'navigationOwnerIds':['ROOT'],'parentSurfaceIds':[],'overviewParentId':'S_ROOT','requiresOwnIdentity':True},{'id':'S_PAGE','title':'内容区域','kind':'region','disposition':'included','sourceIds':['SRC'],'navigationOwnerIds':['ROOT'],'parentSurfaceIds':['S_ROOT'],'overviewParentId':'S_ROOT','requiresOwnIdentity':True}],'states':[{'id':'ST','surfaceId':'S_PAGE','disposition':'included','sourceIds':['SRC'],'trigger':'打开','expectedVisible':'任务内容','visibleChange':True,'overviewRequired':True,'distinctFrom':[]}],'consequences':[{'id':'D_SAMPLE','surfaceId':'S_PAGE','disposition':'included','sourceIds':['SRC'],'trigger':'查看字段','description':'一次观察值不进入产品规则','factRole':'sample_observation','editorialFactId':'E_SAMPLE'}],'referenceFigureIds':[],'presentationReview':review,'presentationUnits':[{'id':'U_PAGE','title':'内容区域','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'page','presentation':'row'},{'id':'U_CARD','title':'任务卡','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'component','parentUnitId':'U_PAGE','presentation':'row'},{'id':'U_NAME','title':'名称','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'field','parentUnitId':'U_CARD','presentation':'row'},{'id':'U_ACTION','title':'操作','surfaceId':'S_PAGE','sourceIds':['SRC'],'kind':'action','parentUnitId':'U_CARD','presentation':'row'}],'editorialFacts':[{'id':fid,'factRole':role,'sourceIds':['SRC'],'evidence':{'path':str(source),'sha256':sha(source)},'originalText':text} for fid,role,text in [('E_NAME','product_rule','显示任务名称。'),('E_MODE','ui_configuration','可选1遍或2遍。'),('E_SAMPLE','sample_observation','样例卡片展示2026年3月的测试任务。')]]}
 def node(id,title,**kw):return {'id':id,'title':title,'summary':title+'的作用','scopeIds':['UI'],'sourceIds':['SRC'],**kw}
 def group(id,item,text):return node(id,'规则',items=[{'itemId':item,'parentId':id,'level':1,'text':text,'scopeIds':['UI'],'sourceIds':['SRC']}])
 name=node('M01.1','名称',bodyMode='rules_only',groups=[group('G_NAME','R_NAME','显示任务名称。')],figures=['F_NAME'])
 action=node('M01.2','播放遍数',bodyMode='rules_only',groups=[group('G_MODE','R_MODE','可选1遍或2遍。')],figures=['F_ACTION'])
 card=node('M01','任务卡',modules=[name,action],compositionMode='names_only',figures=['F'],overviewCoverage=[{'figureId':'F','childIds':['M01.1','M01.2'],'locatorText':'名称及播放设置。'}])
 page=node('P01','内容区域',modules=[card],figures=['F'],overviewCoverage=[{'figureId':'F','childIds':['M01'],'locatorText':'卡片区域。'}])
 chapter=node('C01','任务',chapterType='product',navigationRootId='ROOT',pages=[page],figures=['F'],overviewCoverage=[{'figureId':'F','childIds':['P01'],'locatorText':'内容区域。'}])
 figs=[]
 for fid,crop in [('F',None),('F_NAME',[10,10,90,35]),('F_ACTION',[60,100,110,150])]:
  f={'figureId':fid,'path':str(raw),'rawPath':str(raw),'caption':'SYNTHETIC '+fid,'scopeIds':['UI'],'sourceIds':['SRC'],'maxWidthCm':7,'evidenceReview':{'status':'verified','reviewer':'synthetic-test','method':'synthetic original image','imageSha256':sha(raw),'rawSha256':sha(raw),'verifiedStateIds':['ST'],'fullFrameStateIds':[] if crop else ['ST']}}
  if crop:f['cropPx']=crop
  figs.append(f)
 model={'schemaVersion':'0.3.2','title':'合成分行合同回归','scopeIds':['UI'],'sourceIds':['SRC'],'chapters':[chapter],'figures':figs,'coverageBindings':{'surfaces':[{'surfaceId':'S_ROOT','entityId':'C01'},{'surfaceId':'S_PAGE','entityId':'P01'}],'states':[{'stateId':'ST','itemIds':['R_NAME'],'figureIds':['F'],'overviewFigureIds':['F']}],'consequences':[{'consequenceId':'D_SAMPLE','status':'evidence_only','editorialFactId':'E_SAMPLE'}],'oldFigureDispositions':[]},'presentationBindings':[{'unitId':u,'entityId':e} for u,e in [('U_PAGE','P01'),('U_CARD','M01'),('U_NAME','M01.1'),('U_ACTION','M01.2')]],'editorialReview':review,'editorialDispositions':[{'factId':'E_NAME','treatment':'rule','itemIds':['R_NAME'],'reason':'已有字段规则'},{'factId':'E_MODE','treatment':'ui_copy','itemIds':['R_MODE'],'reason':'真实选择项，不是样例值'},{'factId':'E_SAMPLE','treatment':'evidence_only','itemIds':[],'reason':'只记录一次观察'}]}
 return inv,model

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out-dir',required=True,type=Path);p.add_argument('--reference-docx',required=True,type=Path);a=p.parse_args(argv);a.out_dir.mkdir(parents=True,exist_ok=True);results=[]
 with tempfile.TemporaryDirectory(prefix='presentation-fixture-',dir=a.out_dir) as td:
  t=Path(td);inv,model=fixture(t);ip=t/'inventory.json';mp=t/'model.json'
  def save(i,m):
   ip.write_text(json.dumps(i,ensure_ascii=False));m['coverageInventory']=str(ip);m['coverageBindings']['inventorySha256']=sha(ip);mp.write_text(json.dumps(m,ensure_ascii=False))
  def trial(name,mutate,expected=None):
   i=copy.deepcopy(inv);m=copy.deepcopy(model);mutate(i,m);save(i,m);r=run(ip,mp);codes={e['code'] for e in r['errors']};ok=(not codes and r['status']=='passed') if expected is None else expected in codes
   results.append({'name':name,'passed':ok,'expectedError':expected,'actualErrorCodes':sorted(codes)})
  trial('声明分行和样本仅证据正例',lambda i,m:None)
  trial('缺少已冻结区域绑定',lambda i,m:m['presentationBindings'].pop(),'presentation_bindings_complete')
  trial('两个区域映射同一owner',lambda i,m:m['presentationBindings'][3].update(entityId='M01.1'),'row_units_distinct_entities')
  trial('字段降为功能组',lambda i,m:m['presentationBindings'][2].update(entityId='G_NAME'),'row_unit_requires_owner')
  trial('字段降为同一行条目',lambda i,m:m['presentationBindings'][2].update(entityId='R_NAME'),'row_unit_requires_owner')
  trial('字段父级错挂到页面',lambda i,m:i['presentationUnits'][2].update(parentUnitId='U_PAGE'),'presentation_nearest_parent')
  trial('复合父行空总述被拒绝',lambda i,m:m['chapters'][0]['pages'][0]['modules'][0].update(summary=''),'row_parent_printed_summary')
  trial('复合父行标题冒充总述被拒绝',lambda i,m:m['chapters'][0]['pages'][0]['modules'][0].update(summary='任务卡'),'row_parent_summary_not_title')
  trial('复合父行加标点空白仍不是总述',lambda i,m:m['chapters'][0]['pages'][0]['modules'][0].update(summary=' 任务卡。 '),'row_parent_summary_not_title')
  trial('只新增共用引用不能替代缺失区域绑定',lambda i,m:m['presentationBindings'].pop(2),'presentation_bindings_complete')
  trial('样例原文回流总述',lambda i,m:m['chapters'][0]['pages'][0].update(summary=i['editorialFacts'][-1]['originalText']),'sample_original_not_in_public_text')
  trial('样例原文回流图注',lambda i,m:m['figures'][0].update(caption=i['editorialFacts'][-1]['originalText']),'sample_original_not_in_public_text')
  trial('遗漏原始事实处置',lambda i,m:m['editorialDispositions'].pop(),'editorial_dispositions_complete')
  trial('正文新增无处置规则',lambda i,m:m['editorialDispositions'][0].update(itemIds=[]),'all_body_items_editorially_covered')
  trial('证据豁免无正确原文件指纹',lambda i,m:i['editorialFacts'][-1]['evidence'].update(sha256='0'*64),'editorial_evidence_current_hash')
  trial('产品规则不准声明仅证据',lambda i,m:i['editorialFacts'][-1].update(factRole='product_rule'),'evidence_only_role')
  trial('不存在问题号不得作待确认处置',lambda i,m:m['editorialDispositions'][-1].update(treatment='pending_question',questionId='R99'),'editorial_pending_question_exists')
  trial('新增示例叙述需复核',lambda i,m:m['figures'][0].update(caption='示例卡片'),'sample_candidate_review')
  trial('图注夹带隔离取证过程被拒绝',lambda i,m:m['figures'][0].update(caption='隔离会话完成保存后的实际校验'),'sample_candidate_review')
  trial('图注夹带自动化状态代号被拒绝',lambda i,m:m['figures'][0].update(caption='导入字段 sample-invalid 校验'),'sample_candidate_review')
  trial('产品状态图注可直接保留',lambda i,m:m['figures'][0].update(caption='保存后显示编辑人和编辑时间'))
  def good_candidate(i,m):
   text='示例句是界面按钮的实际名称';m['figures'][0]['caption']=text;m['editorialReview']['candidateDecisions']=[{'path':'model.figures[0].caption','decision':'retain_product_text','reason':'合成词法误报正例，不做关键词一刀切','textSha256':hashlib.sha256(text.encode()).hexdigest()}]
  trial('经准确文本指纹复核的词法误报可保留',good_candidate)
  def short_sample(i,m,leak=False):
   i['editorialFacts'][-1].update(originalText='季度服务项目',sampleLiterals=['季度服务项目'])
   if leak:m['chapters'][0]['pages'][0]['modules'][0]['modules'][0]['groups'][0]['items'][0]['text']='显示任务名称季度服务项目。'
  trial('明确短样本不回流且固定1遍2遍保留',short_sample)
  trial('七字样本正文回流被拒绝',lambda i,m:short_sample(i,m,True),'sample_literal_not_in_public_text')
  trial('短样本未声明字面值不能静默通过',lambda i,m:i['editorialFacts'][-1].update(originalText='季度服务项目'),'short_sample_literal_declaration')
  trial('短字母标识未声明字面值被拒绝',lambda i,m:i['editorialFacts'][-1].update(originalText='AB3'),'short_sample_literal_declaration')
  trial('单数字样本不误拦真实1遍2遍配置',lambda i,m:i['editorialFacts'][-1].update(originalText='1'))
  trial('纯比例样本交人工审查不作全局禁词',lambda i,m:i['editorialFacts'][-1].update(originalText='1/2'))
  trial('明确声明的单字面值依然严格拦截',lambda i,m:i['editorialFacts'][-1].update(originalText='1',sampleLiterals=['1']),'sample_literal_not_in_public_text')
  save(inv,model);validate_model(model)
  builder=Builder(model,mp,a.reference_docx.resolve());document=builder.build();dp=t/'synthetic.docx';document.save(dp)
  r=audit(model,dp,t,model_path=mp);results.append({'name':'真实Builder独立行叶子模式原生裁剪完整审核','passed':r['status']=='passed','errors':r['errors']})
  er=run(ip,mp,dp);results.append({'name':'实际Word四个区域四个独立行','passed':er['status']=='passed' and len({x['actualWordRow'] for x in er['unitsChecked']})==4,'errors':er['errors']})
  cr=coverage(ip,mp,dp);results.append({'name':'样本后果仅证据仍不丢原覆盖门槛','passed':cr['status']=='passed','errors':cr['errors']})
  def row_of(root,id):
   bm=root.xpath('//w:bookmarkStart[@w:name=$n]',namespaces=NS,n=bookmark_name('module',id))[0]
   while bm.tag!='{'+W+'}tr':bm=bm.getparent()
   return bm
  def corrupt(name,mutate,expected,gate=run):
   with ZipFile(dp) as z:data={n:z.read(n) for n in z.namelist()}
   root=ET.fromstring(data['word/document.xml']);mutate(root);data['word/document.xml']=ET.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True);bad=t/'bad.docx'
   with ZipFile(bad,'w',ZIP_DEFLATED) as z:
    for n,b in data.items():z.writestr(n,b)
   rr=gate(ip,mp,bad) if gate==run else audit(model,bad,t,model_path=mp)
   codes={e['code'] for e in rr['errors']};results.append({'name':name,'passed':expected in codes,'actualErrorCodes':sorted(codes)})
  def same_row(root):
   arow=row_of(root,'M01.1');brow=row_of(root,'M01.2');target=arow.findall('w:tc',NS)[2]
   for cell in brow.findall('w:tc',NS):
    for child in list(cell):
     if child.tag=='{'+W+'}p':target.append(child)
   brow.getparent().remove(brow)
  corrupt('实际Word把字段塞到同一行其他列被拒绝',same_row,'presentation_unique_word_row')
  def bad_crop(root):root.xpath('//a:srcRect',namespaces=NS)[0].set('l','0')
  corrupt('Word裁剪坐标篡改被拒绝',bad_crop,'word_crop_matches_pixels',audit)
  def lose_crop(root):
   e=root.xpath('//a:srcRect',namespaces=NS)[0];e.getparent().remove(e)
  corrupt('Word裁剪缺失被拒绝',lose_crop,'word_crop_matches_pixels',audit)
  for name,change in [('裁剪越界',lambda f:f.update(cropPx=[0,0,999,200])),('裁剪空矩形',lambda f:f.update(cropPx=[20,20,20,40])),('裁图冒充完整图',lambda f:f['evidenceReview'].update(fullFrameStateIds=['ST']))]:
   f=copy.deepcopy(model['figures'][1]);change(f)
   try:image_dimensions(f,t,False);ok=False
   except ValueError:ok=True
   results.append({'name':name,'passed':ok})
  # A landing-state image can belong to a real printed trigger-parent overview,
  # while its precise product rules live in child rows. Keep that binding explicit.
  si=copy.deepcopy(inv);sm=copy.deepcopy(model)
  sm['coverageBindings']['surfaces'][1]['entityId']='M01.1'
  sm['coverageBindings']['states'][0].update(summaryOwnerIds=['M01'])
  save(si,sm);sr=coverage(ip,mp,dp)
  results.append({'name':'可见父总述与父图配合子规则通过','passed':sr['status']=='passed','errors':sr['errors']})
  for name,change,expected in [
   ('虚构summary owner拒绝',lambda b:b.update(summaryOwnerIds=['M404']),'state_summary_owner_exists'),
   ('rules_only未打印summary不能冒充正文',lambda b:b.update(summaryOwnerIds=['M01.1']),'state_summary_is_printed')]:
   badm=copy.deepcopy(sm);change(badm['coverageBindings']['states'][0]);save(si,badm);rr=coverage(ip,mp);codes={e['code'] for e in rr['errors']};results.append({'name':name,'passed':expected in codes,'actualErrorCodes':sorted(codes)})
  badm=copy.deepcopy(sm);badm['chapters'][0]['pages'][0]['modules'][0]['sourceIds']=['OTHER'];save(si,badm);rr=coverage(ip,mp);codes={e['code'] for e in rr['errors']};results.append({'name':'父总述来源不相交拒绝','passed':'state_summary_source_intersection' in codes,'actualErrorCodes':sorted(codes)})
  save(inv,model)
  wrong=copy.deepcopy(model);wrong['coverageBindings']['consequences'][0].update(editorialFactId='E_MODE');save(inv,wrong);rr=coverage(ip,mp);codes={e['code'] for e in rr['errors']};results.append({'name':'真实配置不能借用样本后果豁免','passed':'evidence_only_consequence_role' in codes,'actualErrorCodes':sorted(codes)})
 report={'generatedAt':now(),'status':'passed' if all(r['passed'] for r in results) else 'failed','cases':len(results),'results':results,'limits':['Synthetic fixtures test contracts and actual OOXML only. Real source decomposition, screenshot meaning, prose quality and final pagination need separate review.']};path=output_path(a.out_dir,'分行与正文门槛回归_v1','.json');path.write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps({'status':report['status'],'report':str(path),'cases':len(results),'failed':[r['name'] for r in results if not r['passed']]},ensure_ascii=False));return int(report['status']!='passed')
if __name__=='__main__':raise SystemExit(main())
