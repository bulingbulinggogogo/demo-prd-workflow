#!/usr/bin/env python3
"""Check independently declared presentation hierarchy and editorial dispositions.

This verifies declared identities, source hashes and actual Word rows. It cannot
infer UI regions or judge whether a paraphrase is supported by a screenshot.
"""
from __future__ import annotations
import argparse,hashlib,json,re,unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo
from lxml import etree as ET

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS={'w':W}
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def nonblank(v):return isinstance(v,str) and bool(v.strip())
def normalized_summary(v):return ''.join(c for c in (v or '') if not c.isspace() and not unicodedata.category(c).startswith('P')) if isinstance(v,str) else ''
def idlist(v,nonempty=False):return isinstance(v,list) and (bool(v) or not nonempty) and all(nonblank(x) for x in v) and len(v)==len(set(v))
def bookmark(kind,identifier):
 clean=re.sub(r'[^A-Za-z0-9_]','_',str(identifier))[:15]
 return f'prd_{kind}_{clean}_{hashlib.sha256(str(identifier).encode()).hexdigest()[:10]}'[:40]
def resolve(value,base):
 p=Path(value).expanduser();return (p if p.is_absolute() else base/p).resolve()
def public_texts(model):
 """All authored reader-facing text, excluding provenance and decision evidence."""
 out=[]
 def add(path,value):
  if nonblank(value):out.append({'path':path,'text':value})
 def owner(node,path):
  for f in ('title','summary'):add(path+'.'+f,node.get(f))
  for i,g in enumerate(node.get('groups',[])):
   add(f'{path}.groups[{i}].title',g.get('title'));add(f'{path}.groups[{i}].summary',g.get('summary'))
   for j,item in enumerate(g.get('items',[])):add(f'{path}.groups[{i}].items[{j}].text',item.get('text'))
  for i,ref in enumerate(node.get('sharedRefs',[])):add(f'{path}.sharedRefs[{i}].applicability',ref.get('applicability'))
  for i,e in enumerate(node.get('overviewCoverage',[])):add(f'{path}.overviewCoverage[{i}].locatorText',e.get('locatorText'))
  for f in ('chapters','pages','modules'):
   for i,child in enumerate(node.get(f,[])):owner(child,f'{path}.{f}[{i}]')
 owner(model,'model')
 if model.get('productOverview'):owner(model['productOverview'],'model.productOverview')
 if model.get('interfaceOverview'):
  shell=model['interfaceOverview'];owner(shell,'model.interfaceOverview')
  for i,r in enumerate(shell.get('interfaceRegions',[])):owner(r,f'model.interfaceOverview.interfaceRegions[{i}]')
 for i,f in enumerate(model.get('figures',[])):add(f'model.figures[{i}].caption',f.get('caption'))
 return out

