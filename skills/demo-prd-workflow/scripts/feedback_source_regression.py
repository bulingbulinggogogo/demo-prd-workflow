"""Coverage regressions for a generic appointment workflow."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from feedback_source_audit import audit, discover


def run():
    passed = []
    with TemporaryDirectory() as path:
        root = Path(path)
        source = root/'appointments.js'
        source.write_text(
            "// toast('comment')\nfunction toast(msg){}\n"
            "if (duplicate) toast('预约编号已存在');\n"
            "if (blocked) formError.textContent='填写预约原因';\n"
            "if (edited) window.confirm('放弃未保存的预约？');\n"
            "if (done) notices.successNotice(summary);\n",encoding='utf-8')
        sources = dict(root=path,files=[source.name],basis='预约页面加载的脚本',sinks={'successNotice':'toast'})
        hits = discover(path, sources['files'], sources['sinks'])
        assert len(hits)==4 and [h['kind'] for h in hits]==['toast','inline','dialog','toast']
        passed.append('扫描包含原生询问、短时反馈、表单反馈和自定义反馈适配器')
        cases, dispositions, bindings = [], [], []
        for idx, hit in enumerate(hits):
            id = f'T{idx}'
            text = [hit['literal'] or '预约成功']
            cases.append(dict(id=id,requiredText=text,status='observed',visualReview=dict(status='visible',reviewer='reviewer',method='原图核对',visibleText=text[0])))
            if hit['explicitNativeDialog']:
                cases[-1]['visualReview']['captureMode']='native_window'
            bindings.append(dict(caseId=id,ownerId='M1'))
            dispositions.append(dict(id=hit['id'],sha256=hit['sha256'],status='included',caseIds=[id],ownerKey='RESERVE',
                                     condition='操作已到触发阶段',verbatim=text,expressionBasis='适配器的实际计数输出',dynamicCopy='formatted',
                                     requiredCapture=True))
        inventory=dict(interfaceVariants=dict(cases=cases),feedbackEvidence=dict(sources=sources,dispositions=dispositions))
        model=dict(chapters=[dict(id='C1',pages=[dict(id='P1',modules=[dict(id='M1',interfaceKey='RESERVE')])])],
                   interfaceVariantBindings=bindings)
        assert not audit(inventory,model)['errors']
        passed.append('已复核反馈有效')

        def expect(label, code, modify):
            data, artifact = deepcopy(inventory), deepcopy(model)
            modify(data, artifact)
            result=audit(data,artifact)
            assert any(entry['code']==code for entry in result['errors']), (label,result)
            passed.append(label)

        def disposition(i):
            return i['feedbackEvidence']['dispositions'][0]

        expect('遗漏一个真实调用', 'feedback_call_unreviewed',
               lambda i,m:i['feedbackEvidence']['dispositions'].pop(1))
        expect('把反馈放在错误模块','feedback_owner_or_condition_missing',
               lambda i,m:m['interfaceVariantBindings'][0].update(ownerId='M9'))
        expect('使用改写的提示文案','feedback_static_source_copy_missing',
               lambda i,m:disposition(i).update(verbatim=['预约重复']))
        expect('报告无截图的关键反馈','feedback_required_capture_missing',
               lambda i,m:i['interfaceVariants']['cases'][0].update(status='source_only'))
        expect('静默忽略排除依据','feedback_scope_reason_required',
               lambda i,m:disposition(i).update(status='excluded'))
        expect('不可达反馈仍混入产品正文','excluded_feedback_copy_in_product_body',
               lambda i,m:(disposition(i).update(status='excluded',reason='当前入口无法触发'),
                           m['chapters'][0]['pages'][0]['modules'][0].update(groups=[dict(items=[dict(text='预约编号已存在')])])))
        expect('未实测反馈被写成已观察结果','unverified_feedback_asserted_as_observed',
               lambda i,m:(disposition(i).update(status='unverified',reason='需要特殊数据才能触发'),
                           m['chapters'][0]['pages'][0]['modules'][0].update(groups=[dict(items=[dict(text='重复时提示预约编号已存在')])])))
        expect('使用已变化的源文件证据','feedback_source_changed',
               lambda i,m:disposition(i).update(sha256='0'*64))
        expect('动态文案没有核实依据','feedback_dynamic_copy_needs_basis',
               lambda i,m:i['feedbackEvidence']['dispositions'][-1].pop('expressionBasis'))
        expect('已有截图但没拍到真正反馈','feedback_visible_content_review_missing',
               lambda i,m:i['interfaceVariants']['cases'][0]['visualReview'].update(status='absent'))
        expect('动态失败缺少文案性质标记','feedback_dynamic_copy_mode_missing',
               lambda i,m:i['feedbackEvidence']['dispositions'][-1].pop('dynamicCopy'))
        expect('网页截图和事件记录不能代替原生弹层',
               'feedback_native_window_capture_missing',
               lambda i,m:i['interfaceVariants']['cases'][2]['visualReview'].update(captureMode='page'))
        expect('指定核验的原生确认框缺图','feedback_required_capture_missing',
               lambda i,m:i['interfaceVariants']['cases'][2].update(status='source_only'))
        data, artifact = deepcopy(inventory), deepcopy(model)
        original = data['feedbackEvidence']['dispositions'][0]
        original['branches']=[dict(branchId='first',caseIds=['T0']),dict(branchId='second',caseIds=['T4'])]
        data['interfaceVariants']['cases'].append({**deepcopy(cases[0]),'id':'T4'})
        artifact['interfaceVariantBindings'].append(dict(caseId='T4',ownerId='M1'))
        assert not audit(data,artifact)['errors']
        passed.append('共用调用的两个分支分别绑定本地证据')
        original['branches'][1]['caseIds']=['T0']
        assert any(e['code']=='feedback_branches_need_distinct_cases' for e in audit(data,artifact)['errors'])
        passed.append('不同分支无依据共用一个状态时拒绝结案')
        original['expectedBranchIds']=['first','second','third']
        assert any(e['code']=='feedback_branch_coverage_exact' for e in audit(data,artifact)['errors'])
        passed.append('遗漏已登记的分支不能只靠其余分支通过')
        original['branches']=[]
        assert any(e['code']=='feedback_branches_required' for e in audit(data,artifact)['errors'])
        passed.append('空分支数组不能跳过反馈检查')
        source.write_text(source.read_text()+"\nalert('新增权限反馈');\n",encoding='utf-8')
        assert any(e['code']=='feedback_call_unreviewed' for e in audit(inventory,model)['errors'])
        passed.append('原型增加提示触发后，重新扫描能检出')
    return dict(passed=len(passed),cases=passed)


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False))
