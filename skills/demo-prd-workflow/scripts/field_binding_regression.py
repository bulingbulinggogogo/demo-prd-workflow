"""Independent-field coverage with different UI/prose labels, including Word negatives."""
from copy import deepcopy
from lxml import etree
from release_readiness import field_binding_errors
from docx_structure_contract_audit import NS,W,bookmark_name

cases=[]
def check(name,value):
    assert value,name
    cases.append(name)
def fixture(domain):
    labels=['头像','昵称'] if domain=='profile' else ['城市','邮编']
    census={'fields':[{'id':'F'+str(i),'label':label,'sourceIds':['S'],'disposition':'included'} for i,label in enumerate(labels)]}
    rule={'itemId':'R','label':'基本资料：','text':'基本资料：显示'+labels[0]+'与'+labels[1]+'。','sourceIds':['S']}
    body={'groups':[{'items':[rule]}]}
    bindings=[{'fieldId':f['id'],'ownerId':'PAGE','sourceLabel':f['label'],'sourceIds':['S'],'ruleIds':['R'],'reviewer':'independent reviewer','semanticCoverage':'source and prose reviewed'} for f in census['fields']]
    root=etree.Element('{'+W+'}document',nsmap={'w':W});p=etree.SubElement(root,'{'+W+'}p');pr=etree.SubElement(p,'{'+W+'}pPr');etree.SubElement(pr,'{'+W+'}numPr');bm=etree.SubElement(p,'{'+W+'}bookmarkStart');bm.set('{'+W+'}name',bookmark_name('rule','R'));r=etree.SubElement(p,'{'+W+'}r');t=etree.SubElement(r,'{'+W+'}t');t.text=rule['text']
    return census,bindings,body,root
for domain in ['profile','address']:
    c,b,body,root=fixture(domain)
    check(domain+' distinct UI labels with same-cell semantic rule',not field_binding_errors('PAGE',c,b,body,root))
mutations={
 'missing source field':lambda c,b,o,r:b.pop(),
 'duplicate binding':lambda c,b,o,r:b.append(deepcopy(b[0])),
 'wrong owner':lambda c,b,o,r:b[0].update(ownerId='OTHER'),
 'invented rule':lambda c,b,o,r:b[0].update(ruleIds=['MISSING']),
 'no source intersection':lambda c,b,o,r:o['groups'][0]['items'][0].update(sourceIds=['OTHER']),
 'wrong source label':lambda c,b,o,r:b[0].update(sourceLabel='different'),
 'missing human review':lambda c,b,o,r:b[0].pop('reviewer'),
 'duplicate independent field id':lambda c,b,o,r:c['fields'][1].update(id='F0'),
 'no individual mapping':lambda c,b,o,r:b.clear(),
 'word text removed':lambda c,b,o,r:setattr(r.find('.//w:t',NS),'text','changed'),
 'word native list removed':lambda c,b,o,r:r.find('.//w:pPr',NS).remove(r.find('.//w:numPr',NS)),
 'word bookmark missing':lambda c,b,o,r:r.find('.//w:p',NS).remove(r.find('.//w:bookmarkStart',NS)),
}
for name,change in mutations.items():
    c,b,body,root=fixture('address');change(c,b,body,root)
    check(name,bool(field_binding_errors('PAGE',c,b,body,root)))
print({'status':'passed','assertions':len(cases),'cases':cases,'boundary':'Proves source-field-to-Word identity, not automatic semantic equivalence or runtime behavior.'})
