"""Actual-cell regression: fixtures are generic, never product screenshots."""
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx_logical_rows import canonicalize,paginate
from docx_structure_contract_audit import composition_sections,composition_label,mixed_composition_summary,valid_caption_state
from copy import deepcopy
from lxml import etree
import xml.etree.ElementTree as std
import json

def fixture():
 d=Document();t=d.add_table(rows=2,cols=3)
 for c,s in zip(t.rows[0].cells,['模块','示意图','需求详情']):c.text=s
 left,center,right=t.rows[1].cells;left.text='M1 预约信息';b=OxmlElement('w:bookmarkStart');b.set(qn('w:name'),'prd_module_reservation_abcd123456');b.set(qn('w:id'),'1');left.paragraphs[0]._p.append(b)
 for i in range(5):center.add_paragraph('图 F00'+str(i)+' 预约截图')
 for i in range(50):right.add_paragraph('预约字段'+str(i)+'：显示与保存结果。')
 return d._element

tests=[]
def check(name,value):assert value,name;tests.append(name)
def rejects(name,fn):
 try:fn()
 except ValueError:tests.append(name);return
 raise AssertionError(name)
a=fixture();raw=etree.tostring(a);canonicalize(a)
check('多图与长正文在同一实际行且不修改XML',etree.tostring(a)==raw and len(list(a.iter(qn('w:tr'))))==2)
x=std.fromstring(raw);before=std.tostring(x);canonicalize(x);check('两种XML解析器均原样检查',std.tostring(x)==before)
rejects('旧分页开关明确拒绝',lambda:paginate(a))
for prefix in ['prdg_','prdc_']:
 x=deepcopy(a);b=OxmlElement('w:bookmarkStart');b.set(qn('w:name'),prefix+'bad');list(x.iter(qn('w:p')))[-1].append(b)
 rejects('旧'+prefix+'标记不能归并掩盖',lambda:canonicalize(x))
x=deepcopy(a);t=next(x.iter(qn('w:tbl')));tr=deepcopy(list(t.iter(qn('w:tr')))[-1]);t.append(tr)
rejects('复制拥有者形成多行被拒绝',lambda:canonicalize(x))
x=deepcopy(a);t=next(x.iter(qn('w:tbl')));tr=deepcopy(list(t.iter(qn('w:tr')))[-1]);t.append(tr)
for b in list(tr.iter(qn('w:bookmarkStart'))):b.getparent().remove(b)
rejects('无标记续行也被拒绝',lambda:canonicalize(x))
x=deepcopy(a);c=list(x.iter(qn('w:tr')))[-1].find(qn('w:tc'));c.find(qn('w:tcPr')).append(OxmlElement('w:vMerge'))
rejects('纵向合并不能掩盖拆格',lambda:canonicalize(x))
# Names and IDs deliberately contradict semantic kind: classify actual tree roles.
owner=dict(id='ROOT',groups=[dict(id='A',title='输入字段')],modules=[dict(id='M-looking-page',title='预约详情',outlineSection=True),dict(id='1.1.1-looking-module',title='查询区')],sharedRefs=[dict(id='REF',targetId='OTHER')])
groups=composition_sections({'chapters':[]},owner)
check('页面模块功能组引用分成四个清单',{g['key'] for g in groups}=={'groups','subpages','modules','references'})
check('分类只看实体类型而非编号外观',next(g for g in groups if g['key']=='subpages')['children'][0]['id']=='M-looking-page')
check('分类保留每个直接子项且不改父树',sum(len(g['children']) for g in groups)==4 and owner['modules'][0]['id']=='M-looking-page')
rejects('混合清单不能调用单一标题生成',lambda:composition_label({'chapters':[]},owner))
check('单一模块类型仍有精确计数',composition_label({'chapters':[]},dict(id='P',modules=[dict(id='X')]))=='模块组成（1项）')
check('模块跳转单列为可进入页面', next(g for g in groups if g['key']=='subpages')['label']=='可进入页面')
page=dict(id='PAGE',outlineSection=True,modules=[dict(id='CHILD',outlineSection=True)])
check('页面真实子页单列为下级页面', composition_sections({'chapters':[]},page)[0]['label']=='下级页面')
check('分类型清单通过时仍拒绝混写摘要',mixed_composition_summary({'chapters':[]},owner,'由输入字段、查询区、预约详情组成。'))
check('可同段分别写模块和跳转目标',not mixed_composition_summary({'chapters':[]},owner,'由输入字段、查询区组成。选中预约后打开预约详情。'))
check('查看模式显示编辑入口仍使用查看态图注',
      valid_caption_state({'caption':'预约资料 · 查看态可进入编辑','captionState':'查看态可进入编辑'}))
check('文件名的编辑词不能替代核对过的图注状态',
      not valid_caption_state({'caption':'预约资料 · 编辑状态','captionState':'查看态可进入编辑'}))
print(json.dumps(dict(passed=len(tests),cases=tests),ensure_ascii=False))