def run(inventory_path,model_path,docx_path=None):
 errors=[];pending=[];checks=Counter();inputs={};unit_results=[];fact_results=[];candidates=[];interaction_report=None;behavior_report=None
 def check(ok,code,**context):
  checks[code]+=1
  if not ok:errors.append({'code':code,**context})
  return bool(ok)
 def wait(code,**context):pending.append({'code':code,**context})
 def result(required=True):
  return {'schemaVersion':'presentation-editorial-report-v1','generatedAt':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'),'required':required,'status':'not_required' if not required else 'failed' if errors else 'needs_verification' if pending else 'passed','validationPassed':not errors,'actualWordChecked':docx_path is not None,'inputs':inputs,'checks':dict(checks),'errors':errors,'pending':pending,'unitsChecked':unit_results,'factsChecked':fact_results,'sampleCandidates':candidates,'interactionReport':interaction_report,'behaviorReport':behavior_report,'limits':['Only declared source decomposition is checked; source-region completeness and semantics need independent review.','Sample candidates are review prompts, not automatic number deletion.','Row checks do not prove rendered pagination or crop meaning.']}
 try:
  model_path=Path(model_path).resolve();model=json.loads(model_path.read_text());inputs['model']=digest(model_path)
  version=model.get('schemaVersion')
  if version not in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):return result(False)
  inline_contract=version in ('0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12')
  inventory_path=Path(inventory_path).resolve();inventory=json.loads(inventory_path.read_text());inputs['inventory']=digest(inventory_path)
  check(model.get('coverageBindings',{}).get('inventorySha256')==inputs['inventory'],'frozen_inventory_sha')
  def review(v,label):
   if not check(isinstance(v,dict),'review_object',kind=label):return
   check(v.get('status') in ('verified','pending'),'review_status',kind=label)
   check(nonblank(v.get('reviewer')) and nonblank(v.get('method')),'review_record',kind=label)
   if v.get('status')!='verified':wait(label+'_pending')
  review(inventory.get('presentationReview'),'presentation_review');review(model.get('editorialReview'),'editorial_review')
  def index(rows,key,label,nonempty=True):
   found={}
   if not check(isinstance(rows,list) and (bool(rows) or not nonempty),'records_array',kind=label):return found
   for row in rows:
    if not check(isinstance(row,dict) and nonblank(row.get(key)),'record_identity',kind=label):continue
    identity=row[key];check(identity not in found,'record_unique',kind=label,id=identity);found[identity]=row
   return found
  units=index(inventory.get('presentationUnits'),'id','presentation_units')
  bindings=index(model.get('presentationBindings'),'unitId','presentation_bindings')
  surfaces={s['id']:s for s in inventory.get('surfaces',[]) if s.get('disposition')=='included'}
  nodes={};owner_ids=set();parents={};items={};item_owners={};kinds={}
  def tree(node,parent=None,kind='document'):
   if kind!='document':
    identity=node.get('id');nodes[identity]=node;parents[identity]=parent;kinds[identity]=kind;owner_ids.add(identity)
   else:identity=None
   for g in node.get('groups',[]):
    nodes[g['id']]=g;parents[g['id']]=identity;kinds[g['id']]='group'
    for item in g.get('items',[]):
     items[item['itemId']]=item;item_owners[item['itemId']]=identity;nodes[item['itemId']]=item;parents[item['itemId']]=item.get('parentId',g['id']) if inline_contract else g['id'];kinds[item['itemId']]='item'
   for field,child_kind in [('chapters','chapter'),('pages','page'),('modules','module')]:
    for child in node.get(field,[]):tree(child,identity,child_kind)
  tree(model)
  for field in ('interfaceOverview','productOverview'):
   if isinstance(model.get(field),dict):tree(model[field],None,'front')
  row_entities={};inline_entities={};entity_units={};inline_row_ancestors={}
  check(set(bindings)==set(units),'presentation_bindings_complete',missing=sorted(set(units)-set(bindings)),extra=sorted(set(bindings)-set(units)))
  for uid,u in units.items():
   check(nonblank(u.get('title')),'presentation_title',unitId=uid)
   check(u.get('kind') in ('page','region','component','field','action','navigation'),'presentation_kind',unitId=uid)
   check(u.get('presentation') in ('row','inline'),'presentation_mode',unitId=uid)
   check(u.get('surfaceId') in surfaces,'presentation_source_surface',unitId=uid)
   check(idlist(u.get('sourceIds'),True),'presentation_sources',unitId=uid)
   parent=u.get('parentUnitId')
   check(parent is None or parent in units and parent!=uid,'presentation_parent_registered',unitId=uid,parent=parent)
   entity=bindings.get(uid,{}).get('entityId')
   check(entity in nodes,'presentation_entity_exists',unitId=uid,entityId=entity)
   if entity in nodes:
    check(bool(set(u.get('sourceIds',[]))&set(nodes[entity].get('sourceIds',[]))),'presentation_entity_source_intersection',unitId=uid,entityId=entity)
   if inline_contract and u.get('presentation')=='row':
    boundary=u.get('rowBoundary',{})
    check(isinstance(boundary,dict),'row_boundary_object',unitId=uid)
    boundary=boundary if isinstance(boundary,dict) else {}
    check(boundary.get('kind') in ('independent_page','independent_dialog','independent_workflow','user_layout'),'row_boundary_kind',unitId=uid)
    check(nonblank(boundary.get('reason')) and idlist(boundary.get('sourceIds'),True),'row_boundary_evidence',unitId=uid)
    check(bool(set(boundary.get('sourceIds',[]))&set(u.get('sourceIds',[]))),'row_boundary_source_intersection',unitId=uid)
    if u.get('kind') in ('field','action'):
     check(boundary.get('kind')=='user_layout','field_action_row_requires_user_layout',unitId=uid)
   if inline_contract and u.get('presentation')=='inline':
    check(kinds.get(entity) in ('group','item'),'inline_unit_requires_text_entity',unitId=uid,entityId=entity,actualKind=kinds.get(entity))
    inline_entities[entity]=uid
   if inline_contract:check(entity not in entity_units,'presentation_distinct_entities',unitId=uid,entityId=entity)
   if u.get('presentation')=='row':
    check(entity in owner_ids,'row_unit_requires_owner',unitId=uid,entityId=entity,actualKind=kinds.get(entity))
    check(entity not in row_entities,'row_units_distinct_entities',unitId=uid,entityId=entity,other=row_entities.get(entity));row_entities[entity]=uid
   entity_units.setdefault(entity,[]).append(uid)
  if inline_contract:
   required_rows={identity for identity,kind in kinds.items() if kind=='module'}
   check(required_rows<=set(row_entities),'all_module_rows_declared',missing=sorted(required_rows-set(row_entities)))
  for uid,u in units.items():
   entity=bindings.get(uid,{}).get('entityId');expected=u.get('parentUnitId');seen=set();p=parents.get(entity);nearest_unit=None
   while p is not None and p not in seen:
    seen.add(p)
    if p in entity_units:nearest_unit=entity_units[p][0];break
    p=parents.get(p)
   if expected is not None:check(nearest_unit==expected,'presentation_nearest_parent',unitId=uid,expected=expected,actual=nearest_unit)
   if inline_contract and u.get('presentation')=='inline':
    cursor=expected;visited_units=set();row_unit=None
    while cursor in units and cursor not in visited_units:
     visited_units.add(cursor)
     if units[cursor].get('presentation')=='row':row_unit=cursor;break
     cursor=units[cursor].get('parentUnitId')
    check(row_unit is not None,'inline_nearest_row_required',unitId=uid)
    if row_unit is not None:
     row_entity=bindings.get(row_unit,{}).get('entityId');inline_row_ancestors[entity]=row_entity
     actual_owner=item_owners.get(entity) if kinds.get(entity)=='item' else parents.get(entity)
     check(actual_owner==row_entity,'inline_same_declared_row_owner',unitId=uid,entityId=entity,expectedOwner=row_entity,actualOwner=actual_owner)
   unit_results.append({'unitId':uid,'entityId':entity,'presentation':u.get('presentation'),'parentUnitId':expected})
   visited=set();cur=uid
   while cur in units:
    if cur in visited:check(False,'presentation_parent_cycle',unitId=uid);break
    visited.add(cur);cur=units[cur].get('parentUnitId')
  # A declared parent row must actually introduce its child rows. A repeated
  # title is not a summary; semantic quality beyond this minimum needs review.
  row_parents={u.get('parentUnitId') for u in units.values() if (inline_contract or u.get('presentation')=='row') and u.get('parentUnitId')}
  for uid in sorted(row_parents):
   entity=bindings.get(uid,{}).get('entityId');node=nodes.get(entity,{})
   if entity in owner_ids:
    summary=normalized_summary(node.get('summary'));title=normalized_summary(node.get('title'))
    check(bool(summary) and node.get('bodyMode')!='rules_only','row_parent_printed_summary',unitId=uid,entityId=entity)
    check(bool(summary) and summary!=title,'row_parent_summary_not_title',unitId=uid,entityId=entity)
  if docx_path is not None:
   docx_path=Path(docx_path).resolve();inputs['docx']=digest(docx_path)
   with ZipFile(docx_path) as z:root=__import__("docx_logical_rows").canonicalize(ET.fromstring(z.read('word/document.xml')))
   starts={}
   for e in root.xpath('//w:bookmarkStart',namespaces=NS):starts.setdefault(e.get('{'+W+'}name'),[]).append(e)
   rows={};entity_word_rows={};all_rows=root.xpath('//w:tr',namespaces=NS);row_numbers={row:i for i,row in enumerate(all_rows)}
   for entity,uid in row_entities.items():
    kind='module' if kinds.get(entity)=='module' else 'ov';matches=starts.get(bookmark(kind,entity),[])
    if not check(len(matches)==1,'presentation_word_anchor_unique',unitId=uid,entityId=entity):continue
    row=matches[0]
    while row is not None and row.tag!='{'+W+'}tr':row=row.getparent()
    if not check(row is not None,'presentation_actual_table_row',unitId=uid):continue
    check(row not in rows,'presentation_unique_word_row',unitId=uid,other=rows.get(row));rows[row]=uid;entity_word_rows[entity]=row
    for r in unit_results:
     if r['unitId']==uid:r['actualWordRow']=row_numbers[row]
   if inline_contract:
    paragraph_order={e:i for i,e in enumerate(root.xpath('//w:p',namespaces=NS))}
    def ancestor(e,tag):
     while e is not None and e.tag!='{'+W+'}'+tag:e=e.getparent()
     return e
    for entity,uid in inline_entities.items():
     matches=starts.get(bookmark('rule',entity),[])
     if not check(len(matches)==1,'inline_word_anchor_unique',unitId=uid,entityId=entity):continue
     paragraph=ancestor(matches[0],'p');cell=ancestor(matches[0],'tc');row=ancestor(matches[0],'tr')
     expected_text=nodes[entity].get('title') if kinds.get(entity)=='group' else nodes[entity].get('text')
     actual_text=''.join(paragraph.xpath('.//w:t/text()',namespaces=NS)) if paragraph is not None else None
     check(actual_text==expected_text,'inline_actual_text',unitId=uid,entityId=entity)
     expected_owner=inline_row_ancestors.get(entity);expected_row=entity_word_rows.get(expected_owner)
     check(row is not None and row==expected_row,'inline_actual_same_row',unitId=uid,entityId=entity,expectedOwner=expected_owner)
     cells=expected_row.findall('w:tc',NS) if expected_row is not None else []
     check(len(cells)==3 and cell==cells[2],'inline_actual_right_cell',unitId=uid,entityId=entity)
     num=paragraph.find('w:pPr/w:numPr',NS) if paragraph is not None else None
     ilvl=num.find('w:ilvl',NS) if num is not None else None
     numid=num.find('w:numId',NS) if num is not None else None
     expected_level=0 if kinds.get(entity)=='group' else nodes[entity].get('level')
     check(ilvl is not None and numid is not None,'inline_native_numbering',unitId=uid)
     actual_level=int(ilvl.get('{'+W+'}val','-1')) if ilvl is not None else None
     check(actual_level==expected_level,'inline_native_level',unitId=uid,expected=expected_level,actual=actual_level)
     parent_entity=parents.get(entity)
     if parent_entity in inline_entities:
      pms=starts.get(bookmark('rule',parent_entity),[])
      if check(len(pms)==1,'inline_parent_anchor_unique',unitId=uid):
       pp=ancestor(pms[0],'p')
       check(ancestor(pp,'tc')==cell,'inline_parent_same_cell',unitId=uid)
       check(paragraph_order.get(pp,-1)<paragraph_order.get(paragraph,-1),'inline_parent_before_child',unitId=uid)
       pn=pp.find('w:pPr/w:numPr',NS) if pp is not None else None
       pl=pn.find('w:ilvl',NS) if pn is not None else None
       parent_level=int(pl.get('{'+W+'}val','-1')) if pl is not None else None
       check(parent_level is not None and actual_level==parent_level+1,'inline_actual_direct_level',unitId=uid,parentLevel=parent_level,actualLevel=actual_level)
     for r in unit_results:
      if r['unitId']==uid:r['actualWordRow']=row_numbers.get(row);r['actualWordLevel']=actual_level
  facts=index(inventory.get('editorialFacts'),'id','editorial_facts')
  dispositions=index(model.get('editorialDispositions'),'factId','editorial_dispositions')
  check(set(dispositions)==set(facts),'editorial_dispositions_complete',missing=sorted(set(facts)-set(dispositions)),extra=sorted(set(dispositions)-set(facts)))
  questions={q['id'] for q in model.get('pendingQuestions',[])};covered=set();texts=public_texts(model);evidence_checked={}
  for fid,f in facts.items():
   role=f.get('factRole');check(role in ('product_rule','sample_observation','ui_configuration','ui_copy','unresolved'),'fact_role',factId=fid)
   check(idlist(f.get('sourceIds'),True),'editorial_fact_sources',factId=fid)
   evidence=f.get('evidence',{});valid_evidence=False
   if isinstance(evidence,dict) and nonblank(evidence.get('path')):
    path=resolve(evidence['path'],inventory_path.parent)
    if path not in evidence_checked:evidence_checked[path]=digest(path) if path.is_file() else None
    valid_evidence=evidence_checked[path] is not None and evidence_checked[path]==evidence.get('sha256')
   check(valid_evidence,'editorial_evidence_current_hash',factId=fid)
   d=dispositions.get(fid,{});treatment=d.get('treatment');targets=d.get('itemIds',[])
   check(treatment in ('rule','field','ui_copy','evidence_only','pending_question'),'editorial_treatment',factId=fid)
   check(nonblank(d.get('reason')),'editorial_disposition_reason',factId=fid)
   check(idlist(targets),'editorial_item_ids',factId=fid)
   if treatment in ('rule','field','ui_copy'):
    check(bool(targets),'editorial_body_targets_required',factId=fid)
    for target in targets:
     if check(target in items,'editorial_target_item_exists',factId=fid,itemId=target):
      covered.add(target);check(bool(set(f.get('sourceIds',[]))&set(items[target].get('sourceIds',[]))),'editorial_item_source_intersection',factId=fid,itemId=target)
   else:
    check(not targets,'evidence_only_has_no_body_targets',factId=fid)
    check(role in ('sample_observation','unresolved'),'evidence_only_role',factId=fid)
   if treatment=='pending_question':check(d.get('questionId') in questions,'editorial_pending_question_exists',factId=fid,questionId=d.get('questionId'))
   original=f.get('originalText');literals=f.get('sampleLiterals',[])
   check(idlist(literals),'sample_literals_array',factId=fid)
   if literals:check(role in ('sample_observation','unresolved'),'sample_literals_role',factId=fid)
   if role in ('sample_observation','unresolved'):
    if nonblank(original):
     normalized=re.sub(r'\s+','',original)
     # Short multi-character identifiers need an explicit literal declaration.
     # Numeric observations/ratios remain subject to editorial review: treating
     # a sample count such as "1" as a global banned token would reject genuine
     # product choices such as "1遍". Explicit literals stay strict at any length.
     if role=='sample_observation' and 1<len(normalized)<8 and any(c.isalpha() for c in normalized):
      check(bool(literals),'short_sample_literal_declaration',factId=fid)
     if len(normalized)>=8:
      for text in texts:
       check(normalized not in re.sub(r'\s+','',text['text']),'sample_original_not_in_public_text',factId=fid,path=text['path'])
    for literal in literals:
     for text in texts:
      check(re.sub(r'\s+','',literal) not in re.sub(r'\s+','',text['text']),'sample_literal_not_in_public_text',factId=fid,literal=literal,path=text['path'])
   fact_results.append({'factId':fid,'factRole':role,'treatment':treatment,'itemIds':targets,'questionId':d.get('questionId'),'evidenceVerified':valid_evidence})
  check(set(items)<=covered,'all_body_items_editorially_covered',missing=sorted(set(items)-covered))
  candidate_pattern=re.compile(r'示例|样例|当前演示|本次打开时|图中第|例如[「“]|隔离会话|取证过程|测试脚本|本轮实测|实际校验|核对操作人|[·]\s*[a-z][a-z_-]*$|\b[a-z][a-z_-]*\s+校验')
  candidates.extend(t for t in texts if candidate_pattern.search(t['text']))
  if candidates:
   reviewed=model.get('editorialReview',{}).get('candidateDecisions',[])
   decisions={d.get('path'):d for d in reviewed if isinstance(d,dict)} if isinstance(reviewed,list) else {}
   for c in candidates:
    d=decisions.get(c['path'],{})
    check(d.get('decision')=='retain_product_text' and nonblank(d.get('reason')) and d.get('textSha256')==hashlib.sha256(c['text'].encode()).hexdigest(),'sample_candidate_review',path=c['path'])
  if inline_contract:
   from interaction_coverage_audit import run as interaction_audit
   interaction_report=interaction_audit(inventory_path,model_path,docx_path)
   errors.extend({**entry,'gate':'interaction_coverage'} for entry in interaction_report.get('errors',[]))
   pending.extend({**entry,'gate':'interaction_coverage'} for entry in interaction_report.get('pending',[]))
   checks.update({'interaction_'+key:value for key,value in interaction_report.get('checks',{}).items()})
  if version in ('0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
   from behavior_coverage_audit import run as behavior_audit
   behavior_report = behavior_audit(inventory, model, inventory_path, docx_path)
   errors.extend({**entry,'gate':'behavior_coverage'} for entry in behavior_report['errors'])
   pending.extend({**entry,'gate':'behavior_coverage'} for entry in behavior_report['pending'])
  check(digest(model_path)==inputs['model'] and digest(inventory_path)==inputs['inventory'],'presentation_editorial_inputs_stable')
  for path,sha in evidence_checked.items():check(path.is_file() and digest(path)==sha,'editorial_evidence_stable',path=str(path))
 except (OSError,ValueError,KeyError,TypeError,AttributeError,ImportError) as exc:check(False,'presentation_editorial_read_error',error=str(exc))
 return result()

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('inventory',type=Path);p.add_argument('--model',type=Path,required=True);p.add_argument('--docx',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.inventory,a.model,a.docx);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({'status':r['status'],'errors':len(r['errors']),'pending':len(r['pending']),'report':str(a.out)},ensure_ascii=False));return int(r['status']=='failed')
if __name__=='__main__':raise SystemExit(main())
