#!/usr/bin/env python3
"""Synthetic regression for v0.3.3 shared interactions and condition/phase gates.

This fixture supplies a deliberately complete declared inventory. It does not
prove source discovery, image meaning, product behavior, or rendered pagination.
Word tests construct actual three-cell table rows and then corrupt their anchors.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from zipfile import ZIP_DEFLATED, ZipFile
from lxml import etree as ET
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from interaction_coverage_audit import run, bm, W, NS


def fixture():
    """A generic workflow: names vary, instruction visibility changes the flow."""
    source = ['SRC_FLOW']
    inv = {
        'interactionReview': {'status': 'verified', 'reviewer': 'synthetic fixture',
                              'method': '合成用例已显式声明两种设置值和两个阶段，仅验证结构门槛。'},
        'interactionFamilies': [{
            'id': 'F_TASK', 'reason': '两个名称实例共用相同入口和处理流程。', 'sourceIds': source,
            'members': [
                {'id': 'TASK_A', 'variation': 'data_only', 'sourceIds': source},
                {'id': 'TASK_B', 'variation': 'data_only', 'sourceIds': source}]}],
        'flowExpectations': [{
            'id': 'FL_ANSWER', 'sourceIds': source,
            'drivers': [{'id': 'skip_instruction', 'values': [False, True], 'sourceIds': source}],
            'phases': [{'id': 'instruction', 'title': '说明阶段', 'sourceIds': source},
                       {'id': 'answer', 'title': '办理阶段', 'sourceIds': source}],
            'cases': [
                {'id': 'C_INSTRUCTION', 'conditions': [{'driverId': 'skip_instruction', 'value': False}],
                 'phaseId': 'instruction', 'disposition': 'included', 'reason': '关闭跳过说明时显示说明阶段。',
                 'sourceIds': source, 'stateIds': ['S_INSTRUCTION']},
                {'id': 'C_ANSWER_FULL', 'conditions': [{'driverId': 'skip_instruction', 'value': False}],
                 'phaseId': 'answer', 'disposition': 'included', 'reason': '说明结束后显示办理阶段。',
                 'sourceIds': source, 'stateIds': ['S_ANSWER_FULL']},
                {'id': 'C_ANSWER_SKIP', 'conditions': [{'driverId': 'skip_instruction', 'value': True}],
                 'phaseId': 'answer', 'disposition': 'included', 'reason': '开启跳过说明时直接显示办理阶段。',
                 'sourceIds': source, 'stateIds': ['S_ANSWER_SKIP']}]}],
        'states': [{'id': sid, 'disposition': 'included', 'sourceIds': source}
                   for sid in ['S_INSTRUCTION', 'S_ANSWER_FULL', 'S_ANSWER_SKIP']]}
    rules = [
        {'itemId': 'R_INSTRUCTION', 'parentId': 'G_COMMON', 'level': 1,
         'text': '关闭跳过说明时先显示说明阶段。', 'sourceIds': source},
        {'itemId': 'R_ANSWER_FULL', 'parentId': 'G_COMMON', 'level': 1,
         'text': '说明结束后进入办理阶段。', 'sourceIds': source},
        {'itemId': 'R_ANSWER_SKIP', 'parentId': 'G_COMMON', 'level': 1,
         'text': '开启跳过说明时直接进入办理阶段。', 'sourceIds': source}]
    model = {
        'schemaVersion': '0.3.3', 'title': '公共交互覆盖合成验证',
        'chapters': [{'id': 'C_MAIN', 'sourceIds': source, 'pages': [
            {'id': 'P_MAIN', 'sourceIds': source, 'modules': [
                {'id': 'M_COMMON', 'title': '公共办理', 'sourceIds': source,
                 'groups': [{'id': 'G_COMMON', 'items': rules}]},
                {'id': 'M_INSTANCE', 'title': '名称实例', 'sourceIds': source,
                 'groups': [{'id': 'G_INSTANCE', 'items': [
                     {'itemId': 'R_INSTANCE', 'parentId': 'G_INSTANCE', 'level': 1,
                      'text': '实例名称仅作为显示字段。', 'sourceIds': source}]}]}]}]}],
        'interactionFamilyBindings': [{'familyId': 'F_TASK', 'canonicalOwnerId': 'M_COMMON',
                                      'members': [{'memberId': 'TASK_A', 'ownerId': 'M_COMMON'},
                                                  {'memberId': 'TASK_B', 'ownerId': 'M_COMMON'}]}],
        'flowBindings': [{'flowId': 'FL_ANSWER', 'ownerId': 'M_COMMON', 'cases': [
            {'caseId': 'C_INSTRUCTION', 'itemIds': ['R_INSTRUCTION']},
            {'caseId': 'C_ANSWER_FULL', 'itemIds': ['R_ANSWER_FULL']},
            {'caseId': 'C_ANSWER_SKIP', 'itemIds': ['R_ANSWER_SKIP']}]}],
        'coverageBindings': {'states': [
            {'stateId': 'S_INSTRUCTION', 'itemIds': ['R_INSTRUCTION'], 'figureIds': ['F_INSTRUCTION']},
            {'stateId': 'S_ANSWER_FULL', 'itemIds': ['R_ANSWER_FULL'], 'figureIds': ['F_ANSWER_FULL']},
            {'stateId': 'S_ANSWER_SKIP', 'itemIds': ['R_ANSWER_SKIP'], 'figureIds': ['F_ANSWER_SKIP']}]}}
    return inv, model


def write_word(model, path):
    """Construct a real DOCX only for the gate's row/cell/bookmark contract."""
    document = Document()
    table = document.add_table(rows=0, cols=3)
    serial = 0
    def mark(paragraph, kind, identity):
        nonlocal serial
        serial += 1
        start = OxmlElement('w:bookmarkStart')
        start.set(qn('w:id'), str(serial)); start.set(qn('w:name'), bm(kind, identity))
        end = OxmlElement('w:bookmarkEnd'); end.set(qn('w:id'), str(serial))
        paragraph._p.insert(0, start); paragraph._p.append(end)
    def modules(rows):
        for module in rows:
            yield module
            yield from modules(module.get('modules', []))
    for module in modules(model['chapters'][0]['pages'][0]['modules']):
        cells = table.add_row().cells
        cells[0].text = module['title']; mark(cells[0].paragraphs[0], 'module', module['id'])
        cells[1].text = '合成结构验证，无产品图证'
        for group in module['groups']:
            for item in group['items']:
                p = cells[2].add_paragraph(item['text']); mark(p, 'rule', item['itemId'])
    document.save(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args(argv); args.out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(prefix='interaction-fixture-', dir=args.out_dir) as folder:
        folder = Path(folder); ip = folder/'inventory.json'; mp = folder/'model.json'
        inv, model = fixture()
        def save(i, m):
            ip.write_text(json.dumps(i, ensure_ascii=False), encoding='utf-8')
            m['coverageBindings']['inventorySha256'] = hashlib.sha256(ip.read_bytes()).hexdigest()
            mp.write_text(json.dumps(m, ensure_ascii=False), encoding='utf-8')
        def record(name, report, expected_error=None, expected_status='passed', expected_pending=None):
            codes = {e['code'] for e in report['errors']}
            pcodes = {e['code'] for e in report['pending']}
            ok = (expected_error in codes and report['status'] == 'failed') if expected_error else (
                not codes and report['status'] == expected_status and (expected_pending is None or expected_pending in pcodes))
            results.append({'name': name, 'passed': ok, 'expectedError': expected_error,
                            'expectedStatus': 'failed' if expected_error else expected_status,
                            'actualStatus': report['status'], 'actualErrorCodes': sorted(codes),
                            'errors': report['errors'], 'pending': report['pending']})
        def trial(name, change=lambda i,m: None, expected_error=None, expected_status='passed', expected_pending=None):
            i, m = copy.deepcopy(inv), copy.deepcopy(model); change(i,m); save(i,m)
            record(name, run(ip,mp), expected_error, expected_status, expected_pending)
        trial('仅名称变化的实例共用同一模块，条件与阶段完整')
        for broad_owner in ['C_MAIN', 'P_MAIN']:
            def canonical_above_module(i,m,owner=broad_owner):
                binding=m['interactionFamilyBindings'][0];binding['canonicalOwnerId']=owner
                for member in binding['members']:member['ownerId']=owner
            trial('交互家庭公共身份上提到'+broad_owner+'被拒绝',canonical_above_module,'interaction_canonical_owner')
            trial('公共流程身份上提到'+broad_owner+'被拒绝',
                  lambda i,m,owner=broad_owner:m['flowBindings'][0].update(ownerId=owner),'flow_common_owner')
        def proven_workspace(i,m):
            page=m['chapters'][0]['pages'][0];page['title']='独立任务工作区'
            i['surfaces']=[dict(id='SRC_PAGE',title=page['title'],kind='page',disposition='included',requiresOwnIdentity=True,sourceIds=['SRC_FLOW'])]
            m['coverageBindings']['surfaces']=[dict(surfaceId='SRC_PAGE',entityId='P_MAIN')]
            family=m['interactionFamilyBindings'][0];family['canonicalOwnerId']='P_MAIN'
            for member in family['members']:member['ownerId']='P_MAIN'
            m['flowBindings'][0]['ownerId']='P_MAIN'
        trial('独立来源证明的工作区页面可以承载跨子页流程',proven_workspace)
        def bogus_workspace(i,m):
            proven_workspace(i,m);i['surfaces'][0]['requiresOwnIdentity']=False
        trial('不能仅声明大范围总览为页面来绕过归属',bogus_workspace,'flow_common_owner')
        def child_module(i,m):
            common=m['chapters'][0]['pages'][0]['modules'][0]
            rule=common['groups'][0]['items'].pop(0);rule['parentId']='G_INSTRUCTION'
            common['modules']=[{'id':'M_INSTRUCTION','title':'说明弹窗','sourceIds':['SRC_FLOW'],
                               'groups':[{'id':'G_INSTRUCTION','items':[rule]}]}]
            i['presentationUnits']=[
                {'id':'U_COMMON','title':'公共办理','kind':'page','presentation':'row','sourceIds':['SRC_FLOW'],
                 'rowBoundary':{'kind':'independent_page','reason':'公共办理独立页面。','sourceIds':['SRC_FLOW']}},
                {'id':'U_INSTRUCTION','title':'说明弹窗','kind':'component','presentation':'row',
                 'parentUnitId':'U_COMMON','sourceIds':['SRC_FLOW'],
                 'rowBoundary':{'kind':'independent_dialog','reason':'合成来源中说明通过独立弹窗呈现。','sourceIds':['SRC_FLOW']}}]
            m['presentationBindings']=[{'unitId':'U_COMMON','entityId':'M_COMMON'},
                                       {'unitId':'U_INSTRUCTION','entityId':'M_INSTRUCTION'}]
        trial('公共模块合法子模块可承载独立说明弹窗阶段',child_module)
        trial('数据实例按名称拆成独立模块被拒绝',
              lambda i,m:m['interactionFamilyBindings'][0]['members'][1].update(ownerId='M_INSTANCE'),
              'data_only_variant_shared_identity')
        def behavioral(i,m):
            i['interactionFamilies'][0]['members'][1].update(variation='behavioral',
                differenceEvidence={'reason':'该变体新增复核阶段，证据明确其行为不同。','sourceIds':['SRC_FLOW']})
            m['interactionFamilyBindings'][0]['members'][1]['ownerId']='M_INSTANCE'
        trial('有行为差异依据的变体允许独立模块',behavioral)
        def member_above_module(i,m):
            behavioral(i,m);m['interactionFamilyBindings'][0]['members'][1]['ownerId']='C_MAIN'
        trial('行为变体成员不能上提到章节身份',member_above_module,'interaction_member_owner')
        def no_difference(i,m):
            behavioral(i,m);i['interactionFamilies'][0]['members'][1].pop('differenceEvidence')
        trial('声称行为变体却无依据被拒绝',no_difference,'behavioral_variant_evidence')
        def wrong_difference(i,m):
            behavioral(i,m);i['interactionFamilies'][0]['members'][1]['differenceEvidence']['sourceIds']=['OTHER']
        trial('行为差异证据与变体来源不相交被拒绝',wrong_difference,'behavioral_variant_evidence')
        trial('未声明独立交互审查不得当作通过',lambda i,m:i.pop('interactionReview'),'interaction_independent_review')
        trial('未声明交互家庭清单不得当作空清单通过',lambda i,m:i.pop('interactionFamilies'),'interaction_records_array')
        trial('独立交互审查待验证原样保留',lambda i,m:i['interactionReview'].update(status='pending'),
              expected_status='needs_verification',expected_pending='interaction_source_review_pending')
        trial('已冻结流程中缺失一个正文分支绑定被拒绝',
              lambda i,m:m['flowBindings'][0]['cases'].pop(), 'flow_cases_bound')
        def omit_skip(i,m):
            i['flowExpectations'][0]['cases'].pop();m['flowBindings'][0]['cases'].pop()
        trial('设置开启分支从清单与正文同时删去仍被拒绝',omit_skip,'every_declared_setting_value_disposed')
        def omit_phase(i,m):
            i['flowExpectations'][0]['cases'].pop(0);m['flowBindings'][0]['cases'].pop(0)
        trial('说明阶段从清单与正文同时删去仍被拒绝',omit_phase,'every_declared_phase_disposed')
        trial('设置条件使用未声明值被拒绝',
              lambda i,m:i['flowExpectations'][0]['cases'][0]['conditions'][0].update(value='maybe'),
              'flow_condition_value')
        trial('同一分支重复设置条件被拒绝',
              lambda i,m:i['flowExpectations'][0]['cases'][0]['conditions'].append({'driverId':'skip_instruction','value':False}),
              'flow_condition_unique')
        trial('有设置驱动却未解释空条件被拒绝',
              lambda i,m:i['flowExpectations'][0]['cases'][0].update(conditions=[]),'flow_empty_conditions_explained')
        def unknown_condition(i,m):
            i['flowExpectations'][0]['cases'][0].update(conditions=[],conditionStatus='unknown',
                                                       conditionReason='合成静态说明图未显示设置状态，适用条件尚未知。')
        trial('静态阶段明确记录条件未知保留待验证',unknown_condition,
              expected_status='needs_verification',expected_pending='flow_case_condition_unknown')
        def not_applicable_condition(i,m):
            unknown_condition(i,m);i['flowExpectations'][0]['cases'][0].update(conditionStatus='not_applicable',
                conditionReason='本合成记录只描述独立说明文本，设置条件不适用于该内容记录。')
        trial('静态内容明确记录条件不适用可保留',not_applicable_condition)
        def missing_condition_reason(i,m):
            unknown_condition(i,m);i['flowExpectations'][0]['cases'][0]['conditionReason']=''
        trial('空条件虽标未知但缺理由仍被拒绝',missing_condition_reason,'flow_empty_conditions_explained')
        def all_settings_condition(i,m):
            unknown_condition(i,m);i['flowExpectations'][0]['cases'][0]['conditionStatus']='all'
        trial('空条件不得用全部适用标签绕过核查',all_settings_condition,'flow_empty_conditions_explained')
        trial('截图状态存在但未绑定正文规则被拒绝',
              lambda i,m:m['coverageBindings']['states'][0].update(itemIds=[]),'flow_state_body_binding')
        trial('正文有阶段规则但未登记观察状态被拒绝',
              lambda i,m:i['flowExpectations'][0]['cases'][0].update(stateIds=[]),'included_phase_requires_rule_and_state')
        def instance_rule(i,m):
            m['flowBindings'][0]['cases'][0]['itemIds']=['R_INSTANCE']
            m['coverageBindings']['states'][0]['itemIds']=['R_INSTANCE']
        trial('说明阶段规则错挂名称实例模块被拒绝',instance_rule,'phase_written_under_common_flow')
        def unverified(i,m):
            i['flowExpectations'][0]['cases'][0].update(disposition='unverified',stateIds=[],reason='尚未观察该阶段。')
            m['flowBindings'][0]['cases'][0]['itemIds']=[]
        trial('未验证分支空正文绑定保留待验证',unverified,
              expected_status='needs_verification',expected_pending='flow_case_unverified')
        def fake_rule(i,m):
            unverified(i,m);m['flowBindings'][0]['cases'][0]['itemIds']=['R_INSTRUCTION']
        trial('未验证分支伪写成正文规则被拒绝',fake_rule,'unobserved_case_not_written_as_rule')
        def excluded(i,m):
            unverified(i,m);i['flowExpectations'][0]['cases'][0].update(disposition='excluded',reason='本合成范围显式排除该阶段。')
        trial('有理由的排除分支不写正文规则',excluded)
        def excluded_rule(i,m):
            excluded(i,m);m['flowBindings'][0]['cases'][0]['itemIds']=['R_INSTRUCTION']
        trial('排除分支仍伪写正文规则被拒绝',excluded_rule,'unobserved_case_not_written_as_rule')
        def wrong_source(i,m):
            m['chapters'][0]['pages'][0]['modules'][0]['groups'][0]['items'][0]['sourceIds']=['OTHER']
        trial('阶段规则来源与条件分支不相交被拒绝',wrong_source,'flow_rule_source_intersection')
        save(copy.deepcopy(inv),copy.deepcopy(model));dp=folder/'synthetic.docx';write_word(model,dp)
        record('实际Word公共流程规则位于所属模块右侧单元格',run(ip,mp,dp))
        ci,cm=copy.deepcopy(inv),copy.deepcopy(model);child_module(ci,cm);save(ci,cm)
        cdp=folder/'child-module.docx';write_word(cm,cdp)
        record('实际Word合法子模块阶段位于子模块右侧单元格',run(ip,mp,cdp))
        save(copy.deepcopy(inv),copy.deepcopy(model))
        with ZipFile(dp) as z: parts={n:z.read(n) for n in z.namelist()}
        def target(root, identity, kind='rule'):
            return root.xpath('//w:bookmarkStart[@w:name=$name]',namespaces=NS,name=bm(kind,identity))[0]
        def para(e):
            while e is not None and e.tag!='{'+W+'}p':e=e.getparent()
            return e
        def word_trial(name,mutation,error):
            root=ET.fromstring(parts['word/document.xml']);mutation(root)
            changed=dict(parts);changed['word/document.xml']=ET.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
            wp=folder/'mutated.docx'
            with ZipFile(wp,'w',ZIP_DEFLATED) as z:
                for n,data in changed.items():z.writestr(n,data)
            record(name,run(ip,mp,wp),error)
        word_trial('实际Word删除阶段规则书签被拒绝',
                   lambda root:target(root,'R_INSTRUCTION').getparent().remove(target(root,'R_INSTRUCTION')),
                   'flow_word_rule_anchor')
        def duplicate(root):
            p=para(target(root,'R_INSTRUCTION'));p.getparent().append(copy.deepcopy(p))
        word_trial('实际Word阶段规则重复书签被拒绝',duplicate,'flow_word_rule_anchor')
        word_trial('实际Word模块书签丢失被拒绝',
                   lambda root:target(root,'M_COMMON','module').getparent().remove(target(root,'M_COMMON','module')),
                   'flow_word_owner_anchor')
        def wrong_cell(root):
            rows=root.xpath('//w:tr',namespaces=NS);rows[0].findall('w:tc',NS)[0].append(para(target(root,'R_INSTRUCTION')))
        word_trial('实际Word阶段规则移到左侧模块格被拒绝',wrong_cell,'flow_word_rule_in_common_detail_cell')
        def wrong_row(root):
            rows=root.xpath('//w:tr',namespaces=NS);rows[1].findall('w:tc',NS)[2].append(para(target(root,'R_INSTRUCTION')))
        word_trial('实际Word阶段规则移到实例模块行被拒绝',wrong_row,'flow_word_rule_in_common_detail_cell')
    completed=datetime.now(ZoneInfo('Asia/Shanghai'))
    report={'generatedAt':completed.isoformat(timespec='seconds'),'status':'passed' if all(r['passed'] for r in results) else 'failed',
            'cases':len(results),'results':results,
            'limits':['合成清单和结构 Word 仅验证门槛，不是服务工作台网页证据。',
                      '未执行音频语义、真实页面流转、Word 渲染分页或业务规则验收。',
                      '声明清单之外的未知条件与阶段仍需独立网页走查。']}
    output=args.out_dir/f'公共交互覆盖门槛回归_v0.3.3_{completed:%y%m%d_%H%M}.json'
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':report['status'],'cases':len(results),'failed':[r for r in results if not r['passed']],'report':str(output)},ensure_ascii=False))
    return int(report['status']!='passed')


if __name__=='__main__':raise SystemExit(main())
