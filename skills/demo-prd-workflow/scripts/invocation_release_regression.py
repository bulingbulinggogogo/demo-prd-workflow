"""Neutral, disposable fixtures for invocation, final dispatch, and delivery refusal."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from datetime import datetime
from zoneinfo import ZoneInfo
from docx import Document
import json,subprocess,sys
from requirements_contract import audit as requirements,load_manifest,digest
from semantic_release_audit import audit as semantics
from final_acceptance import evaluate
import release_prd
from types import SimpleNamespace
from unittest.mock import patch

def run():
    cases=[]
    def case(label,ok):
        assert ok,label
        cases.append(label)
    with TemporaryDirectory() as d:
        p=Path(d);source=p/'appointment.txt';source.write_text('预约表单、结果页与确认提示；字段名称，时间')
        word=p/'synthetic.docx';Document().save(word)
        proof=dict(path=str(source),sha256=digest(source),locator='预约表单字段',finding='合成夹具，仅验证合同')
        manifest,_=load_manifest()
        rows=[dict(id=e['id'],applicability='applicable',reason='合成预约流程适用',skillLocation='references/invocation-and-release.md',method='对合成流程逐条记录来源与成品证据',status='planned') for e in manifest['requirements']]
        start=dict(runId='appointment-test',readAt='2026-01-01T00:01:00Z',taskPhase='prd_authoring',authorizedActions=['write_prd'],records=rows)
        final=deepcopy(start);final.update(readAt='2026-01-01T01:01:00Z',wordSha256=digest(word))
        for row in final['records']:row.update(status='passed',evidence=[proof])
        run=dict(runId='appointment-test',startedAt='2026-01-01T00:00:00Z',requirements=dict(version=manifest['version'],sha256=manifest['sha256'],start=start,final=final))
        codes=lambda r,phase='start':{e['code'] for e in requirements(r,p,phase,word)}
        case('37条调用前计划完整可通过',not codes(run))
        case('最终重新读取且证据绑定可通过',not codes(run,'final'))
        mutations=[
          ('缺一条稳定要求被拒绝','requirements_all_ids_exact',lambda r:r['requirements']['start']['records'].pop()),
          ('重复要求ID被拒绝','requirements_all_ids_exact',lambda r:r['requirements']['start']['records'].append(deepcopy(rows[0]))),
          ('更改要求版本被拒绝','requirements_version_and_hash',lambda r:r['requirements'].update(version='other')),
          ('换任务runId被拒绝','requirements_current_read',lambda r:r['requirements']['start'].update(runId='another')),
          ('写稿无授权动作被拒绝','requirements_current_authoring_authorized',lambda r:r['requirements']['start'].update(authorizedActions=[])),
          ('只写已阅读无方法被拒绝','requirements_execution_method',lambda r:r['requirements']['start']['records'][0].pop('method'))]
        for label,code,mutate in mutations:
            trial=deepcopy(run);mutate(trial);case(label,code in codes(trial))
        finals=[
          ('终验未再次读取被拒绝','requirements_read_again_at_final',lambda r:r['requirements']['final'].update(readAt=start['readAt'])),
          ('终验待验证不能当通过','requirements_final_no_pending',lambda r:r['requirements']['final']['records'][0].update(status='pending')),
          ('终验改不适用以放行被拒绝','requirements_scope_unchanged',lambda r:r['requirements']['final']['records'][0].update(applicability='not_applicable',status='not_applicable')),
          ('证据指纹过期被拒绝','requirements_actual_evidence',lambda r:r['requirements']['final']['records'][0]['evidence'][0].update(sha256='0'*64)),
          ('最终Word替换被拒绝','requirements_final_word_identity',lambda r:r['requirements']['final'].update(wordSha256='0'*64))]
        for label,code,mutate in finals:
            trial=deepcopy(run);mutate(trial);case(label,code in codes(trial,'final'))
        record=dict(ownerKey='confirm',parentKey='form',kind='dialog',nameKind='descriptive',classification=dict(kind='dialog',parentKey='form',reason='表单点击确认打开临时层',triggerOwnerKeys=['form'],evidence=proof))
        inventory=dict(fullWritingReview=dict(records=[record]),feedbackEvidence=dict(dispositions=[dict(id='save',status='excluded',reachabilityReview=dict(classification='protective',reason='提交先回滚非法值',chainEvidence=[proof]))]))
        model=dict(chapters=[],figures=[])
        cap='保存后显示时间';placement=dict(instanceId='form__F1',ownerId='form',mediaSha256=digest(source),captionText=cap)
        image=dict(instanceId='form__F1',ownerId='form',imageSha256=digest(source),captionSha256=sha256(cap.encode()).hexdigest(),claimedMarkers=['时间'],visibleMarkers=['时间'],basis='embedded_image_pixels',readable=True,reviewer='synthetic',finding='仅合同测试，不是产品截图')
        runtime=dict(figureContracts=[image]);ledger=dict(placements=[placement])
        sc=lambda i=inventory,r=runtime:{e['code'] for e in semantics(r,model,i,p,ledger)}
        case('预约确认框及保护分支正确分类可通过',not sc())
        trial=deepcopy(inventory);trial['fullWritingReview']['records'][0]['outlineSection']=True
        case('确认框升级页面被拒绝','outline_needs_workspace_boundary' in sc(trial))
        trial=deepcopy(inventory);trial['fullWritingReview']['records'][0]['classification']['triggerOwnerKeys']=['other']
        case('弹窗错误归属被拒绝','overlay_stays_at_trigger_owner' in sc(trial))
        trial=deepcopy(inventory);trial['feedbackEvidence']['dispositions'][0]['status']='included'
        case('回滚后保护分支冒充正常流程被拒绝','protective_branch_not_normal_product_flow' in sc(trial))
        trial=deepcopy(runtime);trial['figureContracts'][0]['visibleMarkers']=['已保存']
        case('只有Toast却声称显示时间被拒绝','caption_claims_visible_in_cropped_image' in sc(r=trial))
        trial=deepcopy(runtime);trial['figureContracts'][0]['imageSha256']='0'*64
        case('裁后图片被替换被拒绝','figure_contract_actual_pixels' in sc(r=trial))
        trial=deepcopy(runtime);trial['figureContracts']=[]
        case('漏实际Word图片回执被拒绝','figure_contracts_all_actual_placements' in sc(r=trial))
        trial=deepcopy(inventory);trial['fullWritingReview']['records'][0].update(nameKind='ui',visibleNameReview=dict(kind='aria_only',reviewer='synthetic',evidence=proof))
        case('只用ARIA证明可见原名被拒绝','ui_name_not_aria_only' in sc(trial))
        trial=deepcopy(inventory);rec=trial['fullWritingReview']['records'][0]
        rec.update(kind='tab',tabScope='page',outlineSection=True)
        rec['classification'].update(kind='tab',workspaceBoundary='预约记录切换独立工作区')
        case('主工作区页签独立章节可通过',not sc(trial))
        rec['classification'].pop('workspaceBoundary')
        case('独立页签无工作区边界被拒绝','independent_workspace_boundary_required' in sc(trial))
        rec.update(tabScope='local',outlineSection=False)
        case('局部页签留模块内可通过',not sc(trial))
        rec['outlineSection']=True
        case('局部页签升级章节被拒绝','outline_needs_workspace_boundary' in sc(trial))
        trial=deepcopy(run);trial['authoringStartedAt']='2026-01-01T00:00:30Z'
        case('开始写稿后才读取要求被拒绝','requirements_read_before_authoring' in codes(trial))
        trial=deepcopy(inventory);trial['fullWritingReview']['records'][0].pop('nameKind')
        case('遗漏原名类别不能静默跳过','entity_name_kind_explicit' in sc(trial))
        trial=deepcopy(inventory);dis=trial['feedbackEvidence']['dispositions'][0]
        dis.update(status='included');dis['reachabilityReview']['classification']='normal'
        case('有完整链证据的正常反馈可纳入',not sc(trial))
        dis['reachabilityReview']['chainEvidence']=[]
        case('缺正常触发链证据被拒绝','feedback_reachability_chain_required' in sc(trial))
        # Whole dispatcher must refuse invalid products before creating any formal output.
        mp=p/'model.json';mp.write_text(json.dumps(dict(deliveryScope=dict(artifactType='full_prd'))))
        result=evaluate(mp,word,p/'missing.pdf',p/'missing-ledger.json',word,p/'audit')
        case('缺完整清单的全稿不能走最终入口',result['status']=='failed' and any(e['code']=='release_input_required' for e in result['errors']))
        script=Path(__file__).with_name('fresh_run_audit.py')
        proc=subprocess.run([sys.executable,str(script),str(source),'--phase','final'],capture_output=True,text=True)
        case('旧短参数final不能冒充终验',proc.returncode!=0 and 'pdf' in proc.stderr)
        stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%y%m%d_%H%M');target=p/f'合成预约合同_v1_{stamp}.docx'
        args=SimpleNamespace(model=mp,word=word,pdf=p/'missing.pdf',ledger=p/'missing-ledger.json',reference=word,audit_dir=p/'release-audit',output=target)
        rejected=release_prd.release(args)
        case('局部/失败报告不允许复制交付',rejected['status']=='failed' and not target.exists())
        # Copier/dispatch units use an explicit validator stub; they do NOT
        # certify that this synthetic document passed complete product checks.
        report=dict(status='passed',errors=[],wordSha256=digest(word))
        with patch.object(release_prd,'evaluate',return_value=deepcopy(report)) as checker:
            release_prd.release(args)
            case('复制器调用验证器且保留实际字节',checker.call_count==1 and digest(target)==digest(word))
        failed=False
        with patch.object(release_prd,'evaluate',return_value=deepcopy(report)):
            try:release_prd.release(args)
            except FileExistsError:failed=True
        case('正式复制不覆盖历史文件',failed)
        word.write_bytes(word.read_bytes()+b'changed');args.output=p/f'另一个合成合同_v1_{stamp}.docx'
        failed=False
        with patch.object(release_prd,'evaluate',return_value=deepcopy(report)):
            try:release_prd.release(args)
            except ValueError:failed=True
        case('验收后候选变化拒绝交付',failed)
    return dict(status='passed',passed=len(cases),cases=cases,limits=['正向合同、分类和复制器单元测试；未声称用这些桩凭据验收真实产品。完整实际PRD验收需另轮执行。'])
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
