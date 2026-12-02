"""Exercise fresh-writing checks with a generic reservation interface."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from docx_structure_contract_audit import composition_sections
from fresh_authoring_audit import audit

def run():
    with TemporaryDirectory() as directory:
        source=Path(directory)/'prototype.html'
        source.write_text('<title>预约</title><button>预约详情</button>')
        exit_panel=dict(id='CLOSE', title='取消预约', interfaceKey='CLOSE_UI')
        rows=dict(id='LIST', title='预约列表', interfaceKey='LIST_UI', modules=[exit_panel])
        draft=dict(id='NEW',title='新建预约',interfaceKey='NEW_UI',outlineSection=True)
        note=dict(id='DETAIL',title='预约详情',interfaceKey='DETAIL_UI',outlineSection=True)
        opening=dict(id='GLOBAL',title='登录',chapterType='shared',pages=[])
        main=dict(id='PAGE',title='预约工作台',interfaceKey='PAGE_UI',modules=[rows,draft,note],
                  groups=[dict(id='ENTRY_GROUP',title='进入',items=[dict(itemId='ENTER',text='点预约按钮后打开 1.1.1 新建预约。')])])
        m=dict(schemaVersion='0.3.12',interfaceOverview=dict(id='FRONT',summary='登录后进入预约工作台。'),chapters=[
              dict(id='ROOT',title='预约',chapterType='product',pages=[main]),opening])
        tree=dict(id='PAGE_UI',parts=[dict(id='LIST_UI',kind='table',parts=[
                   dict(id='CLOSE_UI',kind='dialog',triggerOwnerKey='LIST_UI')]),
                   dict(id='NEW_UI',kind='subpage'),dict(id='DETAIL_UI',kind='tab',tabScope='page')])
        v=dict(authoringMode='fresh',
               sourceBaseline=dict(path=str(source),sha256=sha256(source.read_bytes()).hexdigest()),
               interfaceStructure=dict(pages=[tree]),
               tabHostInventories=[dict(hostKey='PAGE_UI', orderedLabels=['预约详情'],
                                       evidence=dict(kind='active_source',path=str(source),sha256=sha256(source.read_bytes()).hexdigest()))],
               frontOnlyReferences=['GLOBAL'],frontEntryRequiredText=['登录'],
               navigationLinks=[dict(ownerId='PAGE',itemId='ENTER',sectionId='NEW')])
        assert not audit(v,m)
        assert {g['key'] for g in composition_sections(m,main)} == {'groups','modules','subpages'}
        assert sum(len(g['children']) for g in composition_sections(m,main))==4
        cases=[
            ('content_page_matches_outline', lambda i,m:i['interfaceStructure']['pages'][0]['parts'][2].update(tabScope='local')),
            ('overlay_under_trigger_owner', lambda i,m:i['interfaceStructure']['pages'][0]['parts'][0]['parts'][0].update(triggerOwnerKey='PAGE_UI')),
            ('entry_links_to_numbered_section', lambda i,m: m['chapters'][0]['pages'][0]['groups'][0]['items'][0].update(text='打开录入')),
            ('global_entry_only_in_front_matter', lambda i,m: m['chapters'][0]['pages'][0].update(sharedRefs=[dict(targetId='GLOBAL')])),
            ('historical_authoring_inputs_excluded',lambda i,m:i.update(referenceFigureIds=['F1'])),
            ('original_baseline_matches',lambda i,m:i['sourceBaseline'].update(sha256='0'*64)),
            ('page_tab_host_inventory_required', lambda i,m: i['tabHostInventories'].clear()),
            ('page_tab_inventory_matches_outline', lambda i,m: i['tabHostInventories'][0]['orderedLabels'].append('另一个预约页签')),
            ('page_tab_inventory_has_source', lambda i,m: i['tabHostInventories'][0]['evidence'].update(sha256='0'*64)),
        ]
        for code,modify in cases:
            new_inv,new_model=deepcopy(v),deepcopy(m)
            modify(new_inv,new_model)
            assert code in {entry['code'] for entry in audit(new_inv,new_model)},code
        from outline_structure import display_identifier
        vi,mo=deepcopy(v),deepcopy(m)
        vi['navigationLinks'][0].update(sectionId='CLOSE',linkKind='shared_rules')
        target=mo['chapters'][0]['pages'][0]['modules'][0]['modules'][0]
        mo['chapters'][0]['pages'][0]['groups'][0]['items'][0]['text']='取消规则见 '+display_identifier(mo,target)+' 取消预约。'
        assert not audit(vi,mo)
        vi['navigationLinks'][0]['linkKind']='navigation'
        assert 'entry_links_to_numbered_section' in {e['code'] for e in audit(vi,mo)}
        return len(cases)+3

if __name__=='__main__':
    print(f'{run()} fresh authoring regressions passed')
