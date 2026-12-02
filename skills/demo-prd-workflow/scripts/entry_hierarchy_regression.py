"""Reject promotion of drill-down pages in an unrelated asset workflow."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from entry_hierarchy_audit import audit, validate_delivery_names


def run():
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/'prototype.js'
        p.write_text('Asset library; Open catalog; Open asset; Open shared asset collection')
        data=p.read_bytes()
        proof=dict(path=str(p),sha256=sha256(data).hexdigest(),contains='Open')
        plan=dict(roots=[dict(rootId='R',entries=[dict(key=k,source=proof) for k in ('CAT','DIRECT')])],
                  protectedChildren=[dict(key='DETAIL',parentKey='CAT',displayId='M1.1.2',source=proof),
                                     dict(key='EDIT',parentKey='DETAIL',source=proof)])
        edit=dict(id='M1.1.2.1',interfaceKey='EDIT')
        detail=dict(id='M1.1.2',interfaceKey='DETAIL',modules=[edit])
        catalog=dict(id='P_CAT',interfaceKey='CAT',modules=[detail])
        direct=dict(id='P_DIRECT',interfaceKey='DIRECT')
        model=dict(chapters=[dict(id='C1',chapterType='product',navigationRootId='R',pages=[catalog,direct])])
        inventory=dict(entryHierarchy=plan)
        assert not audit(inventory,model)
        passed=['导航入口和详情层级按核定关系通过']
        changed=deepcopy(model)
        pages=changed['chapters'][0]['pages']
        pages.append(pages[0]['modules'].pop())
        codes={e['code'] for e in audit(inventory,changed)}
        assert 'only_confirmed_navigation_targets_are_page_sections' in codes
        passed.append('由列表打开的详情升成并列章节时拒绝')
        changed=deepcopy(model)
        changed['chapters'][0]['pages'][0]['modules'][0]['id']='M1.1.3'
        assert any(e['code']=='approved_local_number_preserved' for e in audit(inventory,changed))
        passed.append('用户已认可的详情编号变更时拒绝')
        changed=deepcopy(model)
        cat=changed['chapters'][0]['pages'][0]
        cat['modules'].append(cat['modules'][0]['modules'].pop())
        assert any(e['code']=='entry_subview_or_dialog_under_triggering_parent' for e in audit(inventory,changed))
        passed.append('弹窗被提到详情同级时拒绝')
        shared=deepcopy(model); shared_inventory=deepcopy(inventory)
        shared['chapters'].append(dict(id='COMMON',chapterType='shared',pages=[dict(id='RESOURCE',interfaceKey='RESOURCE',modules=[dict(id='TOOLS',interfaceKey='TOOLS',modules=[dict(id='CONFIRM',interfaceKey='CONFIRM')])])]))
        shared_inventory['entryHierarchy']['protectedChildren'].append(dict(key='CONFIRM',parentKey='TOOLS',source=proof))
        assert not audit(shared_inventory,shared)
        passed.append('共用工作区内的真实直接父子关系通过')
        shared['chapters'][-1]['pages'][0]['modules'].append(shared['chapters'][-1]['pages'][0]['modules'][0]['modules'].pop())
        assert any(e['code']=='entry_subview_or_dialog_under_triggering_parent' for e in audit(shared_inventory,shared))
        passed.append('共用工作区弹窗被提到工具栏同级仍拒绝')
        series=dict(version='v5',series={'word':dict(stem='资料需求初稿',extension='.docx'),
                   'confirm':dict(stem='资料需求确认页',extension='.html')})
        assert validate_delivery_names(series,{'word':'资料需求初稿_v5_261117_1330.docx','confirm':'资料需求确认页_v5_261117_1331.html'})
        try:
            validate_delivery_names(series,{'word':'资料需求初稿_带补丁_v5_261117_1330.docx','confirm':'资料需求确认页_v5_261117_1331.html'})
        except ValueError:
            passed.append('稳定主文件名拒绝临时描述和命名漂移')
        else:
            raise AssertionError('invalid release filename accepted')
    return dict(passed=len(passed),cases=passed)


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False))
