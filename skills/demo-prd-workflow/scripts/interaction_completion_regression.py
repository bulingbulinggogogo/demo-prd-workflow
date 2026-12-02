"""Generic order-management regression; no project-specific selector or label."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from hashlib import sha256
from docx import Document
from PIL import Image
from interaction_completion_audit import audit
from feedback_source_audit import discover
with TemporaryDirectory() as temp:
 p=Path(temp);src=p/'orders.js';src.write_text("function error(t){}\nconsole.error('network');\nif (!name) error('填写收件人');\nwindow.confirm('放弃订单？');")
 hits=discover(p,['orders.js'],{'error':'toast'});assert len(hits)==2,hits
 doc=Document();doc.add_paragraph('收件人：保存后更新修改时间。订单已保存');doc.save(p/'orders.docx')
 Image.new('RGB',(20,20),'white').save(p/'shot.png')
 proof={'path':str(src),'sha256':sha256(src.read_bytes()).hexdigest(),'locator':'submit'}
 data={'controls':[{'id':'save','parent':'order','label':'保存','activation':'填写收件人后点击','outcome':'更新修改时间','source':proof}], 'states':[{'id':'saved','control':'save','status':'verified','wordTerms':['保存后更新修改时间','订单已保存'],'visibleText':'订单已保存','capture':{'path':str(p/'shot.png'),'sha256':sha256((p/'shot.png').read_bytes()).hexdigest(),'rawReviewed':True,'figureId':'F1'}}], 'sourceRules':[{'id':'required','status':'verified','source':proof,'wordTerms':['收件人']}]}
 assert audit(data,p/'orders.docx')['status']=='passed'
 for label,change in [('missing caption',lambda x:x['states'][0]['capture'].pop('figureId')),('changed image',lambda x:x['states'][0]['capture'].update(sha256='0'*64)),('missing Word rule',lambda x:x['sourceRules'][0].update(wordTerms=['不存在规则'])),('orphan state',lambda x:x['states'][0].update(control='unknown')),('unknown outcome',lambda x:x['controls'][0].pop('outcome')),('unreviewed image',lambda x:x['states'][0]['capture'].update(rawReviewed=False))]:
  copy=deepcopy(data);change(copy);assert audit(copy,p/'orders.docx')['status']=='failed',label
 copy=deepcopy(data);copy['states'][0].update(status='blocked',reason='依赖外部付款回调');assert audit(copy,p/'orders.docx')['status']=='needs_verification'
 for key in ('controls','states','sourceRules'):
  copy=deepcopy(data);copy[key]=[];assert audit(copy,p/'orders.docx')['status']=='failed',key
  copy=deepcopy(data);copy[key].append(deepcopy(copy[key][0]));assert audit(copy,p/'orders.docx')['status']=='failed',key
 print('PASS: 15 generic order-state and feedback checks')
 from docx.oxml import OxmlElement
 from docx.oxml.ns import qn
 table=doc.add_table(rows=1,cols=1);paragraph=table.cell(0,0).paragraphs[0];paragraph.add_run('订单号')
 mark=OxmlElement('w:bookmarkStart');mark.set(qn('w:name'),'order_row');mark.set(qn('w:id'),'15');paragraph._p.insert(0,mark)
 doc.save(p/'orders.docx')
 copy=deepcopy(data);copy['sourceRules'][0]['wordAnchor']='order_row'
 assert audit(copy,p/'orders.docx')['status']=='failed'
 copy['sourceRules'][0]['wordTerms']=['订单号'];assert audit(copy,p/'orders.docx')['status']=='passed'
 copy['sourceRules'][0]['wordAnchor']='missing_row';assert audit(copy,p/'orders.docx')['status']=='failed'
 print('PASS: 3 local Word owner checks')

from docx_structure_contract_audit import composition_text
for role in ('primary_navigation','context_navigation','content'):
 node={'id':'REGION','title':'订单区域','summary':'选择订单后切换明细并保留来源。','role':role}
 assert '保留来源' in composition_text(node,{'chapters':[]},'names_only')
assert composition_text({'id':'M1','title':'操作区','summary':'独立规则在下文'},{'chapters':[]},'names_only').endswith('操作区')
print('PASS: 4 global-region summary preservation checks')

from presentation_editorial_regression import fixture
from presentation_editorial_audit import run as editorial_run
import json
with TemporaryDirectory() as tmp:
 p=Path(tmp);inv,m=fixture(p)
 m['interfaceOverview']={'id':'FRONT','title':'共同入口','summary':'登录与退出统一适用','groups':[{'id':'FG','items':[{'itemId':'FI','text':'登录后进入订单列表。','sourceIds':['SRC']}]}]}
 fact=deepcopy(inv['editorialFacts'][0]);fact.update(id='EF',originalText='登录后进入订单列表。');inv['editorialFacts'].append(fact);m['editorialDispositions'].append({'factId':'EF','treatment':'rule','itemIds':['FI'],'reason':'统一入口规则'})
 ip=p/'inv.json';mp=p/'model.json';ip.write_text(json.dumps(inv));m['coverageInventory']=str(ip);m['coverageBindings']['inventorySha256']=sha256(ip.read_bytes()).hexdigest();mp.write_text(json.dumps(m))
 assert not editorial_run(ip,mp)['errors']
 m['editorialDispositions'][-1]['itemIds']=[];mp.write_text(json.dumps(m));assert 'all_body_items_editorially_covered' in {e['code'] for e in editorial_run(ip,mp)['errors']}
 print('PASS: 2 front-matter fact coverage checks')
