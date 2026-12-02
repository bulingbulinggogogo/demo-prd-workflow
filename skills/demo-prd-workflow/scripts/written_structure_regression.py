"""Exercise real nested rule paragraphs using a generic appointment address form."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from written_structure_audit import audit
from docx_structure_contract_audit import bookmark_name


def run():
    with TemporaryDirectory() as tmp:
        base=Path(tmp)
        src=base/'form.js'
        src.write_text('住所信息 国家 邮政编码 长度 核验结果 反馈内容')   # Independent fixture
        proof=dict(path=str(src),sha256=sha256(src.read_bytes()).hexdigest(),contains=src.read_text())
        structure=[('section','住所信息',None,1),('country','国家','section',2),
                   ('zip','邮政编码','section',2),('length','长度','zip',3),
                   ('outcome','核验结果','length',4),('message','反馈内容','outcome',5)]
        parts=[];items=[]
        for id,label,parent,level in structure:
            parts.append(dict(key=id,label=label,role='field',parentKey=parent,nameKind='ui',source=proof,itemId=id))
            items.append(dict(itemId=id,label=label+'　',text=label+'　用于当前地址的校验。',parentId=parent or 'G',level=level))
        row=dict(id='M1',title='登记地址',interfaceKey='ADDRESS',compositionScope='interface_only',
                 groups=[dict(id='G',title='规则',items=items)],modules=[dict(id='M2',title='地图确认')])
        m=dict(chapters=[dict(pages=[dict(modules=[row])])])
        i=dict(writtenStructure=dict(basis='按地址表单源码发现',surfaces=[dict(ownerKey='ADDRESS',parts=parts)],
               componentOverviews=[dict(ownerKey='ADDRESS',childTitles=['地图确认'],source=proof)]))
        passed=[]
        def docx(path, wrong_level=False):
            d=Document()
            tab=d.add_table(rows=1,cols=3)
            seq=0
            def mark(p,kind,identity):
                nonlocal seq
                seq+=1
                b=OxmlElement('w:bookmarkStart');b.set(qn('w:id'),str(seq));b.set(qn('w:name'),bookmark_name(kind,identity));p._p.insert(0,b)
                end=OxmlElement('w:bookmarkEnd');end.set(qn('w:id'),str(seq));p._p.append(end)
            mark(tab.cell(0,0).paragraphs[0],'module','M1')
            mark(tab.cell(0,2).add_paragraph('地图确认'),'child','M1__M2')
            for field in items:
                p=tab.cell(0,2).add_paragraph(field['text'])
                n=p._p.get_or_add_pPr().get_or_add_numPr()
                n.get_or_add_ilvl().val=1 if wrong_level and field['itemId']=='message' else field['level']
                n.get_or_add_numId().val=1
                mark(p,'rule',field['itemId'])
            d.save(path)
        correct=base/'current.docx'
        docx(correct)
        assert not audit(i,m,correct),audit(i,m,correct)
        passed.append('Word 同一需求格的五级树可通过')
        # Identical source-backed fields on a top-level page use its real overview row.
        page_model=deepcopy(m)
        page=deepcopy(row);page['id']='M1';page['modules']=[dict(id='M2',title='地图确认')]
        page_model['chapters'][0]['pages']=[page]
        page_doc=Document(correct)
        for mark in page_doc._element.xpath('//w:bookmarkStart'):
            if mark.get(qn('w:name'))==bookmark_name('module','M1'):
                mark.set(qn('w:name'),bookmark_name('ov','M1'))
        page_path=base/'page-fields.docx';page_doc.save(page_path)
        assert not audit(i,page_model,page_path),audit(i,page_model,page_path)
        passed.append('顶层页面字段核对实际总览行而非虚构模块锚点')
        wrong=Document(page_path);extra=wrong.add_table(rows=1,cols=3)
        moved=next(p for p in wrong._element.xpath('//w:p') if any(b.get(qn('w:name'))==bookmark_name('rule','country') for b in p.xpath('./w:bookmarkStart')))
        extra.cell(0,2)._tc.append(moved);wrong_path=base/'wrong-page-row.docx';wrong.save(wrong_path)
        assert any(e['code']=='written_structure_part_in_actual_local_row' for e in audit(i,page_model,wrong_path))
        passed.append('顶层页面字段移到错误行仍被拦截')

        def expect(label,code,modify):
            plan,model=deepcopy(i),deepcopy(m)
            p=plan['writtenStructure']['surfaces'][0]['parts']
            node=model['chapters'][0]['pages'][0]['modules'][0]
            modify(p,node)
            result=audit(plan,model)
            assert any(x['code']==code for x in result), (label,result)
            passed.append(label)
        expect('区域原名被概括成另一个名字','written_structure_exact_label',
               lambda p,n:n['groups'][0]['items'][0].update(label='基本资料'))
        expect('两个独立字段写进同一段','written_structure_distinct_rule_per_part',
               lambda p,n:p[2].update(itemId='country'))
        expect('把多级分支移到同级','written_structure_direct_parent',
               lambda p,n:n['groups'][0]['items'][5].update(parentId='G',level=1))
        expect('规则组混进业务组成','written_structure_overview_only_actual_interfaces',
               lambda p,n:n.pop('compositionScope'))
        expect('父级只剩标签没有总述','written_structure_parent_introduces_branch',
               lambda p,n:n['groups'][0]['items'][0].update(text='住所信息　'))
        expect('原名从错的来源片段取得','written_structure_ui_label_from_evidence_excerpt',
               lambda p,n:p[1]['source'].update(contains='邮政编码'))
        expect('区域字段顺序颠倒','written_structure_sibling_order',
               lambda p,n:n['groups'][0]['items'].insert(5,n['groups'][0]['items'].pop(1)))
        plan,model=deepcopy(i),deepcopy(m)
        surface=plan['writtenStructure']['surfaces'][0]
        surface['requiredInlineRegions']=[dict(id='source-address',title='住所信息')]
        assert any(e['code']=='written_structure_source_region_written_once' for e in audit(plan,model))
        passed.append('来源内部区域只登记而未写入正文时拦截')
        surface['parts'][0].update(sourceKey='source-address',role='ui_section')
        assert not audit(plan,model),audit(plan,model)
        passed.append('来源内部区域在同一格真实分点后通过')
        expect('字段仅用空泛占位文案','written_structure_placeholder_rule',
               lambda p,n:n['groups'][0]['items'][1].update(text='国家：展示或维护当前对象的国家。'))
        expect('提示文案被拆到另一条分点','written_structure_quoted_copy_kept_together',
               lambda p,n:n['groups'][0]['items'][1].update(text='国家：提示“请选择国家。'))
        expect('写作模板指令混进正文','written_structure_placeholder_rule',
               lambda p,n:n['groups'][0]['items'][1].update(text='国家：按当前对象、编辑模式及数据条件处理下列行为。'))
        bad=base/'flattened.docx'
        docx(bad,True)
        assert any(x['code']=='written_structure_native_paragraph_level' for x in audit(i,m,bad))
        passed.append('真实 Word 缩进被压平时拦截')
    return dict(passed=len(passed),cases=passed)

if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False))
