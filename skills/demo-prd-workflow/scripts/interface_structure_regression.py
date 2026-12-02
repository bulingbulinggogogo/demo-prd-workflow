"""Exercise interface boundaries against independent declarations and real DOCX rows."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx_structure_contract_audit import bookmark_name
from interface_structure_audit import audit


def main():
    with TemporaryDirectory() as work:
        base = Path(work)
        source = base / 'fixture.txt'
        source.write_text('Synthetic shell and two tabs in one view.', encoding='utf-8')
        evidence = dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest(),
                        locator='one view', contains='two tabs in one view')
        regions = [dict(id='R_NAV', title='左侧导航栏', evidence=evidence),
                   dict(id='R_MAIN', title='主内容区', evidence=evidence)]
        parts = [dict(id='TAB_A', title='数据', kind='tab', evidence=evidence),
                 dict(id='TAB_B', title='记录', kind='tab', evidence=evidence)]
        interface = dict(mode='shared_shell', reason='Synthetic layout',
                         regions=regions, navigationRegionId='R_NAV', menuDescriptions={'N1':'打开列表'},
                         pages=[dict(id='VIEW', title='列表', surfaceId='S_VIEW', parts=parts, evidence=evidence)])
        inventory = dict(interfaceStructure=interface, structureBasis={'mode':'navigation'},
                         navigationRoots=[{'id':'N1'}],
                         surfaces=[dict(id='S_VIEW',kind='page',disposition='included')])
        shell = dict(id='SHELL', title='产品总览', interfaceRegions=deepcopy(regions))
        navigation = dict(id='NAV', title='左侧导航栏', menuDescriptions={'N1':'打开列表'})
        modules = [dict(id=f'M{i}',title=p['title'],interfaceKey=p['id'],interfaceKind='tab')
                   for i,p in enumerate(parts,1)]
        page = dict(id='P1',title='列表',interfaceKey='VIEW',modules=modules)
        model = dict(interfaceOverview=shell, productOverview=navigation, chapters=[dict(pages=[page])],
                     coverageBindings={'surfaces':[dict(surfaceId='S_VIEW',entityId='P1')]})
        results = []

        def test(name, mutate=None, expected=None, word=None):
            i, m = deepcopy(inventory), deepcopy(model)
            if mutate:
                mutate(i,m)
            errors = audit(i,m,word)
            codes = [row['code'] for row in errors]
            assert (expected in codes) if expected else not codes, (name,codes)
            results.append(name)

        from docx_structure_contract_audit import has_composition
        grouped_shell={**deepcopy(shell),'groups':[{'id':'LOGIN','items':[]}]}
        assert has_composition({'schemaVersion':'0.3.12','chapters':[]},grouped_shell)
        results.append('全局结构不能因附有一组登录规则而被省略')
        test('真实界面地图与单页双页签')
        def popover(i,m):
            i['interfaceStructure']['pages'][0]['parts'][0]['kind']='popover'
            m['chapters'][0]['pages'][0]['modules'][0]['interfaceKind']='popover'
        test('悬浮预览作为触发区域子模块保留',popover)
        test('旧版菜单当作组成',lambda i,m:m.pop('interfaceOverview'),'interface_region_order')
        test('两个页签被合并',lambda i,m:m['chapters'][0]['pages'][0]['modules'].pop(),'direct_page_or_module_parts_match')
        test('把页签升格为页面',lambda i,m:m['chapters'][0]['pages'].append(dict(interfaceKey='TAB_A')),
             'independent_pages_match_model')
        test('模块换成其他页签角色',lambda i,m:m['chapters'][0]['pages'][0]['modules'][1].update(interfaceKind='region'),
             'module_kind_matches_interface')
        test('菜单分组被压平',lambda i,m:m['productOverview'].update(menuDescriptions={'N1':'其它'}),
             'navigation_menu_description_matches_inventory')
        test('独立证据错录',lambda i,m:i['interfaceStructure']['pages'][0]['evidence'].update(contains='fabricated'),
             'interface_evidence_mismatch')

        doc = Document()
        table = doc.add_table(rows=0, cols=3)
        serial = 0
        def mark(p, kind, identity, value):
            nonlocal serial
            serial += 1
            start = OxmlElement('w:bookmarkStart')
            start.set(qn('w:id'), str(serial))
            start.set(qn('w:name'), bookmark_name(kind,identity))
            end = OxmlElement('w:bookmarkEnd')
            end.set(qn('w:id'), str(serial))
            p._p.append(start)
            p.add_run(value)
            p._p.append(end)
        first = table.add_row()
        mark(first.cells[0].paragraphs[0], 'ov', 'SHELL', '产品总览')
        for region in regions:
            mark(first.cells[2].add_paragraph(), 'child', 'SHELL__'+region['id'], region['title'])
        second = table.add_row()
        mark(second.cells[0].paragraphs[0], 'ov', 'NAV', '左侧导航栏')
        tab_table = doc.add_table(rows=1, cols=3)
        for module in modules:
            mark(tab_table.rows[0].cells[2].add_paragraph(), 'child', 'P1__'+module['id'], module['title'])
        for module in modules:
            mark(tab_table.add_row().cells[0].paragraphs[0], 'module', module['id'], module['title'])
        word = base/'actual.docx'
        doc.save(word)
        test('实物先工作台区域再导航且页签在同页面',word=word)
        table._tbl.remove(first._tr)
        table._tbl.append(first._tr)
        doc.save(word)
        test('实物把导航移到界面之前',expected='word_interface_precedes_navigation_in_same_overview',word=word)
        tab_table.rows[0].cells[2].paragraphs[-1].clear()
        doc.save(word)
        test('实物漏掉页签组成',expected='interface_word_anchor_unique',word=word)
        print(json.dumps({'passed':len(results),'cases':results},ensure_ascii=False))


if __name__ == '__main__':
    main()
