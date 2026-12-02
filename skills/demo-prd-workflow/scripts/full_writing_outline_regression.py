"""Exercise full-scope coverage and independent outline/module numbering on a neutral Demo."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from full_writing_review import audit
from outline_structure import index, rendered_children, section_level


def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "demo.html"
        raw = b"<h1>Projects</h1><h2>Archive</h2><h3>Preview</h3><h3>Restore</h3>"
        path.write_bytes(raw)
        def node(k, title, kind, children=(), section=False):
            return dict(id=k, interfaceKey=k, title=title, interfaceKind=kind,
                        summary=f"Product rules for {title}.", modules=list(children), outlineSection=section)
        preview=node('preview','Preview','dialog')
        restore=node('restore','Restore','subpage',section=True)
        toolbar=node('toolbar','Toolbar','toolbar',[restore,preview])
        tail=node('tail','Results','table')
        page=node('projects','Projects','page',[toolbar,tail])
        other=node('archive','Archive','page',[node('status','Status','region')])
        model=dict(schemaVersion='0.3.11',chapters=[dict(id='main',pages=[page,other])])
        base=['projects','toolbar','restore','preview','tail','archive','status']
        parents=['main','projects','toolbar','toolbar','projects','main','archive']
        nodes=[page,toolbar,restore,preview,tail,other,other['modules'][0]]
        records=[]
        assert len(base) == len(parents) == len(nodes)
        for key,parent,n in zip(base,parents,nodes):
            literal=n['title'] if n['title'].encode() in raw else ''
            records.append(dict(ownerKey=key,parentKey=parent,kind=n['interfaceKind'],title=n['title'],
                    source=dict(path=str(path),sha256=sha256(raw).hexdigest(),contains=literal or '<h1>Projects</h1>'),
                    nameKind='ui' if literal else 'descriptive',visibleTitle=literal,nameReason='unnamed region',
                    fieldTreatment='no_independent_fields',fieldEvidence='No independent fields in this fixture.',
                    outlineSection=n['outlineSection']))
        inventory=dict(fullWritingReview=dict(basis='Original Demo',records=records))
        cases=[]
        def good(name, condition):
            assert condition, name
            cases.append(name)
        good('全部项目和真实父级逐一通过',not audit(inventory,model))
        sections, modules,_=index(model)
        good('章节、独立子页获得十进制结构',sections['restore'][0]==(1,1,1) and section_level(model,restore)==2)
        good('模态框和工具栏仅用独立 M 编号',modules['toolbar']=='M1' and modules['preview']=='M2' and 'restore' not in modules)
        body, nested=rendered_children(page)
        good('先放父页模块再显示实际独立子节',[x['id'] for x,_ in body]==['toolbar','preview','tail'] and nested==[(restore,toolbar)])
        options=node('options','Alternative view','subpage',section=True)
        ordered=deepcopy(page)
        ordered['modules'].insert(0,node('new','New','dialog',[options]))
        ordered['outlineOrder']=['restore','options']
        ordered_model=dict(chapters=[dict(id='main',pages=[ordered])])
        ordered_sections,ordered_modules,_=index(ordered_model)
        _, ordered_rows=rendered_children(ordered)
        good('有据顺序统一编号与实际章顺序',
            ordered_sections['restore'][0]==(1,1,1) and ordered_sections['options'][0]==(1,1,2)
            and [child['id'] for child,parent in ordered_rows]==['restore','options']
            and ordered_modules['new']=='M1'
            and ordered_rows[1][1]['id']=='new')
        invalid=deepcopy(ordered)
        invalid['outlineOrder']=['restore','restore']
        try:
            rendered_children(invalid)
        except ValueError:
            good('不完整顺序不能丢弃或重复页面',True)
        else:
            raise AssertionError('应拒绝缺页编号')
        def broken(label, mutate, error):
            i,m=deepcopy((inventory,model))
            mutate(i,m)
            good(label,error in {e["code"] for e in audit(i,m)})
        broken('漏掉非首个导航下的界面记录',lambda i,m:i['fullWritingReview']['records'].pop(),'full_writing_inventory_model_parity')
        broken('字段清单空壳被拒绝',lambda i,m:i['fullWritingReview']['records'][3].update(fieldTreatment='enumerated'),'full_writing_fields_need_list')
        broken('原名被同义概括',lambda i,m:m['chapters'][0]['pages'][0].update(title='Work'),'full_writing_owner_title')
        broken('弹窗错误升成标题被拒绝',lambda i,m:m['chapters'][0]['pages'][0]['modules'][0]['modules'][1].update(outlineSection=True),'full_writing_outline_role')
        broken('后续模块错误挂在前一节被拒绝',lambda i,m:i['fullWritingReview']['records'][4].update(parentKey='restore'),'full_writing_owner_binding')
        broken('来源文件漂移被拒绝',lambda i,m:i['fullWritingReview']['records'][0]['source'].update(sha256='wrong'),'full_writing_owner_source')
        print(json.dumps(dict(passed=len(cases),cases=cases),ensure_ascii=False))


if __name__=="__main__":
    main()
