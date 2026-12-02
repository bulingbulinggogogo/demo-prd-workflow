#!/usr/bin/env python3
import argparse,json,hashlib
from pathlib import Path
from zipfile import ZipFile
from lxml import etree

def audit(data,docx):
 errors=[];pending=[]
 for key in ('controls','states','sourceRules'):
  if not data.get(key):errors.append(key+': independent census empty')
 for key in ('controls','states','sourceRules'):
  ids=[x.get('id') for x in data.get(key,[])]
  if None in ids or len(ids)!=len(set(ids)):errors.append(key+': duplicate or missing identity')
 with ZipFile(docx) as z:
  root=__import__("docx_logical_rows").canonicalize(etree.fromstring(z.read("word/document.xml")))
  text="\n".join(root.xpath("//*[local-name()='t']/text()"))
 anchors={e.get('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}name'):e for e in root.xpath("//*[local-name()='bookmarkStart']")}
 def local_text(x):
  name=x.get('wordAnchor')
  if not name:return text
  e=anchors.get(name)
  if e is None:errors.append(x['id']+': Word owner anchor missing');return ''
  while e is not None and etree.QName(e).localname!='tr':e=e.getparent()
  if e is None:errors.append(x['id']+': Word owner row missing');return ''
  return '\n'.join(e.xpath(".//*[local-name()='t']/text()"))
 controls={x['id']:x for x in data.get('controls',[])}
 def proof(p,owner):
  f=Path(p.get('path',''))
  if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=p.get('sha256'):errors.append(owner+': source changed or missing')
  if not p.get('locator'):errors.append(owner+': source locator missing')
 for c in controls.values():
  proof(c.get('source',{}),c['id'])
  for k in ('parent','label','activation','outcome'):
   if not c.get(k):errors.append(c['id']+': missing '+k)
 for section in ('states','sourceRules'):
  for x in data.get(section,[]):
   key=x['id'];status=x.get('status')
   if section=='sourceRules':proof(x.get('source',{}),key)
   elif x.get('control') not in controls:errors.append(key+': control missing')
   if status in ('blocked','excluded'):
    if not x.get('reason'):errors.append(key+': missing reason')
    if status=='blocked':pending.append(key)
   elif status=='verified':
    written=local_text(x)
    if not x.get('wordTerms') or any(t not in written for t in x['wordTerms']):errors.append(key+': Word text missing')
    if section=='states':
     cap=x.get('capture',{});f=Path(cap.get('path',''))
     if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=cap.get('sha256'):errors.append(key+': capture missing or changed')
     if not cap.get('rawReviewed') or not cap.get('figureId') or not x.get('visibleText'):errors.append(key+': readable image review missing')
   else:errors.append(key+': unresolved')
 return {'status':'failed' if errors else 'needs_verification' if pending else 'passed','errors':errors,'pending':pending,'controls':len(controls),'states':len(data.get('states',[])),'sourceRules':len(data.get('sourceRules',[]))}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('ledger',type=Path);p.add_argument('--docx',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=audit(json.loads(a.ledger.read_text()),a.docx);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps(r,ensure_ascii=False));raise SystemExit(bool(r['errors']))
