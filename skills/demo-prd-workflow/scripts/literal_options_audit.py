"""Verify literal option arrays independently from authored descriptions."""
from pathlib import Path
from hashlib import sha256
import re
from docx_structure_contract_audit import owners,bookmark_name,NS,W,paragraph_text
from zipfile import ZipFile
from lxml import etree as ET

def audit(inventory,model,docx_path=None):
 errors=[];items={i['itemId']:(o,i) for o in owners(model) for g in o.get('groups',[]) for i in g.get('items',[])}
 actual={}
 if docx_path:
  with ZipFile(docx_path) as z:tree=ET.fromstring(z.read('word/document.xml'))
  for a in tree.xpath('//w:bookmarkStart',namespaces=NS):actual[a.get('{'+W+'}name')]=paragraph_text(a.getparent())
 bindings={x['domainId']:x for x in model.get('literalOptionBindings',[])}
 for domain in inventory.get('literalOptionDomains',[]):
  ident=domain['id'];source=domain.get('source',{});values=domain.get('values',[])
  try:
   raw=Path(source['path']).read_bytes();fragment=source['contains']
   found=re.findall(r"['\"]([^'\"]+)['\"]",fragment)
   good=sha256(raw).hexdigest()==source['sha256'] and fragment in raw.decode('utf-8') and found==values and bool(values)
  except (OSError,KeyError,TypeError):good=False
  if not good:errors.append(dict(code='literal_option_source_array_mismatch',id=ident))
  b=bindings.get(ident,{});texts=[]
  for iid in b.get('itemIds',[]):
   owner,item=items.get(iid,({},{}))
   if owner.get('id')!=b.get('ownerId'):errors.append(dict(code='literal_option_local_owner',id=ident,itemId=iid))
   texts.append(actual.get(bookmark_name('rule',iid),'') if docx_path else item.get('text',''))
  if not texts or not all(any(value in text for text in texts) for value in values):errors.append(dict(code='literal_option_values_missing_in_word',id=ident))
 return errors
