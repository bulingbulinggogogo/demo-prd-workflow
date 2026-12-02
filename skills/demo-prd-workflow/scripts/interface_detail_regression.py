"""Regressions for project-independent table and subpage coverage."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from docx_structure_contract_audit import bookmark_name
from interface_detail_audit import FAMILIES, audit


def main():
    cases=[]
    with TemporaryDirectory() as temp:
        path=Path(temp)/'synthetic.txt'
        path.write_text('source anchors for the synthetic catalogue',encoding='utf-8')
        proof=[dict(path=str(path),contains='synthetic catalogue',sha256=sha256(path.read_bytes()).hexdigest())]
        def part(id,kind,parts=()):
            return dict(id=id,kind=kind,parts=list(parts))
        def rule(i,text,parent=None,label=''):
            return dict(itemId=i,text=text,parentId=parent,label=label)
        def owner(id,title,rows=(),children=()):
            return dict(interfaceKey=id,title=title,modules=list(children),groups=[dict(id='G_'+id,items=list(rows))])
        tabs=[
          owner('W','普通条目',children=[
            owner('T','普通列表',rows=[
              rule('columns','列规格'),rule('name','名称　显示名称','columns','名称'),
              rule('state','状态　状态圆点','columns','状态'),
              rule('hover','悬浮或聚焦显示列表状态','state'),
              rule('act','操作　入口','columns','操作'),rule('open','查看、修改','act')]),
            owner('WD','普通条目编辑',rows=[rule('enter','从普通条目查看或修改'),rule('exit','返回普通列表')],children=[owner('W_A','单独属性区')])
          ]),
          owner('K','组合商品',children=[
            owner('KD','组合商品编辑',rows=[rule('k_enter','从组合商品查看或修改'),rule('k_exit','返回组合商品列表')],children=[owner('K_A','类型和规格')])
          ])
        ]
        reg=[dict(id='PRIMARY',role='primary_navigation',summary='菜单切换'),
             dict(id='CONTEXT',role='context_navigation',summary='当前位置与账号')]
        model=dict(chapters=[dict(pages=[owner('P','维护页面',children=tabs)])],
          interfaceOverview=dict(id='SHELL',interfaceRegions=reg),
          interfaceDetailBindings=dict(tables=[dict(partId='T',columnParentId='columns',
             columnItemIds=['name','state','act'],factItemIds={'status_hint':'hover','open_record':'open'})],
             entries=[dict(targetId='WD',returnToId='W',entryItemId='enter',returnItemId='exit'),
                      dict(targetId='KD',returnToId='K',entryItemId='k_enter',returnItemId='k_exit')]))
        independent=dict(interfaceStructure=dict(mode='shared_shell',regions=reg,
                 pages=[part('P','page',[part('W','tab',[part('T','table'),part('WD','subpage')]),part('K','tab',[part('KD','subpage')])])]),
             interfaceDetails=dict(navigation=[
                 dict(regionId='PRIMARY',role='primary_navigation',requiredText=['菜单切换'],sources=proof),
                 dict(regionId='CONTEXT',role='context_navigation',requiredText=['当前位置','账号'],sources=proof)],
              tables=[dict(partId='T',columns=['名称','状态','操作'],
                 reviewedFamilies={k:dict(status='present' if k in ('hover','actions') else 'absent',reason='当前渲染及事件绑定已核对',sources=proof,factIds={'hover':['status_hint'],'actions':['open_record']}.get(k,[])) for k in FAMILIES},sources=proof,facts=[
                     dict(id='status_hint',column='状态',requiredText=['悬浮','聚焦','列表状态'],sources=proof),
                     dict(id='open_record',column='操作',requiredText=['查看','修改'],sources=proof)])],
              entries=[dict(targetId='WD',originId='W',returnToId='W',entryText=['普通条目','查看','修改'],returnText=['普通列表'],
                            distinctFeatures=['单独属性区'],sources=proof),
                       dict(targetId='KD',originId='K',returnToId='K',entryText=['组合商品','查看','修改'],returnText=['组合商品列表'],
                            distinctFeatures=['类型和规格'],sources=proof)]))

        def assert_case(name,expect=None,amend=None,file=None):
            i,m=deepcopy(independent),deepcopy(model)
            if amend:
                amend(i,m)
            codes={e['code'] for e in audit(i,m,file)}
            assert expect in codes if expect else not codes,(name,codes)
            cases.append(name)

        assert_case('真实入口各归来源并有可见表头与悬浮')
        assert_case('整份细节账本缺失','independent_interface_details_required',lambda i,m:i.pop('interfaceDetails'))
        assert_case('整张表漏登记','every_table_has_owned_schema',lambda i,m:i['interfaceDetails']['tables'].clear())
        assert_case('缺实际表头','table_columns_count_and_uniqueness',
                    lambda i,m:m['interfaceDetailBindings']['tables'][0]['columnItemIds'].remove('state'))
        assert_case('列顺序调换','table_column_order_label_and_owner',
                    lambda i,m:m['interfaceDetailBindings']['tables'][0]['columnItemIds'].reverse())
        assert_case('漏悬浮行为','table_actions_and_dormant_facts_mapped',
                    lambda i,m:m['interfaceDetailBindings']['tables'][0]['factItemIds'].pop('status_hint'))
        assert_case('悬浮被写到操作列','table_control_under_actual_column',
                    lambda i,m:m['interfaceDetailBindings']['tables'][0]['factItemIds'].update(status_hint='open'))
        assert_case('无悬浮来源复核','table_review_includes_filters_hover_actions_and_absence',
                    lambda i,m:i['interfaceDetails']['tables'][0]['reviewedFamilies'].pop('hover'))
        assert_case('待核字符串不能当作全量完成','table_family_explicit_source_decision',
                    lambda i,m:i['interfaceDetails']['tables'][0]['reviewedFamilies'].update(hover='pending source pass'))
        assert_case('声称存在悬浮却无内容事实','table_family_present_requires_local_facts',
                    lambda i,m:i['interfaceDetails']['tables'][0]['reviewedFamilies']['hover'].update(factIds=[]))
        assert_case('漏顶部全局导航','all_global_navigation_regions_documented',
                    lambda i,m:i['interfaceDetails']['navigation'].pop())
        assert_case('错把编辑器提成同级','subpage_retains_origin_and_return_context',
                    lambda i,m:m['chapters'][0]['pages'][0]['modules'].append(m['chapters'][0]['pages'][0]['modules'][0]['modules'].pop()))
        assert_case('子页返回错误','subpage_retains_origin_and_return_context',
                    lambda i,m:m['interfaceDetailBindings']['entries'][1].update(returnToId='W'))
        assert_case('合并后丢掉不同字段','subpage_actual_layout_differences_preserved',
                    lambda i,m:m['chapters'][0]['pages'][0]['modules'][1]['modules'][0]['modules'].clear())

        def render_word(file, omit=None):
            doc=Document()
            serial=0
            def mark(kind,id,text):
                nonlocal serial
                if id==omit:
                    return
                serial+=1
                p=doc.add_paragraph()
                start=OxmlElement('w:bookmarkStart')
                start.set(qn('w:id'),str(serial));start.set(qn('w:name'),bookmark_name(kind,id))
                end=OxmlElement('w:bookmarkEnd'); end.set(qn('w:id'),str(serial))
                p._p.append(start);p.add_run(text);p._p.append(end)
            for r in reg:
                mark('child','SHELL__'+r['id'],r['summary'])
            def render(node):
                for g in node['groups']:
                    for item in g['items']:
                        mark('rule',item['itemId'],item['text'])
                for child in node['modules']:
                    render(child)
            for leaf in tabs:
                render(leaf)
            doc.save(file)
        doc=Path(temp)/'test.docx'
        render_word(doc)
        assert_case('实际 Word 细节存在',file=doc)
        render_word(doc,'hover')
        assert_case('实际 Word 删除悬浮说明','detail_word_anchor',file=doc)
    print(json.dumps(dict(passed=len(cases),cases=cases),ensure_ascii=False))


if __name__=='__main__':
    main()
