"""Neutral owner-reference and single semantic paragraph layout regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from docx import Document
from page_groups_regression import fixture
from docx_structure_contract_audit import validate_model
from build_prd_docx import Builder

checks=[]
def check(name, value):
    assert value,name
    checks.append(name)
def accepts(model):
    try: validate_model(model)
    except ValueError: return False
    return True
with TemporaryDirectory() as td:
    for service_request in (True,False):
        m=fixture(Path(td),service_request,True)
        m['pendingQuestions']=[dict(id='Q',question='当前页面的结果应如何处理？',moduleIds=['PAGE'])]
        check('service_request' if service_request else 'appointment', accepts(m))
    for owner,valid in [('DETAIL',True),('PAGE',True),('GROUP',False),('CHAPTER',False),('MISSING',False)]:
        m['pendingQuestions'][0]['moduleIds']=[owner]
        check(owner, accepts(m)==valid)
    m['pendingQuestions'][0]['moduleIds']=['PAGE','DETAIL']
    check('multiple real owners',accepts(m))
b=object.__new__(Builder);b.doc=Document();b.bullet_id=1
cell=b.doc.add_table(rows=1,cols=1).cell(0,0)
for item in [dict(text='说明：在当前界面呈现结果。',label='说明：',level=1),dict(text='完整规则段落保持同页。',level=1)]:
    p=b.rule_paragraph(cell,item)
    check('semantic paragraph keeps its lines '+str(len(checks)),p.paragraph_format.keep_together is True)
    check('does not bind unrelated next rule '+str(len(checks)),p.paragraph_format.keep_with_next is False)
with TemporaryDirectory() as td:
    for scene in ('service_request', 'appointment'):
        b=object.__new__(Builder);b.doc=Document()
        t=b.table()
        check(scene+' header keeps with first content',all(c.paragraphs[0].paragraph_format.keep_with_next is True for c in t.rows[0].cells))
        t.add_row()
        out=Path(td)/(scene+'.docx');b.doc.save(out)
        restored=Document(out).tables[0]
        check(scene+' header keep survives real OOXML',all(c.paragraphs[0].paragraph_format.keep_with_next is True for c in restored.rows[0].cells))
        restored.rows[0].cells[0].paragraphs[0].paragraph_format.keep_with_next=False
        check(scene+' broken header chain rejected',not all(c.paragraphs[0].paragraph_format.keep_with_next is True for c in restored.rows[0].cells))
print({'status':'passed' ,'assertions':len(checks),'cases':checks})
