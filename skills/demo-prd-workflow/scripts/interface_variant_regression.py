"""Synthetic regressions for variant locality, source review and next-page routes."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from PIL import Image
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches

from docx_structure_contract_audit import bookmark_name
from interface_variant_audit import audit
from interface_detail_audit import audit as detail_audit


def run():
    tests=[]
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        source=root/'demo.txt'
        source.write_text('Open reservation in inspect or change; finish at result.',encoding='utf-8')
        proof=dict(path=str(source),sha256=sha256(source.read_bytes()).hexdigest(),contains='inspect or change')
        images=[root/'observe.png',root/'change.png']
        assert len(images) == 2
        for path,color in zip(images,['#fa936d','#4f3ef7']):
            Image.new('RGB',(80,40),color).save(path)
        digests=[sha256(f.read_bytes()).hexdigest() for f in images]
        obs=dict(id='V1',openerId='A',surfaceId='SH',condition='inspect',source=proof,
                 requiredText=['操作人','未填写'],status='observed',rawSha256=digests[0],distinctFrom=['V2'])
        edit=dict(id='V2',openerId='A',surfaceId='SH',condition='change',source=proof,
                  requiredText=['提交','可修改'],status='observed',rawSha256=digests[1])
        review=dict(rootId='RESERVATIONS',method='trace button bindings',status='reviewed',
                    openers=[dict(id='A',source=proof,status='included',ownerKey='DETAIL',caseIds=['V1','V2'])])
        inv=dict(navigationRoots=[{'id':'RESERVATIONS'}],surfaces=[{'id':'SH','disposition':'included'}],
                 interfaceVariants=dict(sourceReviews=[review],cases=[obs,edit]))
        header=dict(id='HEADER',interfaceKey='HEAD',figures=['F1','F2'],groups=[dict(items=[
                    dict(itemId='I1',text='操作人未填写时显示空值'),dict(itemId='I2',text='可修改，显示提交')])])
        parent=dict(id='DETAIL',interfaceKey='DETAIL',figures=['F1','F2'],modules=[header])
        binding=[dict(caseId='V1',ownerId='HEADER',itemIds=['I1'],figureIds=['F1']),
                 dict(caseId='V2',ownerId='HEADER',itemIds=['I2'],figureIds=['F2'])]
        m=dict(chapters=[dict(id='C',pages=[dict(id='P',modules=[parent])])],coverageBindings={'surfaces':[dict(surfaceId='SH',entityId='HEADER')]},
               figures=[dict(figureId=f'F{i}',path=str(p),rawPath=str(p)) for i,p in enumerate(images,1)],
               interfaceVariantBindings=binding)
        def case(name, expect=None, change=None, word=None, wait=None):
            i,p=deepcopy(inv),deepcopy(m)
            if change:change(i,p)
            got=audit(i,p,word,root)
            codes={x['code'] for x in got['errors']}
            pending={x['code'] for x in got['pending']}
            if expect:
                assert expect in codes,(name,codes)
            else:
                assert not codes,(name,codes)
            if wait:assert wait in pending
            tests.append(name)
        case('两种状态各有局部图和具体内容')
        def transient(i,p,stable):
            rec=i['interfaceVariants']['cases'][0]
            rec['transientTrigger']='keyboard'
            rec['visualReview']=dict(rawImageChecked=True,settledVisible=stable,visibleText='操作人',
                                     method='焦点重新进入后原图可读',reviewer='复核员')
        case('聚焦弹层稳定显示并查过原图',change=lambda i,p:transient(i,p,True))
        case('退场瞬间空图不能充当聚焦证据','transient_variant_requires_visible_settled_photo',
             lambda i,p:transient(i,p,False))
        case('打开动作漏登独立状态','opener_states_have_local_cases',
             lambda i,p:i['interfaceVariants']['sourceReviews'][0]['openers'][0]['caseIds'].append('MISSING'))
        case('二级截图只留在总览','variant_image_in_required_local_row',
             lambda i,p:p['chapters'][0]['pages'][0]['modules'][0]['modules'][0].update(figures=['F2']))
        case('通用摘要不能代替字段和占位','variant_concrete_display_or_action_in_word',
             lambda i,p:p['chapters'][0]['pages'][0]['modules'][0]['modules'][0]['groups'][0]['items'][0].update(text='显示和操作'))
        case('缺第二套局部图','observed_variant_requires_local_figure',
             lambda i,p:p['interfaceVariantBindings'][1].update(figureIds=[]))
        def same(i,p):
            i['interfaceVariants']['cases'][1]['rawSha256']=digests[0]
            p['figures'][1].update(path=str(images[0]),rawPath=str(images[0]))
        case('互斥状态复用同一原图','mutually_exclusive_variants_reuse_one_observation',same)
        def source_only(i,p):
            i['interfaceVariants']['cases'][1]['status']='source_only'
            p['interfaceVariantBindings'][1]['figureIds']=[]
        case('源码已知未实拍仍待验',change=source_only,wait='variant_visual_still_pending')
        case('候选未找到Word归属','reachable_opener_has_word_owner',
             lambda i,p:i['interfaceVariants']['sourceReviews'][0]['openers'][0].update(ownerKey='LOST'))

        def visibility(i,p):
            plan=i['interfaceVariants']
            plan['sourceReviews'][0]['openers'][0]['controlVisibility']={
                'control':'提交','states':{'V1':'hidden','V2':'visible'}}
            assert len(plan['cases']) == 2
            for case,state in zip(plan['cases'],['hidden','visible']):
                case['visualReview']=dict(control='提交',controlState=state,method='相同页头',
                                          reviewer='审阅者',visibleText=case['condition'])
        def visibility_no_photo(i,p):
            visibility(i,p)
            source_only(i,p)
        def visibility_same(i,p):
            visibility(i,p)
            same(i,p)
        def visibility_no_negative(i,p):
            visibility(i,p)
            i['interfaceVariants']['sourceReviews'][0]['openers'][0]['controlVisibility']['states']={'V2':'visible'}
        case('同所在区域的有按钮与无按钮状态均有实际截图',change=visibility)
        case('隐藏状态缺图','visibility_comparison_matching_capture_required',visibility_no_photo)
        case('只登记显示状态','visibility_comparison_incomplete',visibility_no_negative)
        case('显示与隐藏共用同一图','visibility_comparison_reuses_conflicting_capture',visibility_same)

        def ordered_controls(i,p):
            obs=i['interfaceVariants']['cases'][0]
            obs['orderedLabels']=['预约时间','提交']
            obs['visualReview']={'method':'按浮层从左到右核对'}
            p['interfaceVariantBindings'][0]['itemIds']=['I1','I2']
            items=p['chapters'][0]['pages'][0]['modules'][0]['modules'][0]['groups'][0]['items']
            items[0].update(label='预约时间',parentId='MENU')
            items[1].update(label='提交',parentId='MENU')
        def flattened_controls(i,p):
            ordered_controls(i,p)
            p['interfaceVariantBindings'][0]['itemIds']=['I1']
        def reversed_controls(i,p):
            ordered_controls(i,p)
            i['interfaceVariants']['cases'][0]['orderedLabels'].reverse()
        case('菜单选项在同一父规则下按原顺序逐项成文',change=ordered_controls)
        case('一个笼统段落漏写同组入口','ordered_ui_labels_match_local_siblings',flattened_controls)
        case('可见入口顺序反了','ordered_ui_labels_match_local_siblings',reversed_controls)
        def make_word(path, picture_in_overview):
            doc=Document();table=doc.add_table(rows=2,cols=3);serial=0
            def mark(cell,kind,identity,value=None,picture=None):
                nonlocal serial
                serial+=1
                p=cell.add_paragraph()
                start=OxmlElement('w:bookmarkStart');start.set(qn('w:id'),str(serial));start.set(qn('w:name'),bookmark_name(kind,identity))
                end=OxmlElement('w:bookmarkEnd');end.set(qn('w:id'),str(serial))
                p._p.append(start)
                if picture:p.add_run().add_picture(str(picture),width=Inches(.5))
                else:p.add_run(value)
                p._p.append(end)
            mark(table.rows[1].cells[0],'module','HEADER','页头')
            for rule in header['groups'][0]['items']:
                mark(table.rows[1].cells[2],'rule',rule['itemId'],rule['text'])
            mark(table.rows[0 if picture_in_overview else 1].cells[1],'img','HEADER__F1',picture=images[0])
            mark(table.rows[1].cells[1],'img','HEADER__F2',picture=images[1])
            doc.save(path)
        f=root/'fixture.docx'
        make_word(f,False)
        case('Word局部图文所在行通过',word=f)
        def visible_title(i,p):
            p['chapters'][0]['pages'][0]['modules'][0]['modules'][0]['title']='页头'
            i['interfaceVariants']['cases'][0]['requiredText'].append('页头')
        case('实际局部容器原名可由本行标题证明',change=visible_title,word=f)
        from zipfile import ZipFile, ZIP_DEFLATED
        global_file=root/'global.docx'
        with ZipFile(f) as z,ZipFile(global_file,'w',ZIP_DEFLATED) as target:
            for name in z.namelist():
                raw=z.read(name)
                if name=='word/document.xml':raw=raw.replace(bookmark_name('module','HEADER').encode(),bookmark_name('ov','HEADER').encode())
                target.writestr(name,raw)
        def move_to_global(i,p):
            p['interfaceOverview']=p['chapters'][0]['pages'][0]['modules'][0]['modules'].pop()
        case('全局入口仍按其开篇实际行检查图文',change=move_to_global,word=global_file)
        case('全局入口不得借用普通模块书签','variant_actual_word_anchor',change=move_to_global,word=f)
        page_title_file=root/'page_title.docx'
        with ZipFile(global_file) as z,ZipFile(page_title_file,'w',ZIP_DEFLATED) as target:
            for name in z.namelist():
                raw=z.read(name)
                if name=='word/document.xml':
                    text=raw.decode()
                    heading='<w:p><w:bookmarkStart w:id="999" w:name="'+bookmark_name('heading','HEADER')+'"/><w:r><w:t>预约详情</w:t></w:r><w:bookmarkEnd w:id="999"/></w:p>'
                    text=text.replace('<w:body>','<w:body>'+heading)
                    raw=text.encode()
                target.writestr(name,raw)
        def page_visible_title(i,p):
            move_to_global(i,p)
            p['interfaceOverview']['title']='预约详情'
            i['interfaceVariants']['cases'][0]['requiredText'].append('预约详情')
        case('页面原名由同一对象的大纲标题证明',change=page_visible_title,word=page_title_file)
        case('页面不能借用模型标题冒充Word实际标题','variant_concrete_display_or_action_in_word',change=page_visible_title,word=global_file)

        nested_title_file=root/'nested_title.docx'
        with ZipFile(page_title_file) as z,ZipFile(nested_title_file,'w',ZIP_DEFLATED) as target:
            for name in z.namelist():
                raw=z.read(name)
                if name=='word/document.xml':raw=raw.replace(bookmark_name('ov','HEADER').encode(),bookmark_name('module','HEADER').encode())
                target.writestr(name,raw)
        def nested_visible_title(i,p):
            p['chapters'][0]['pages'][0]['modules'][0]['modules'][0].update(title='预约详情',outlineSection=True)
            i['interfaceVariants']['cases'][0]['requiredText'].append('预约详情')
        case('任意深度子页面原名由本身章节标题证明',change=nested_visible_title,word=nested_title_file)
        case('深层子页不能借无标题的总览冒充','variant_concrete_display_or_action_in_word',change=nested_visible_title,word=f)
        def explicit_global(i,p):
            move_to_global(i,p)
            i['interfaceVariants']['globalSurfaces']=i.pop('surfaces')
            p['globalSurfaceBindings']=p['coverageBindings'].pop('surfaces')
        case('全局状态不用伪造业务导航归属',change=explicit_global,word=global_file)
        def bad_global(i,p):
            explicit_global(i,p);p['globalSurfaceBindings'][0]['entityId']='DETAIL'
        case('全局状态不得绑到业务详情','global_variant_bound_to_actual_front',change=bad_global)

        make_word(f,True)
        case('Word图退回总览行被检出','variant_local_word_figure_embedded',word=f)

        layout={'interfaceStructure':{'mode':'direct_entry','pages':[{'id':'A','parts':[{'id':'D','kind':'subpage'}]},{'id':'OUT'}]},
                'interfaceDetails':{'navigation':[],'tables':[],'entries':[dict(targetId='D',originId='A',returnToId='OUT',
                    entryText=['预约'],returnText=['结果'],distinctFeatures=[],sources=[proof])]}}
        nested={'schemaVersion':'0.3.8','chapters':[{'pages':[{'interfaceKey':'A','modules':[{'interfaceKey':'D','groups':[
            {'id':'G','items':[{'itemId':'I','text':'打开预约'},{'itemId':'J','text':'显示结果'}]}]}]},{'interfaceKey':'OUT'}]}],
            'interfaceDetailBindings':{'tables':[],'entries':[dict(targetId='D',returnToId='OUT',entryItemId='I',returnItemId='J')]}}
        assert not detail_audit(layout,nested)
        tests.append('单块子页且完成后进入结果页可通过')
        nested['interfaceDetailBindings']['entries'][0]['returnToId']='A'
        assert 'subpage_retains_origin_and_return_context' in [e['code'] for e in detail_audit(layout,nested)]
        tests.append('与声明的真实结果去向不一致仍拒绝')
    print(json.dumps(dict(passed=len(tests),cases=tests),ensure_ascii=False))

if __name__=='__main__':
    run()
