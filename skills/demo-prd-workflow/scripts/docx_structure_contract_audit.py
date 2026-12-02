#!/usr/bin/env python3
"""Validate product structure and bind it to the actual flat-table DOCX.

Pass proves this declared contract only. Image meaning, source semantics, rendered
pagination and DingTalk import require independent actual review.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime
import hashlib,json,posixpath,re
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo
from lxml import etree as ET
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS={'w':W,'r':R,'a':'http://schemas.openxmlformats.org/drawingml/2006/main','wp':'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing','pr':'http://schemas.openxmlformats.org/package/2006/relationships'}
FORBIDDEN=re.compile(r'[\\:*?"<>|]|[\U0001F000-\U0001FAFF\u2600-\u27BF]')
def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%y%m%d_%H%M')
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')
def safe_output(path):
 for part in Path(path).resolve().parts[1:]:
  if FORBIDDEN.search(part):raise ValueError('不合规输出路径段：'+part)
def output_path(directory,basename,suffix,timestamp=None):
 directory=Path(directory).resolve();safe_output(directory/(basename+suffix));timestamp=timestamp or stamp();p=directory/f'{basename}_{timestamp}{suffix}';i=2
 while p.exists():p=directory/f'{basename}_{i}_{timestamp}{suffix}';i+=1
 return p
def bookmark_name(kind,identifier):
 clean=re.sub(r'[^A-Za-z0-9_]', '_',str(identifier))[:15];digest=hashlib.sha256(str(identifier).encode()).hexdigest()[:10]
 return f'prd_{kind}_{clean}_{digest}'[:40]
def title(node):return str(node.get('title',node.get('name',''))).strip()
def resolve_path(value,base):
 p=Path(value).expanduser();return (p if p.is_absolute() else Path(base)/p).resolve()
def crop_geometry(figure,pixel_width,pixel_height):
 crop=figure.get('cropPx')
 if crop is None:return pixel_width,pixel_height,None
 if not isinstance(crop,list) or len(crop)!=4 or any(type(x) is not int for x in crop):raise ValueError('cropPx须为四个整数像素边界')
 left,top,right,bottom=crop
 if not (0<=left<right<=pixel_width and 0<=top<bottom<=pixel_height):raise ValueError('cropPx为空或超出原图边界')
 if crop==[0,0,pixel_width,pixel_height]:raise ValueError('完整图应省略cropPx，不声明无效裁剪')
 if figure.get('evidenceReview',{}).get('fullFrameStateIds'):raise ValueError('裁剪视口不能声明完整界面图证')
 attrs={'l':round(left/pixel_width*100000),'t':round(top/pixel_height*100000),'r':round((pixel_width-right)/pixel_width*100000),'b':round((pixel_height-bottom)/pixel_height*100000)}
 return right-left,bottom-top,attrs
def window_capture_error(figure):
 capture=figure.get('windowCapture')
 if 'windowCapture' not in figure:return None
 if not isinstance(capture,dict) or capture.get('kind') not in {'product_viewport','native_feedback'}:
  return '整窗采集须说明产品视口或原生反馈区域'
 rect=capture.get('visibleRect')
 if not isinstance(rect,list) or len(rect)!=4 or any(type(x) is not int for x in rect):
  return '整窗采集须登记四个整数像素边界'
 if not str(capture.get('reason','')).strip():return '整窗采集须有边界复核依据'
 if figure.get('cropPx') is not None:return '整窗图片不得用Word原生裁剪隐藏界面外像素'
 if not figure.get('rawPath') or figure.get('rawPath')==figure.get('path'):
  return '整窗原图与嵌图须独立保存'
 return None

def validate_window_capture(figure,base):
 if 'windowCapture' not in figure:return
 error=window_capture_error(figure)
 if error:raise ValueError(error)
 from PIL import Image
 raw=resolve_path(figure['rawPath'],base);source=resolve_path(figure['path'],base)
 if source==raw:raise ValueError('整窗原图与嵌图实际路径相同')
 left,top,right,bottom=figure['windowCapture']['visibleRect']
 with Image.open(raw) as original,Image.open(source) as derived:
  if not (0<=left<right<=original.width and 0<=top<bottom<=original.height):
   raise ValueError('整窗采集边界超出原图')
  if original.size==(right-left,bottom-top):raise ValueError('整窗采集嵌图须排除外围界面')
  if derived.format!='PNG' or derived.size!=(right-left,bottom-top):
   raise ValueError('整窗采集须嵌入正确尺寸的无损PNG副本')
  if original.crop((left,top,right,bottom)).convert('RGBA').tobytes()!=derived.convert('RGBA').tobytes():
   raise ValueError('整窗采集嵌图与所登记的原图区域像素不同')

def figure_map(model):return {f['figureId']:f for f in model.get('figures',[])}
def walk_modules(modules):
 for m in modules:
  yield m
  yield from walk_modules(m.get('modules',[]))
def product_chapters(model):
 return [c for c in model.get('chapters',[]) if c.get('chapterType','product')=='product']
def shared_chapters(model):
 return [c for c in model.get('chapters',[]) if c.get('chapterType')=='shared']
def appendix_letter(index):
 out=''
 while index>=0:
  index,remainder=divmod(index,26);out=chr(65+remainder)+out;index-=1
 return out
def product_overview(model):
 value=model.get('productOverview')
 if value is None:return None
 node=dict(value);children=product_chapters(model)
 if model.get('schemaVersion')in ('0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') and model.get('interfaceOverview'):
  menu=node.get('menuDescriptions',{})
  children=[{**chapter,'summary':menu.get(chapter['navigationRootId'],chapter['summary'])} for chapter in children]
 node['_productChildren']=children
 for field in ('scopeIds','sourceIds'):
  node.setdefault(field,list(dict.fromkeys(i for c in children for i in c.get(field,[]))))
 return node
def owners(model):
 shell=model.get('interfaceOverview')
 if shell is not None:yield shell
 overview=product_overview(model)
 if overview is not None:yield overview
 for c in model.get('chapters',[]):
  yield c
  for p in c.get('pages',[]):
   yield p
   yield from walk_modules(p.get('modules',[]))
def node_map(model):
 result={o['id']:o for o in owners(model)}
 for o in owners(model):
  for g in o.get('groups',[]):result[g['id']]=g
  for r in o.get('sharedRefs',[]):result[r['id']]=r
 return result
def direct_children(owner):
 """Return the direct expansion, including product-only top-level composition."""
 if 'interfaceRegions' in owner:return list(owner['interfaceRegions'])
 if '_productChildren' in owner:return list(owner['_productChildren'])
 if 'pages' in owner:return list(owner['pages'])
 if owner.get('compositionScope')=='interface_only':return list(owner.get('modules',[]))
 return list(owner.get('groups',[]))+list(owner.get('modules',[]))+list(owner.get('sharedRefs',[]))
def needs_composition(owner):
 if owner.get('compositionScope')=='interface_only':return bool(owner.get('modules',[]))
 if owner.get('bodyMode')=='rules_only':return False
 return 'interfaceRegions' in owner or '_productChildren' in owner or 'pages' in owner or ('modules' in owner and 'groups' not in owner) or bool(owner.get('modules') or owner.get('sharedRefs')) or len(owner.get('groups',[]))>1 or owner.get('showComposition') is True
def is_page(model,owner):return any(owner is p for c in model['chapters'] for p in c['pages'])
def has_composition(model,owner):
 # One inline detail group already states the module's composition. Shared
 # references follow that group directly; they must not create a second,
 # misleading "internal composition" directory around the same group.
 if model.get('schemaVersion') in ('0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') and not is_page(model,owner) and 'pages' not in owner and '_productChildren' not in owner and 'interfaceRegions' not in owner and len(owner.get('groups',[]))==1 and not owner.get('modules') and owner.get('showComposition') is not True:
  return False
 return is_page(model,owner) or needs_composition(owner)
def composition_sections(model,owner):
 """Classify by actual entity type, never by a displayed ID or vague label."""
 children=direct_children(owner);buckets={}
 groups={g['id'] for g in owner.get('groups',[])}
 pages={p['id'] for p in owner.get('pages',[])}
 for child in children:
  if 'interfaceRegions' in owner:key,label='regions','界面组成'
  elif '_productChildren' in owner:key,label='navigation',('导航菜单组成' if owner.get('menuDescriptions') else '一级入口组成')
  elif child['id'] in pages:key,label='pages','页面组成'
  elif 'targetId' in child:key,label='references','共用规则引用'
  elif child.get('outlineSection') is True:key,label='subpages',('下级页面' if owner.get('outlineSection') or is_page(model,owner) else '可进入页面')
  elif child['id'] in groups:key,label='groups','功能组组成'
  else:key,label='modules','模块组成'
  if key not in buckets:buckets[key]={'key':key,'label':label,'children':[]}
  buckets[key]['children'].append(child)
 result=list(buckets.values())
 for group in result:group['text']=f"{group['label']}（{len(group['children'])}项）"
 return result
def valid_caption_state(figure):
 """A reviewed short state label must appear literally in the generated caption."""
 if 'captionState' not in figure:return True
 state=figure['captionState']
 return isinstance(state,str) and bool(state.strip()) and state.strip() in figure.get('caption','')

def mixed_composition_summary(model, owner, summary):
 """Detect an untyped membership assertion in the summary of a mixed owner."""
 buckets={g['key']: [c.get('title','') for c in g['children']]
          for g in composition_sections(model,owner)}
 if 'subpages' not in buckets:
  return False
 is_module=not (owner.get('outlineSection') or is_page(model,owner))
 for clause in re.findall(r'(?:由|包含|包括)([^。！？；;]+?)(?:组成|构成|[。！？；;]|$)', summary):
  terms={term.strip('“”「」 ') for term in re.split(r'[、，,]|以及|和', clause)}
  if terms.intersection(buckets['subpages']) and (is_module or any(terms.intersection(buckets.get(k, [])) for k in ('modules','groups'))):
   return True
 return False

def composition_label(model,owner):
 groups=composition_sections(model,owner)
 if len(groups)>1:raise ValueError('Mixed entity kinds require separate typed composition headings')
 return groups[0]['text'] if groups else '组成（0项）'
def composition_anchor(owner,group,index):
 return ('comp',owner['id']) if index==0 else ('compgroup',owner['id']+'__'+group['key'])
def chapter_for(model,node):
 if model.get('schemaVersion') in ('0.3.11','0.3.12'):
  from outline_structure import index
  cid=index(model)[2].get(node.get('id'))
  return next((c for c in model['chapters'] if c['id']==cid),None)
 for c in model['chapters']:
  if c['id']==node.get('id') or any(p['id']==node.get('id') for p in c['pages']):return c
 return None
def display_identifier(model,node):
 if model.get('schemaVersion') in ('0.3.11','0.3.12'):
  from outline_structure import display_identifier as outline_identifier
  return outline_identifier(model,node)
 if node.get('displayId') and (model.get('schemaVersion') not in ('0.3.1','0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') or chapter_for(model,node) is None):return str(node['displayId']).strip()
 for c in model['chapters']:
  shared=c.get('chapterType')=='shared'
  prefix=appendix_letter(shared_chapters(model).index(c)) if shared else str(product_chapters(model).index(c)+1)
  if c['id']==node.get('id'):return '附录 '+prefix if shared else prefix
  for pi,p in enumerate(c['pages'],1):
   if p['id']==node.get('id'):return f'{prefix}.{pi}'
 if any(m['id']==node.get('id') for c in model['chapters'] for p in c['pages'] for m in walk_modules(p.get('modules',[]))):
  return node['id'] if re.fullmatch(r'M[0-9]+(?:\.[0-9]+)*',node['id']) else ''
 return ''
def heading_text(model,node):
 chapter=chapter_for(model,node)
 if chapter is not None and chapter.get('chapterType')=='shared':
  return display_identifier(model,node)+'　'+node['title']
 return node['title']
def display_label(model,node):
 if 'targetId' in node:return display_label(model,node_map(model)[node['targetId']])
 identifier=display_identifier(model,node)
 return (identifier+' ' if identifier else '')+title(node)
def owner_label_text(model,owner,overview=False):
 if overview:
  label=title(owner) if '_productChildren' in owner or 'interfaceRegions' in owner else '共用附录总览' if owner.get('chapterType')=='shared' else '章节总览' if 'pages' in owner else '页面总览'
 else:label='页面总览' if model.get('schemaVersion') in ('0.3.11','0.3.12') and owner.get('outlineSection') else title(owner)
 identifier=display_identifier(model,owner)
 return (identifier+'\n' if identifier else '')+label
def pending_heading(model):
 return '附录 '+appendix_letter(len(shared_chapters(model)))+'　待确认的业务问题'
def pending_question_text(question):
 return question['id']+'　'+question['question'].strip()
def pending_module_text(model,question):
 nodes=node_map(model)
 return '涉及模块　'+'、'.join(display_label(model,nodes[i]) for i in question['moduleIds'])
PENDING_INTRO='以下问题沿用原编号，均待确认；本稿不预设业务决定。'

def duplicate_label_text(left,right):
 # Presentation deduplication only: business rules and descriptive differences remain intact.
 return re.sub(r'\s+','',left).rstrip('。；;.')==re.sub(r'\s+','',right).rstrip('。；;.')
def composition_text(node,model=None,mode=None):
 if 'targetId' in node:
  return '引用 '+display_label(model,node)+'：'+node['applicability'].strip()
 label=display_label(model,node);summary=node['summary'].strip()
 if mode=='names_only' and node.get('role') not in ('primary_navigation','context_navigation','content'):return label
 if duplicate_label_text(summary,title(node)) or duplicate_label_text(summary,label):return label
 return label+'：'+summary
def shared_definition_text(model,node):
 nodes=node_map(model)
 entries=[nodes[i] for i in node['sharedDefinition']['appliesTo']]
 names=[title(entry) for entry in entries]
 labels=[display_label(model,entry) if names.count(name)>1 else name for entry,name in zip(entries,names)]
 return '共用范围：'+'、'.join(labels)+'。'
def coverage_text(model,owner,entry):
 children={c['id']:c for c in direct_children(owner)}
 targets=[children[cid] for cid in entry['childIds']]
 names='、'.join(display_label(model,node) for node in targets)
 location=entry['locatorText'].strip()
 prefix='图 '+entry['figureId']+' 定位：'+names
 if duplicate_label_text(location,names) or duplicate_label_text(location,'、'.join(title(node) for node in targets)):return prefix
 return prefix+'；'+location
def coverage_identity(owner,index):return owner['id']+'__'+str(index+1)
def load_model(path):
 model=json.loads(Path(path).read_text(encoding='utf-8'));validate_model(model);return model

def validate_model(model):
 errors=[];seen=set();all_owners=[];all_refs=[];module_by_id={};page_by_id={};parent_by_id={}
 def text(n,k,where):
  if not isinstance(n.get(k),str) or not n[k].strip():errors.append(f'{where}.{k}必须为非空文字')
 def ids(n,k,where,required=False):
  v=n.get(k,[])
  if not isinstance(v,list) or (required and not v) or any(not isinstance(x,str) or not x.strip() for x in v) or len(v)!=len(set(v)):errors.append(f'{where}.{k}须为不重复非空ID数组')
 def identify(n,key,where):
  v=n.get(key)
  if not isinstance(v,str) or not v.strip():errors.append(where+'.'+key+'须为非空ID');return ''
  if v in seen:errors.append('重复语义ID：'+v)
  seen.add(v);ids(n,'scopeIds',where,True);ids(n,'sourceIds',where,True);return v
 def refs(n):
  rs=n.get('sharedRefs',[])
  if not isinstance(rs,list):errors.append(n.get('id','')+'.sharedRefs须为数组');return
  for ref in rs:
   identify(ref,'id','sharedRef');text(ref,'targetId','sharedRef');text(ref,'applicability','sharedRef');all_refs.append((n,ref))
 def group(g):
  gid=identify(g,'id','group');text(g,'title',gid);text(g,'summary',gid)
  items=g.get('items',[])
  if not isinstance(items,list) or not items:errors.append(gid+'.items须为非空数组');return
  ancestry={0:gid};last=0
  for item in items:
   iid=identify(item,'itemId','item');text(item,'text',iid);level=item.get('level')
   if 'label' in item:
    label=item['label']
    if model.get('schemaVersion') not in ('0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') or not isinstance(label,str) or not label.strip() or not isinstance(item.get('text'),str) or not item['text'].startswith(label):errors.append(iid+'.label仅0.3.3及以后支持且须为text的非空精确前缀')
   if type(level) is not int or not 1<=level<=8:errors.append(iid+'.level须为1–8');continue
   if level>last+1:errors.append(iid+'发生列表跳级')
   if item.get('parentId')!=ancestry.get(level-1):errors.append(iid+'的语义直接父项不符')
   ancestry={k:v for k,v in ancestry.items() if k<level};ancestry[level]=iid;last=level
 def module(m,parent):
  mid=identify(m,'id','module');text(m,'title',mid);text(m,'summary',mid);all_owners.append(m);module_by_id[mid]=m;parent_by_id[mid]=parent['id'];refs(m)
  if 'breakBefore' in m and type(m['breakBefore']) is not bool:errors.append(mid+'.breakBefore仅接受布尔值；它是可选版式提示，不改变业务规则')
  if m.get('bodyMode') not in (None,'standard','rules_only'):errors.append(mid+'.bodyMode无效')
  if m.get('bodyMode')=='rules_only' and (model.get('schemaVersion') not in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') or m.get('modules') or m.get('sharedRefs') or len(m.get('groups',[]))!=1 or m.get('showComposition')):errors.append(mid+'仅单功能组且无子模块/引用的叶子可用rules_only')
  for key in ('groups','modules'):
   if not isinstance(m.get(key,[]),list):errors.append(mid+'.'+key+'须为数组')
  if not (m.get('groups') or m.get('modules') or m.get('sharedRefs')):errors.append(mid+'须有规则、子模块或共用引用')
  for g in m.get('groups',[]):group(g)
  for child in m.get('modules',[]):module(child,m)
 text(model,'title','model');ids(model,'scopeIds','model',True);ids(model,'sourceIds','model',True)
 if model.get('schemaVersion') in ('0.2.9','0.3.1','0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
  text(model,'coverageInventory','model')
  if not isinstance(model.get('coverageBindings'),dict) or not re.fullmatch(r'[0-9a-f]{64}',str(model.get('coverageBindings',{}).get('inventorySha256',''))):errors.append('2.9必须绑定真实独立清单及其SHA256；仅已有模型自查不构成覆盖门槛')
 if model.get('schemaVersion','0.2.8') not in ('0.2.8','0.2.9','0.3.1','0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):errors.append('不支持的schemaVersion')
 if 'productOverview' in model and not isinstance(model['productOverview'],dict):errors.append('productOverview须为对象')
 if model.get('schemaVersion') in ('0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
  scope=model.get('deliveryScope',{})
  if not isinstance(scope,dict) or scope.get('artifactType') not in ('full_prd','verification_excerpt'):errors.append('0.3.4及以后须声明deliveryScope.artifactType')
  elif scope.get('artifactType')=='full_prd' and not isinstance(model.get('productOverview'),dict):errors.append('完整PRD必须包含产品总览，不能以局部片段替代')
 overview=product_overview(model) if isinstance(model.get('productOverview'),dict) else None
 if overview is not None:
  oid=identify(overview,'id','productOverview');text(overview,'title',oid);text(overview,'summary',oid);all_owners.append(overview)
 if 'interfaceOverview' in model:
  shell=model['interfaceOverview']
  if model.get('schemaVersion')not in ('0.3.6','0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') or not isinstance(shell,dict):
   errors.append('interfaceOverview须为0.3.6对象')
  else:
   sid=identify(shell,'id','interfaceOverview');text(shell,'title',sid);text(shell,'summary',sid);all_owners.append(shell)
   regions=shell.get('interfaceRegions')
   if not isinstance(regions,list) or not regions:raise ValueError('interfaceRegions须为非空区域数组')
   for region in regions:
    rid=identify(region,'id','interfaceRegion');text(region,'title',rid);text(region,'summary',rid)
 cs=model.get('chapters',[])
 if not isinstance(cs,list) or not cs:raise ValueError('chapters须为非空数组')
 for c in cs:
  cid=identify(c,'id','chapter');text(c,'title',cid);text(c,'summary',cid);all_owners.append(c)
  if model.get('schemaVersion') in ('0.3.1','0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
   if c.get('chapterType') not in ('product','shared'):errors.append(cid+'.chapterType须为product或shared')
   if c.get('chapterType')=='product':text(c,'navigationRootId',cid)
   elif c.get('navigationRootId'):errors.append(cid+'共用附录不能绑定产品导航根')
  ps=c.get('pages',[])
  if not isinstance(ps,list) or not ps:errors.append(cid+'.pages须非空');continue
  for p in ps:
   pid=identify(p,'id','page');text(p,'title',pid);text(p,'summary',pid);all_owners.append(p);page_by_id[pid]=p;refs(p)
   if p.get('keepTogether') and (p.get('groups') or p.get('modules')):
    proof=p.get('paginationEvidence',{})
    try:
     image=Path(proof['path'])
     payload={k:v for k,v in p.items() if k!='paginationEvidence'}
     content_hash=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
     finite=(proof.get('kind')=='rendered_page' and proof.get('ownerId')==pid
             and proof.get('singlePage') is True and bool(proof.get('finding'))
             and proof.get('ownerContentSha256')==content_hash
             and image.is_file() and hashlib.sha256(image.read_bytes()).hexdigest()==proof.get('sha256'))
    except (KeyError,TypeError,OSError):finite=False
    if not finite:errors.append(pid+'页面内容行不可仅凭估算keepTogether；须匹配本内容的真实单页渲染证据，否则保留可分页')
   for key in ('groups','modules'):
    if not isinstance(p.get(key,[]),list):errors.append(pid+'.'+key+'须为数组')
   if not (p.get('groups') or p.get('modules') or p.get('sharedRefs')):errors.append(pid+'须有规则、模块或共用引用')
   # A real page may carry all of its regions and fields in one table row.
   # Validate that native text tree instead of forcing artificial module rows.
   for g in p.get('groups',[]) if isinstance(p.get('groups',[]),list) else []:group(g)
   for m in p.get('modules',[]) if isinstance(p.get('modules',[]),list) else []:module(m,p)
 if model.get('schemaVersion') in ('0.3.1','0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
  if not product_chapters(model):errors.append('须有产品主章')
  if [c['id'] for c in cs] != [c['id'] for c in product_chapters(model)+shared_chapters(model)]:errors.append('产品主章须先于共用附录')
 questions=model.get('pendingQuestions',[])
 if not isinstance(questions,list):errors.append('pendingQuestions须为数组')
 else:
  question_ids=set()
  for question in questions:
   if not isinstance(question,dict):errors.append('pendingQuestions每项须为对象');continue
   text(question,'id','pendingQuestion');text(question,'question','pendingQuestion');ids(question,'moduleIds','pendingQuestion',True)
   if question.get('id') in question_ids:errors.append('待确认问题编号重复')
   question_ids.add(question.get('id'))
   if not set(question.get('moduleIds',[]))<=(set(module_by_id)|set(page_by_id)):errors.append('待确认问题引用不存在的页面或模块')
 if 'confirmationLink' in model:
  if not isinstance(model['confirmationLink'],dict):errors.append('confirmationLink须为对象')
  else:
   text(model['confirmationLink'],'label','confirmationLink');text(model['confirmationLink'],'path','confirmationLink')
  if not questions:errors.append('confirmationLink须配套pendingQuestions')
 figs=model.get('figures',[])
 if not isinstance(figs,list):raise ValueError('figures须为数组')
 fids=set()
 for f in figs:
  fid=f.get('figureId')
  if not isinstance(fid,str) or not fid or fid in fids:errors.append('figureId缺失或重复')
  fids.add(fid);text(f,'path',str(fid));text(f,'caption',str(fid));ids(f,'scopeIds',str(fid),True);ids(f,'sourceIds',str(fid),True)
  if not valid_caption_state(f):errors.append(str(fid)+'图注缺少已从真实画面核实的状态短语')
  boundary_error=window_capture_error(f)
  if boundary_error:errors.append(str(fid)+boundary_error)
  if 'cropPx' in f:
   crop=f['cropPx']
   if model.get('schemaVersion') not in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') or not isinstance(crop,list) or len(crop)!=4 or any(type(x) is not int for x in crop):errors.append(str(fid)+'.cropPx仅0.3.2及以后支持四个整数边界')
   if f.get('evidenceReview',{}).get('fullFrameStateIds'):errors.append(str(fid)+'裁图不能声明fullFrameStateIds')
 used=set()
 for o in all_owners:
  oid=o['id'];ids(o,'figures',oid);used.update(o.get('figures',[]))
  if mixed_composition_summary(model,o,o.get('summary','')):
   errors.append(oid+'总述将可进入页面混入组成；请分开写直接模块与跳转页面')
  if 'outlineOrder' in o:
   from outline_structure import rendered_children
   order=o['outlineOrder']
   if not (o.get('outlineSection') or is_page(model,o)) or not isinstance(order,list) or not order or any(not isinstance(v,str) for v in order):
    errors.append(oid+'.outlineOrder 仅可用于有下级页面的章节，并须提供页面ID列表')
   elif not isinstance(o.get('outlineOrderReason'),str) or not o['outlineOrderReason'].strip():
    errors.append(oid+'.outlineOrderReason 须说明源入口或用户确定的编排依据')
   else:
    try:rendered_children(o)
    except ValueError as exc:errors.append(oid+' '+str(exc))
  if o.get('compositionMode') not in (None,'full','names_only'):errors.append(oid+'.compositionMode无效')
  for flag in ('keepTogether','breakBefore'):
   if flag in o and type(o[flag]) is not bool:errors.append(oid+'.'+flag+'须为布尔值')
  if 'figureGroups' in o:
   groups=o['figureGroups']
   if not isinstance(groups,list) or any(not isinstance(g,list) or not g for g in groups):
    errors.append(oid+'.figureGroups须为非空图组数组')
   elif [fid for group in groups for fid in group]!=o.get('figures',[]):
    errors.append(oid+'.figureGroups须按figures原顺序完整分组，不可漏图、重复或重排')
  if any(f not in fids for f in o.get('figures',[])):errors.append(oid+'引用未知图片')
  if has_composition(model,o) or o.get('overviewCoverage'):
   child_ids={ch['id'] for ch in direct_children(o)};covered=set();entries=o.get('overviewCoverage',[])
   if not isinstance(entries,list) or not entries:errors.append(oid+'缺总览覆盖映射');continue
   for e in entries:
    if e.get('figureId') not in o.get('figures',[]):errors.append(oid+'总览图未在本对象实际使用')
    ids(e,'childIds',oid+'.overviewCoverage',True);text(e,'locatorText',oid+'.overviewCoverage')
    targets=set(e.get('childIds',[]))
    if not targets<=child_ids:errors.append(oid+'总览覆盖含非直接子项')
    covered|=targets
   if covered!=child_ids:errors.append(oid+'总览图未覆盖全部直接子项：'+str(sorted(child_ids-covered)))
 if fids-used:errors.append('定义但未使用的图片：'+str(sorted(fids-used)))
 all_ids={o['id'] for o in all_owners}
 shared_candidates={o['id']:o for o in all_owners if 'pages' not in o and '_productChildren' not in o}
 for mid,m in shared_candidates.items():
  if 'sharedDefinition' in m:
   definition=m['sharedDefinition'];ids(definition,'appliesTo',mid+'.sharedDefinition',True)
   if not set(definition.get('appliesTo',[]))<=all_ids:errors.append(mid+'共用适用对象不存在')
 graph={mid:set() for mid in shared_candidates}
 for owner,ref in all_refs:
  target=shared_candidates.get(ref.get('targetId'))
  if target is None:errors.append(ref['id']+'共用目标不存在');continue
  if not isinstance(target.get('sharedDefinition'),dict):errors.append(ref['id']+'目标不是共用定义');continue
  if owner['id'] not in target['sharedDefinition'].get('appliesTo',[]):errors.append(ref['id']+'不在目标适用范围')
  if not set(ref.get('scopeIds',[]))<=set(target.get('scopeIds',[])):errors.append(ref['id']+'范围超出共用定义')
  if owner['id'] in graph:graph[owner['id']].add(target['id'])
 def cycle(mid,path):
  if mid in path:errors.append('循环共用引用：'+mid);return
  for nxt in graph.get(mid,()):cycle(nxt,path|{mid})
 for mid in graph:cycle(mid,set())
 if errors:raise ValueError('模型合同不成立：\n- '+'\n- '.join(errors))

def paragraph_text(p):return ''.join('\n' if e.tag==f'{{{W}}}br' else e.text or '' for e in p.iter() if e.tag in (f'{{{W}}}t',f'{{{W}}}br'))
def nearest(e,local):
 while e is not None:
  if e.tag==f'{{{W}}}{local}':return e
  e=e.getparent()
 return None
def native_num(p):
 n=p.xpath('./w:pPr/w:numPr',namespaces=NS)
 if len(n)!=1:return None
 i=n[0].xpath('./w:numId/@w:val',namespaces=NS);l=n[0].xpath('./w:ilvl/@w:val',namespaces=NS)
 return (str(i[0]),int(l[0])) if len(i)==len(l)==1 else None

def audit(model,docx_path,model_base,ledger_path=None,reference_path=None,model_path=None):
 validate_model(model);errors=[];checks=Counter()
 for figure in model.get('figures',[]):validate_window_capture(figure,model_base)
 def check(ok,code,detail,**context):
  checks[code]+=1
  if not ok:errors.append({'code':code,'detail':detail,**context})
 with ZipFile(docx_path) as z:
  root=__import__("docx_logical_rows").canonicalize(ET.fromstring(z.read('word/document.xml')));numbering=ET.fromstring(z.read('word/numbering.xml'));relationships={e.get('Id'):e for e in ET.fromstring(z.read('word/_rels/document.xml.rels'))}
  bms={};ends={e.get(f'{{{W}}}id'):e for e in root.xpath('//w:bookmarkEnd',namespaces=NS)}
  for e in root.xpath('//w:bookmarkStart',namespaces=NS):bms.setdefault(e.get(f'{{{W}}}name'),[]).append(e)
  ps=root.xpath('//w:p',namespaces=NS);order={id(p):i for i,p in enumerate(ps)};expected_bms=set();bound_ps=set();anchors=[];row_order=[];modules_checked=[];ovs=[];rules=[];images=[];expected_module_bms=[];expected_ov_bms=[]
  def span(name):
   starts=bms.get(name,[])
   if len(starts)!=1:return []
   st=starts[0];en=ends.get(st.get(f'{{{W}}}id'))
   if en is None or en.getparent()!=st.getparent():return []
   siblings=list(st.getparent());return siblings[siblings.index(st)+1:siblings.index(en)]
  def region_text(name):return ''.join(paragraph_text(e) for e in span(name))
  def locate(kind,identifier,expected=None):
   name=bookmark_name(kind,identifier);expected_bms.add(name);starts=bms.get(name,[]);check(len(starts)==1,'bookmark_exactly_once','实际书签须唯一',id=identifier)
   if len(starts)!=1:return None
   p=nearest(starts[0],'p');check(p is not None,'bookmark_in_paragraph','书签须属于普通段落',id=identifier)
   nodes=span(name);check(bool(nodes),'bookmark_range_valid','书签范围须在同段落且非空',id=identifier)
   actual=region_text(name)
   if expected is not None:check(actual==expected,'exact_text','书签范围实际文字与模型不一致',id=identifier,expected=expected,actual=actual)
   if p is not None:bound_ps.add(id(p));anchors.append({'bookmark':name,'kind':kind,'id':identifier,'text':actual,'wordOrder':order[id(p)]})
   return p
  locate('doc','document',model['title'])
  nums={e.get(f'{{{W}}}numId'):e.find('w:abstractNumId',NS).get(f'{{{W}}}val') for e in numbering.findall('w:num',NS)}
  absnums={e.get(f'{{{W}}}abstractNumId'):e for e in numbering.findall('w:abstractNum',NS)}
  def num(p,level,identifier,bullet=True):
   if p is None:return
   n=native_num(p);check(n is not None,'native_numbering','必须使用原生列表/编号',id=identifier)
   if n is None:return
   check(n[1]==level,'native_level','原生级别不符',id=identifier,actual=n[1],expected=level)
   a=absnums.get(nums.get(n[0]));fmt=[] if a is None else a.xpath(f"./w:lvl[@w:ilvl='{n[1]}']/w:numFmt/@w:val",namespaces=NS)
   check(fmt==(['bullet'] if bullet else ['decimal']),'numbering_format','编号格式不符',id=identifier)
  def row_for(p,o):
   if p is None:return None
   tr=nearest(p,'tr');check(tr is not None,'content_in_table','内容须在外表内',id=o['id'])
   if tr is None:return None
   kept=bool(tr.xpath('./w:trPr/w:cantSplit[not(@w:val="0")]',namespaces=NS))
   check(kept==bool(o.get('keepTogether',False)),'row_keep_policy','行的整页保留与模型不符',id=o['id'])
   cs=tr.findall('w:tc',NS);check(len(cs)==3,'three_column_row','逻辑行须三列',id=o['id']);row_order.append(tr)
   if len(cs)==3:
    check(nearest(p,'tc')==cs[0],'label_first_column','左栏位置错误',id=o['id'])
    if o.get('bodyMode')!='rules_only':
     sp=locate('summary',o['id'],o['summary'].strip());check(sp is not None and nearest(sp,'tc')==cs[2],'summary_in_right_column','摘要位置错误',id=o['id'])
     if sp is not None:check(not mixed_composition_summary(model,o,paragraph_text(sp)),'summary_separates_pages','总述将可进入页面混入组成',id=o['id'])
   return tr
  def comp(o,tr):
   if not has_composition(model,o):
    out=[]
    if o.get('sharedRefs'):
     rp=locate('sharedrefsintro',o['id'],'共用规则引用');num(rp,0,o['id']+':sharedrefsintro')
     if rp is not None:out.append(rp)
     check(rp is not None and nearest(rp,'tr')==tr,'shared_reference_same_owner_row','共用引用标题须留在所属模块同一行',id=o['id'])
    for ch in o.get('sharedRefs',[]):
     cp=locate('child',o['id']+'__'+ch['id'],composition_text(ch,model,o.get('compositionMode')));num(cp,1,ch['id'])
     if cp is not None:out.append(cp)
     check(cp is not None and nearest(cp,'tr')==tr,'shared_reference_same_owner_row','共用引用须留在所属模块同一行',id=ch['id'])
    return out
   oid=o['id'];out=[]
   for gi,group in enumerate(composition_sections(model,o)):
    ak,aid=composition_anchor(o,group,gi)
    p=locate(ak,aid,group['text']);num(p,0,aid+':comp')
    if p is not None:out.append(p)
    check(p is not None and nearest(p,'tr')==tr,'typed_composition_heading','分类标题须在所属行',id=aid)
    for ch in group['children']:
     cp=locate('child',oid+'__'+ch['id'],composition_text(ch,model,o.get('compositionMode')));num(cp,1,ch['id'])
     if cp is not None:out.append(cp)
     check(cp is not None and nearest(cp,'tr')==tr,'composition_same_owner_row','组成项不在自身行',id=ch['id'])
   ovs.append({'id':oid,'childIds':[c['id'] for c in direct_children(o)],'coverage':o['overviewCoverage']})
   return out
  def figs(o,tr,kind):
   if tr is None or len(tr.findall('w:tc',NS))!=3:return
   cell=tr.findall('w:tc',NS)[1];drawings=cell.xpath('./w:p//wp:inline',namespaces=NS);fids=o.get('figures',[])
   check(len(drawings)==len(fids),'figure_count','图片数不符',id=o['id']);by_group={};fm=figure_map(model)
   for idx,fid in enumerate(fids):
    f=fm[fid];iid=o['id']+'__'+fid;ip=locate('img',iid,'');cp=locate('fig',iid,f"图 {fid} {f['caption']}")
    ins=[v for e in span(bookmark_name('img',iid)) for v in e.xpath('.//wp:inline',namespaces=NS)]
    check(len(ins)==1,'image_anchor_unique','图像书签范围须只有1张行内图',id=iid)
    if len(ins)!=1 or ip is None or cp is None:continue
    inline=ins[0];check(ip.getparent()==cell and cp.getparent()==cell,'flat_image_paragraph','图与图注须为外表单元格直接普通段落',id=iid)
    check(idx<len(drawings) and inline==drawings[idx],'figure_order','实际图片次序不符',id=iid)
    check(ip==cp,'same_local_figure_paragraph','图片和图注须在同一普通段落内有限绑定',id=iid)
    check(bool(ip.xpath('./w:pPr/w:keepLines',namespaces=NS)) and not ip.xpath('./w:pPr/w:keepNext[not(@w:val="0")]',namespaces=NS),'group_image_caption_keep','只有限保留当前普通段落图组，不串连后续组',id=iid)
    by_group.setdefault(id(cp),{'p':cp,'captions':[]})['captions'].append(f"图 {fid} {f['caption']}")
    blips=inline.xpath('.//a:blip/@r:embed',namespaces=NS);check(len(blips)==1 and blips[0] in relationships,'image_relationship','图片关系缺失',id=iid)
    if len(blips)!=1 or blips[0] not in relationships:continue
    target=posixpath.normpath(posixpath.join('word',relationships[blips[0]].get('Target','')));check(target in z.namelist(),'image_media_exists','图片媒体缺失',id=iid)
    if target not in z.namelist():continue
    source=resolve_path(f['path'],model_base);actual=hashlib.sha256(z.read(target)).hexdigest();check(source.is_file(),'source_image_exists','来源图缺失',id=iid)
    if source.is_file():check(actual==hashlib.sha256(source.read_bytes()).hexdigest(),'image_bytes_match','Word图片与真实来源不符',id=iid)
    ex=inline.find('wp:extent',NS);cx=int(ex.get('cx')) if ex is not None else 0;cy=int(ex.get('cy')) if ex is not None else 0
    from PIL import Image
    if source.is_file():
     with Image.open(source) as im:pw,ph=im.size
     vw,vh,crop_attrs=crop_geometry(f,pw,ph)
     check(cx>0 and cy>0 and abs(cx*vh-cy*vw)<=max(vw,vh)*2,'image_natural_ratio','图片或裁剪视口比例被改变',id=iid)
     crop_nodes=inline.xpath('.//a:srcRect',namespaces=NS)
     if crop_attrs is None:check(not crop_nodes,'unexpected_word_crop','完整图不能暗中裁剪',id=iid)
     else:
      check(len(crop_nodes)==1 and {k:int(crop_nodes[0].get(k,'0')) for k in crop_attrs}==crop_attrs,'word_crop_matches_pixels','Word裁剪范围与原图像素声明不符',id=iid)
      check(bool(inline.xpath('.//a:stretch/a:fillRect',namespaces=NS)),'word_crop_stretch','原生裁剪须按视口完整填充',id=iid)
      raw=resolve_path(f.get('rawPath',f['path']),model_base)
      check(raw.is_file() and hashlib.sha256(raw.read_bytes()).hexdigest()==actual,'crop_keeps_original_bytes','原生裁剪须嵌入完整原图字节',id=iid)
     min_dpi=float(f.get('minRasterDpi',96))
     check(min_dpi>0 and cx<=vw*914400/min_dpi+2 and cy<=vh*914400/min_dpi+2,'image_pixel_display_limit','小图显示尺寸超出声明的原像素密度限制',id=iid)
    images.append({'instanceId':iid,'figureId':fid,'ownerId':o['id'],'kind':kind,'captionText':f"图 {fid} {f['caption']}",'relationshipId':blips[0],'mediaPart':target,'mediaSha256':actual,'sourcePath':str(source),'cropPx':f.get('cropPx'),'widthEmu':cx,'heightEmu':cy})
   actual_groups=[]
   for g in by_group.values():
    ids_in_group=[fid for fid in fids if len(bms.get(bookmark_name('fig',o['id']+'__'+fid),[]))==1 and nearest(bms[bookmark_name('fig',o['id']+'__'+fid)][0],'p')==g['p']]
    actual_groups.append(ids_in_group)
    spacing=o.get('figureSpacingBeforeCm',{}).get(ids_in_group[0],0) if ids_in_group else 0
    actual_spacing=g['p'].find('w:pPr/w:spacing',NS)
    actual_before=int(actual_spacing.get('{'+W+'}before','0')) if actual_spacing is not None else 0
    check(abs(actual_before-round(spacing*1440/2.54))<=1,'actual_figure_spacing','局部图组段前留白未实际写入对应段落',id=o['id'],figures=ids_in_group)
   if 'figureGroups' in o:check(actual_groups==o['figureGroups'],'explicit_figure_groups','实际图组与模型分组不符',id=o['id'])
   for g in by_group.values():
    group_width=sum(int(e.get('cx')) for e in g['p'].xpath('.//wp:extent',namespaces=NS))/360000
    count=len(g['captions']);gap=float(model.get('layout',{}).get('imageGapCm',.3))
    check(group_width+gap*max(0,count-1)<=20.099-.7+.001,'figure_group_width','图组总宽超出图片栏',id=o['id'])
    group_fids=[]
    for candidate in fids:
     starts=bms.get(bookmark_name('fig',o['id']+'__'+candidate),[])
     if len(starts)==1 and nearest(starts[0],'p')==g['p']:group_fids.append(candidate)
    mapped=[coverage_text(model,o,e) for e in o.get('overviewCoverage',[]) if e['figureId'] in group_fids]
    expected='  '*max(0,len(g['captions'])-1)+'\n'+'  ｜  '.join(g['captions'])+''.join('\n'+t for t in mapped)
    check(paragraph_text(g['p'])==expected,'caption_group_exact_sequence','图组文字有漏项、错序或额外内容',actual=paragraph_text(g['p']),expected=expected)
   for index,entry in enumerate(o.get('overviewCoverage',[])):
    mp=locate('map',coverage_identity(o,index),coverage_text(model,o,entry))
    imgstarts=bms.get(bookmark_name('img',o['id']+'__'+entry['figureId']),[])
    expected_p=nearest(imgstarts[0],'p') if len(imgstarts)==1 else None
    check(mp is not None and mp.getparent()==cell and mp==expected_p,'locator_in_image_cell','定位图例须与所属图组同一普通段落，不能脱页',id=o['id'])
  def right_exact(tr,expected,oid):
   if tr is not None and len(tr.findall('w:tc',NS))==3:
    actual=[p for p in tr.findall('w:tc',NS)[2].findall('w:p',NS) if paragraph_text(p)]
    check(actual==[p for p in expected if p is not None],'right_column_exact_sequence','右栏文字缺失、额外或错序',id=oid)
  def rule_paragraphs(owner,tr,expected):
   for g in owner.get('groups',[]):
    if owner.get('bodyMode')!='rules_only':
     gp=locate('rule',g['id'],g['title']);num(gp,0,g['id']);expected.append(gp)
    ancestry={0:g['id']}
    for item in g['items']:
     ip=locate('rule',item['itemId'],item['text']);num(ip,item['level'],item['itemId']);expected.append(ip)
     if 'label' in item and ip is not None:
      rendered=[];bold_mask=[]
      for run in ip.findall('w:r',NS):
       rt=paragraph_text(run);bn=run.find('w:rPr/w:b',NS);bold=bn is not None and bn.get(f'{{{W}}}val','1') not in ('0','false','off')
       rendered.append(rt);bold_mask.extend([bold]*len(rt))
      expected_mask=[i<len(item['label']) for i in range(len(item['text']))]
      check(''.join(rendered)==item['text'] and bold_mask==expected_mask,'inline_label_bold_prefix','只允许声明的文字标签前缀加粗，正文不应整体加粗或漏掉标签',id=item['itemId'])
     if ip is not None:
      actual=native_num(ip)
      if actual:
       check(ancestry.get(actual[1]-1)==item['parentId'],'actual_parent_hierarchy','实际原生父子关系错误',id=item['itemId']);ancestry={k:v for k,v in ancestry.items() if k<actual[1]};ancestry[actual[1]]=item['itemId']
      check(nearest(ip,'tr')==tr,'rule_same_module_row','规则属于错误模块',id=item['itemId'])
     rules.append({'id':item['itemId'],'parentId':item['parentId'],'level':item['level']})
  def overview(o,label):
   oid=o['id'];p=locate('ov',oid,owner_label_text(model,o,True));expected_ov_bms.append(bookmark_name('ov',oid));tr=row_for(p,o)
   sp=nearest(bms[bookmark_name('summary',oid)][0],'p') if len(bms.get(bookmark_name('summary',oid),[]))==1 else None
   expected=[sp]
   if 'sharedDefinition' in o:expected.append(locate('shareddef',oid,shared_definition_text(model,o)))
   expected+=comp(o,tr)
   rule_paragraphs(o,tr,expected)
   if has_composition(model,o) and o.get('compositionScope')=='interface_only' and o.get('sharedRefs'):
    from copy import copy
    standalone=copy(o);standalone['modules']=[]
    expected+=comp(standalone,tr)
   right_exact(tr,expected,oid);figs(o,tr,'overview')
  heading_lists=set()
  def verify_heading_depth(p,level,identifier):
   if model.get('schemaVersion') not in ('0.3.11','0.3.12') or p is None:return
   outline=p.xpath('./w:pPr/w:outlineLvl/@w:val',namespaces=NS)
   check(outline==[str(level)] and nearest(p,'tbl') is None,'actual_heading_outline_depth','章节必须在表外并采用实际大纲等级',id=identifier)
   actual=native_num(p)
   if actual is None:return
   heading_lists.add(actual[0])
   a=absnums.get(nums.get(actual[0]));pattern='.'.join('%'+str(n+1) for n in range(level+1))
   vals=[] if a is None else a.xpath(f"./w:lvl[@w:ilvl='{level}']/w:lvlText/@w:val",namespaces=NS)
   check(vals==[pattern],'actual_heading_decimal_pattern','标题数字编号应与大纲层级一致',id=identifier)
   if level and a is not None:
    restart=a.xpath(f"./w:lvl[@w:ilvl='{level}']/w:lvlRestart/@w:val",namespaces=NS)
    check(restart==[str(level)],'actual_heading_restart','子标题编号应随上一层标题重新开始',id=identifier)
  def module(m,parent):
   if model.get('schemaVersion') in ('0.3.11','0.3.12') and m.get('outlineSection'):
    from outline_structure import section_level
    level=section_level(model,m)
    hp=locate('heading',m['id'],heading_text(model,m))
    chapter=chapter_for(model,m)
    if chapter.get('chapterType')!='shared':num(hp,level,m['id'],False)
    verify_heading_depth(hp,level,m['id'])
   mid=m['id'];p=locate('module',mid,owner_label_text(model,m,False));expected_module_bms.append(bookmark_name('module',mid));tr=row_for(p,m)
   if model.get('schemaVersion') in ('0.3.11','0.3.12') and not m.get('outlineSection') and p is not None:
    style=p.xpath('./w:pPr/w:pStyle/@w:val',namespaces=NS)
    check(native_num(p) is None and not p.xpath('./w:pPr/w:outlineLvl',namespaces=NS)
          and not any(re.fullmatch(r'Heading[1-9]',s) for s in style),
          'module_no_outline_or_chapter_list','模块编号需独立于章节编号与大纲',id=mid)
   if m.get('breakBefore') is True:
    table=tr.getparent() if tr is not None else None
    previous=table.getprevious() if table is not None else None
    check(table is not None and table.tag==f'{{{W}}}tbl' and table.getparent()==root.find('w:body',NS),'selected_break_outer_table','选择换页模块须位于新外表',id=mid)
    body_rows=[] if table is None else table.xpath('./w:tr[position()>1]',namespaces=NS)
    check(bool(body_rows) and body_rows[0]==tr,'selected_break_first_module_row','选择换页模块须为新外表首个内容行',id=mid)
    is_break=previous is not None and previous.tag==f'{{{W}}}p' and bool(previous.xpath('./w:pPr/w:pageBreakBefore[not(@w:val="0") and not(@w:val="false") and not(@w:val="off")]',namespaces=NS))
    if m.get('outlineSection'):
     is_break=is_break and previous is hp and bool(previous.xpath('./w:pPr/w:keepNext[not(@w:val="0")]',namespaces=NS))
    else:is_break=is_break and not paragraph_text(previous)
    check(is_break,'selected_break_before_new_table','真实子页在标题前分页且标题紧邻表格；无标题模块在空段前分页',id=mid)
   sp=nearest(bms[bookmark_name('summary',mid)][0],'p') if len(bms.get(bookmark_name('summary',mid),[]))==1 else None
   expected=[] if m.get('bodyMode')=='rules_only' else [sp]
   if 'sharedDefinition' in m:expected.append(locate('shareddef',mid,shared_definition_text(model,m)))
   composition_paragraphs=comp(m,tr)
   if has_composition(model,m):expected+=composition_paragraphs
   rule_paragraphs(m,tr,expected)
   if not has_composition(model,m):expected+=composition_paragraphs
   elif m.get('compositionScope')=='interface_only' and m.get('sharedRefs'):
    from copy import copy
    standalone=copy(m);standalone['modules']=[]
    expected+=comp(standalone,tr)
   right_exact(tr,expected,mid);figs(m,tr,'module');modules_checked.append({'id':mid,'parentId':parent['id'],'title':title(m)})
   if model.get('schemaVersion') not in ('0.3.11','0.3.12'):
    for child in m.get('modules',[]):module(child,m)
   expandable=({g['id'] for g in m.get('groups',[])} if m.get('bodyMode')!='rules_only' else set())|{c['id'] for c in m.get('modules',[])}
   declared=[child['id'] for child in direct_children(m) if child['id'] in expandable]
   if model.get('schemaVersion') in ('0.3.11','0.3.12'):
    section_ids={c['id'] for c in m.get('modules',[]) if c.get('outlineSection')}
    declared=sorted(declared,key=lambda cid: cid in section_ids)
   actual=[]
   for child in direct_children(m):
    if child['id'] not in expandable:continue
    kind='rule' if child['id'] in {g['id'] for g in m.get('groups',[])} else 'module'
    starts=bms.get(bookmark_name(kind,child['id']),[])
    p=nearest(starts[0],'p') if len(starts)==1 else None
    if p is not None:actual.append((order[id(p)],child['id']))
   check([cid for _,cid in sorted(actual)]==declared,'composition_expansion_order','直接组成的功能组/子模块顺序与实际Word展开不一致',id=mid,declared=declared,actual=[cid for _,cid in sorted(actual)])
  def section_modules(owner):
   from outline_structure import rendered_children
   modules, sections = rendered_children(owner)
   for node,parent in modules:module(node,parent)
   for node,parent in sections:
    module(node,parent)
    section_modules(node)
  if model.get('interfaceOverview') is not None:
   overview(model['interfaceOverview'],'工作台界面')
  if product_overview(model) is not None:
   overview(product_overview(model),'产品总览')
  for c in model['chapters']:
   shared=c.get('chapterType')=='shared'
   hp=locate('heading',c['id'],heading_text(model,c))
   if shared:
    check(hp is not None and native_num(hp) is None,'appendix_not_product_numbering','共用附录不得使用产品章编号',id=c['id'])
   else:num(hp,0,c['id'],False)
   verify_heading_depth(hp,0,c['id'])
   overview(c,'章节总览')
   for p in c['pages']:
    hp=locate('heading',p['id'],heading_text(model,p))
    if shared:check(hp is not None and native_num(hp) is None,'appendix_page_numbering','附录子页不得使用产品页编号',id=p['id'])
    else:num(hp,1,p['id'],False)
    verify_heading_depth(hp,1,p['id'])
    if p.get('breakBefore'):
     check(hp is not None and bool(hp.xpath('./w:pPr/w:pageBreakBefore[not(@w:val="0") and not(@w:val="false") and not(@w:val="off")]',namespaces=NS)) and bool(hp.xpath('./w:pPr/w:keepNext[not(@w:val="0")]',namespaces=NS)), 'selected_page_heading_break', '页面须在标题前分页且标题与表格相邻', id=p['id'])
    overview(p,'页面总览')
    if model.get('schemaVersion') in ('0.3.11','0.3.12'):section_modules(p)
    else:
     for m in p.get('modules',[]):module(m,p)
  if model.get('schemaVersion') in ('0.3.11','0.3.12') and product_chapters(model):
   check(len(heading_lists)==1,'actual_single_product_outline_list','所有产品章节应共用同一多级编号实例')
  if model.get('pendingQuestions'):
   hp=locate('appendix','pendingQuestions',pending_heading(model))
   check(hp is not None and native_num(hp) is None,'pending_appendix_numbering','待确认问题须为独立附录')
   intro=locate('pendingintro','pendingQuestions',PENDING_INTRO)
   pending_paragraphs=[hp,intro]
   for question in model['pendingQuestions']:
    pending_paragraphs.append(locate('question',question['id'],pending_question_text(question)))
    pending_paragraphs.append(locate('questionmodules',question['id'],pending_module_text(model,question)))
   if model.get('confirmationLink'):
    link=model['confirmationLink'];p=locate('confirmation','confirmationLink',link['label'])
    pending_paragraphs.append(p)
    links=[] if p is None else p.findall('w:hyperlink',NS)
    rid=links[0].get(f'{{{R}}}id') if len(links)==1 else None
    relationship=relationships.get(rid)
    expected=resolve_path(link['path'],model_base).as_uri()
    check(relationship is not None and relationship.get('Target')==expected and relationship.get('TargetMode')=='External','confirmation_hyperlink','确认页超链接目标不符')
   for p in pending_paragraphs[:-1]:
    check(p is not None and bool(p.xpath('./w:pPr/w:keepNext[not(@w:val="0")]',namespaces=NS)),'pending_questions_same_page_policy','待确认问题须连续保留')
  actual_mods=[e.get(f'{{{W}}}name') for e in root.xpath('//w:bookmarkStart',namespaces=NS) if e.get(f'{{{W}}}name','').startswith('prd_module_')]
  actual_ovs=[e.get(f'{{{W}}}name') for e in root.xpath('//w:bookmarkStart',namespaces=NS) if e.get(f'{{{W}}}name','').startswith('prd_ov_')]
  check(actual_mods==expected_module_bms,'all_actual_module_rows_exact','模块实物行缺失、重排或额外')
  check(actual_ovs==expected_ov_bms,'all_actual_overviews_exact','总览实物行缺失、重排或额外')
  check({x for x in bms if x.startswith('prd_')}==expected_bms,'no_unknown_contract_bookmarks','存在未声明PRD书签')
  check(len(root.xpath('//wp:inline',namespaces=NS))==len(images),'no_unledgered_images','有未登记图片')
  nested=[];floating=[]
  for part in z.namelist():
   if re.fullmatch(r'word/(document|header[0-9]+|footer[0-9]+|footnotes|endnotes)\.xml',part):
    part_root=root if part=='word/document.xml' else ET.fromstring(z.read(part))
    nested += [(part,e) for e in part_root.xpath('//w:tc//w:tbl',namespaces=NS)]
    floating += [(part,e) for e in part_root.xpath('//wp:anchor|//w:txbxContent',namespaces=NS)]
  check(not nested,'no_nested_tables','全文不允许表中表',nestedTableCount=len(nested))
  check(not floating,'no_floating_layout','不允许浮动图或文本框')
  for table in root.xpath('/w:document/w:body/w:tbl',namespaces=NS):
   widths=[int(v) for v in table.xpath('./w:tblGrid/w:gridCol/@w:w',namespaces=NS)];target=[round(v/2.54*1440) for v in (5.366,20.099,12.735)]
   check(len(widths)==3 and all(abs(a-b)<=2 for a,b in zip(widths,target)),'column_widths','外表列宽错误')
   marked=table.xpath('./w:tr[w:trPr/w:tblHeader]',namespaces=NS)
   headers=table.findall('w:tr',NS)[:1]
   repeat=model.get('layout',{}).get('repeatTableHeader',True)
   check(bool(headers) and ((len(marked)==1 and marked[0]==headers[0]) if repeat else not marked),'table_header_first','每表保留首行三列表头；重复表头须符合已声明的渲染兼容策略')
   for tr in headers:
    labels=[''.join(paragraph_text(p) for p in tc.findall('w:p',NS)) for tc in tr.findall('w:tc',NS)]
    check(labels==['模块','示意图','需求详情'],'table_header_labels','三列表头错误');bound_ps.update(id(p) for p in tr.xpath('.//w:p',namespaces=NS))
  actual_rows=root.xpath('/w:document/w:body/w:tbl/w:tr[position()>1]',namespaces=NS)
  check(actual_rows==row_order,'all_logical_rows_exact','外表实际逻辑行存在缺失、重排或额外')
  for p in ps:
   if paragraph_text(p):check(id(p) in bound_ps,'no_unbound_visible_text','有未绑定正文',actual=paragraph_text(p))
  sizes=root.xpath('//w:sectPr/w:pgSz',namespaces=NS)
  check(bool(sizes) and all(abs(int(e.get(f'{{{W}}}w'))-round(42/2.54*1440))<=2 and abs(int(e.get(f'{{{W}}}h'))-round(29.7/2.54*1440))<=2 for e in sizes),'a3_landscape','当前模板须A3横向')
  if reference_path is not None:
   with ZipFile(reference_path) as ref:rnum=ET.fromstring(ref.read('word/numbering.xml'))
   for e in rnum:
    attr='abstractNumId' if e.tag==f'{{{W}}}abstractNum' else 'numId';i=e.get(f'{{{W}}}{attr}');matches=[n for n in numbering if n.tag==e.tag and n.get(f'{{{W}}}{attr}')==i]
    check(len(matches)==1 and ET.tostring(matches[0],method='c14n',exclusive=True)==ET.tostring(e,method='c14n',exclusive=True),'reference_numbering_unchanged','参考编号定义未原样保留',id=i)
  if ledger_path is not None:
   ledger=json.loads(Path(ledger_path).read_text());keys=('instanceId','relationshipId','mediaPart','mediaSha256','captionText','cropPx')
   check([tuple(p.get(k) for k in keys) for p in ledger.get('placements',[])]==[tuple(p.get(k) for k in keys) for p in images],'ledger_matches_actual_word','图片账本与实际Word不符')
   la={a['bookmark']:a for a in ledger.get('wordAnchors',[])};aa={a['bookmark']:a for a in anchors};check(set(la)==set(aa),'anchor_ledger_identity','书签账本与Word不符')
   for n,a in aa.items():
    d=la.get(n)
    if d is not None:check(d.get('text')==a['text'],'anchor_ledger_text','书签区域正文不符',bookmark=n);a['scopeIds']=d.get('scopeIds',[]);a['sourceIds']=d.get('sourceIds',[])
 navigation_report=None
 if model.get('schemaVersion') in ('0.3.1','0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
  if model_path is None and ledger_path is not None:
   model_path=json.loads(Path(ledger_path).read_text()).get('model')
  if model_path is None:
   check(False,'navigation_model_path','导航实物审核需要原模型路径')
  else:
   from navigation_structure_audit import run as navigation_audit
   navigation_report=navigation_audit(resolve_path(model['coverageInventory'],model_base),Path(model_path),Path(docx_path))
   check(not navigation_report.get('errors'),'navigation_structure','导航归属实物审核失败',errors=navigation_report.get('errors',[]))
 editorial_report=None
 if model.get('schemaVersion') in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
  if model_path is None:check(False,'editorial_model_path','分行及正文审核需要原模型路径')
  else:
   from presentation_editorial_audit import run as editorial_audit
   editorial_report=editorial_audit(resolve_path(model['coverageInventory'],model_base),Path(model_path),Path(docx_path))
   check(not editorial_report.get('errors'),'presentation_editorial_structure','独立分行及正文审核失败',errors=editorial_report.get('errors',[]))
 return {'presentationEditorialReport':editorial_report,'navigationReport':navigation_report,'schemaVersion':model.get('schemaVersion','0.2.8'),'generatedAt':now(),'status':'passed' if not errors else 'failed','docx':str(Path(docx_path).resolve()),'modelTitle':model['title'],'summary':{'checks':sum(checks.values()),'errors':len(errors),'chapters':len(model['chapters']),'overviews':len(ovs),'modules':len(modules_checked),'rules':len(rules),'imageInstances':len(images),'nestedTables':len(nested)},'checksByType':dict(checks),'errors':errors,'actualOverviews':ovs,'actualModules':modules_checked,'actualRules':rules,'actualImagePlacements':images,'actualWordAnchors':sorted(anchors,key=lambda a:a['wordOrder']),'notVerified':['图像内容及locatorText是否真实覆盖子项、来源语义是否支持正文','自然分页、图注是否真正同页及留白等渲染结果','钉钉实际导入及用户验收','正文语义去重与公共差异保留']}

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',type=Path,required=True);p.add_argument('--docx',type=Path,required=True);p.add_argument('--ledger',type=Path);p.add_argument('--reference-docx',type=Path);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args(argv)
 try:
  model=load_model(a.model);ref=a.reference_docx or (resolve_path(model['referenceDocx'],a.model.parent) if model.get('referenceDocx') else None);r=audit(model,a.docx,a.model.parent,a.ledger,ref,model_path=a.model);a.output_dir.mkdir(parents=True,exist_ok=True);out=output_path(a.output_dir,'Word实物结构审核','.json');out.write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({'status':r['status'],'report':str(out),**r['summary']},ensure_ascii=False));return 0 if r['status']=='passed' else 1
 except Exception as e:print(json.dumps({'status':'error','error':str(e)},ensure_ascii=False));return 2
if __name__=='__main__':raise SystemExit(main())
