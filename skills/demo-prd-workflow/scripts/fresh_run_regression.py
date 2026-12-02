from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from fresh_run_audit import audit,digest
from PIL import Image
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

def run():
    with TemporaryDirectory() as d:
        p=Path(d)/'source.txt';p.write_text('预约提交后进入付款，付款后回预约列表')
        ref={'path':str(p),'sha256':digest(p)}
        screenshot=Path(d)/'synthetic-test-state.png'
        Image.new('RGB',(64,64),'white').save(screenshot)
        shot={'path':str(screenshot),'sha256':digest(screenshot)}
        v={'runId':'reservation-run','startedAt':'2026-01-01T00:00:00Z','censusFrozenAt':'2026-01-01T01:00:00Z',
           'authoringStartedAt':'2026-01-01T02:00:00Z','authorInputs':[dict(ref,role='original_source')],
           'sourceCensus':[dict(ref,id='S1',locator='line 1',finding='提交后付款')],
           'sourceFactDecisions':[{'id':'S1','disposition':'product_rule','reason':'当前页面提交后的行为'}],
            'runtimeEvidence':[dict(shot,id='E1',runId='reservation-run',capturedAt='2026-01-01T00:30:00Z',
                                   stateReview={'status':'matched','expected':'预约付款','observed':'预约付款','reviewedAt':'2026-01-01T00:31:00Z','basis':'image_pixels','visible':True,'region':'synthetic fixture only'})],
           'surfaces':[{'id':'FORM','label':'预约表单','sourceIds':['S1']},{'id':'PAY_PAGE','label':'付款','sourceIds':['S1']}],
           'expectedActionIds':['SUBMIT','PAY'],'actions':[
              {'id':'SUBMIT','owner':'FORM','label':'提交','sourceIds':['S1'],'expectedOutcomeIds':['PAYMENT'],
               'outcomes':[{'id':'PAYMENT','condition':'校验通过','result':'进入付款','targetSurfaceId':'PAY_PAGE',
                            'nextActionIds':['PAY'],'context':'本次预约','returnBehavior':'取消回表单',
                            'normalReachable':True,'status':'verified','runtimeEvidenceIds':['E1'],
                            'wordBindings':[{'anchor':'R1','ownerAnchor':'FORM_ROW','requiredTerms':['付款']}]}]},
              {'id':'PAY','owner':'PAY_PAGE','label':'付款','sourceIds':['S1'],'expectedOutcomeIds':['DONE'],
               'outcomes':[{'id':'DONE','condition':'付款成功','result':'回预约列表','terminalReason':'完成事务并返回源列表',
                            'normalReachable':True,'status':'verified','runtimeEvidenceIds':['E1'],
                            'wordBindings':[{'anchor':'R2','ownerAnchor':'PAY_ROW','requiredTerms':['预约列表']}]}]}],
           'expectedRuleIds':['R1'],'expectedFeedbackIds':['H1'],
           'feedbackReview':[{'id':'H1','status':'verified','cause':'后续遗漏','skillFix':'递归图','sourceEvidence':['S1'],'wordEvidence':[{'anchor':'R1','ownerAnchor':'FORM_ROW','requiredTerms':['付款']}]}]}
        m={'freshRuleBindings':[{'itemId':'R1','sourceIds':['S1']}]}
        assert not audit(v,m),audit(v,m)
        assert 'source_rule_lost_in_authoring' in {e['code'] for e in audit(v,{'freshRuleBindings':[]})}
        lost=deepcopy(v);lost['sourceFactDecisions']=[]
        assert 'source_fact_decisions_complete' in {e['code'] for e in audit(lost,m)}
        review=deepcopy(v);review['deliveryStatus']='review_draft'
        review['feedbackReview'][0].update(status='pending',wordEvidence=[])
        assert not audit(review,m),audit(review,m)
        assert 'review_draft_cannot_be_delivered' in {e['code'] for e in audit(review,m,phase='final')}
        delivery=deepcopy(v);delivery['feedbackReview'][0].update(targetKind='delivery',wordEvidence=[],auditEvidence=[dict(ref,finding='file naming inspected')])
        assert not audit(delivery,m),audit(delivery,m)
        delivery['feedbackReview'][0]['auditEvidence']=[]
        assert 'feedback_non_product_has_actual_evidence' in {e['code'] for e in audit(delivery,m)}
        choices=deepcopy(v)
        choices['choiceInventories']=[{'id':'PAYMENT_METHOD','sourceIds':['S1'],'expectedValues':['预约付款'],
            'variants':[{'value':'预约付款','outcomeIds':['PAYMENT'],'normalReachable':True}]}]
        assert not audit(choices,m),audit(choices,m)
        for code,mutate in [
            ('structural_choice_values_complete',lambda x:x['choiceInventories'][0]['variants'].clear()),
            ('structural_choice_outcome_registered',lambda x:x['choiceInventories'][0]['variants'][0].update(outcomeIds=['MISSING'])),
            ('structural_choice_not_excluded_by_navigation',lambda x:x['actions'][0]['outcomes'][0].update(normalReachable=False))]:
            bad=deepcopy(choices);mutate(bad)
            assert code in {e['code'] for e in audit(bad,m)},code
        cases=[
         ('historical_content_not_author_input',lambda x:x['authorInputs'][0].update(role='old_model')),
         ('census_precedes_authoring',lambda x:x.update(authoringStartedAt='2025-01-01T00:00:00Z')),
         ('runtime_evidence_is_current_run',lambda x:x['runtimeEvidence'][0].update(runId='old-run')),
         ('frozen_action_set_complete',lambda x:x['actions'].pop()),
         ('action_outcomes_complete',lambda x:x['actions'][0]['outcomes'].clear()),
         ('continuation_recursively_inventoried',lambda x:x['actions'][0]['outcomes'][0].update(nextActionIds=[])),
         ('entry_context_and_return',lambda x:x['actions'][0]['outcomes'][0].pop('context')),
         ('reachable_outcome_has_capture',lambda x:x['actions'][0]['outcomes'][0].update(runtimeEvidenceIds=[])),
         ('outcome_word_bindings_required',lambda x:x['feedbackReview'][0].pop('wordEvidence')),
        ]
        for code,mutation in cases:
            copy=deepcopy(v);mutation(copy)
            assert code in {e['code'] for e in audit(copy,m)},code
        assert 'every_fresh_rule_has_binding' in {e['code'] for e in audit(v,{'freshRuleBindings':[]})}
        extra=[
          ('action_ids_unique',lambda x:x['actions'].append(deepcopy(x['actions'][0]))),
          ('action_outcomes_complete',lambda x:x['actions'][0]['outcomes'].append(deepcopy(x['actions'][0]['outcomes'][0]))),
          ('continuation_target_exists',lambda x:x['actions'][0]['outcomes'][0].update(targetSurfaceId='MISSING')),
          ('continuation_actions_belong_to_target',lambda x:x['actions'][0]['outcomes'][0].update(nextActionIds=['SUBMIT'])),
          ('captured_state_visually_reviewed',lambda x:x['runtimeEvidence'][0]['stateReview'].update(status='pending')),
          ('captured_state_visible_in_image',lambda x:x['runtimeEvidence'][0]['stateReview'].update(basis='dom_text')),
          ('captured_state_visible_in_image',lambda x:x['runtimeEvidence'][0]['stateReview'].update(visible=False)),
          ('runtime_evidence_is_real_image_file',lambda x:x['runtimeEvidence'][0].update(ref)),
          ('runtime_evidence_is_current_run',lambda x:x['runtimeEvidence'][0].update(capturedAt='2026-01-01T00:30:00')),
          ('historical_feedback_current_sources',lambda x:x['feedbackReview'][0].update(sourceEvidence=['OLD'])),
        ]
        for code,mutation in extra:
            copy=deepcopy(v);mutation(copy)
            assert code in {e['code'] for e in audit(copy,m)},code
        cycle=deepcopy(v);edge=cycle['actions'][1]['outcomes'][0]
        edge.pop('terminalReason');edge.update(targetSurfaceId='FORM',nextActionIds=['SUBMIT'],context='重试',returnBehavior='再填表')
        assert 'continuation_reaches_explicit_terminal' in {e['code'] for e in audit(cycle,m)}
        # Check actual physical ownership, not a matching phrase elsewhere in Word.
        doc=Document();table=doc.add_table(rows=2,cols=3)
        def mark(paragraph,name):
            b=OxmlElement('w:bookmarkStart');b.set(qn('w:name'),name);b.set(qn('w:id'),str(len(list(doc._element.iter(qn('w:bookmarkStart'))))+1));paragraph._p.append(b)
        for row,owner,anchor,body in [(table.rows[0],'FORM_ROW','R1','提交后进入付款'),(table.rows[1],'PAY_ROW','R2','付款成功回预约列表')]:
            row.cells[0].text=owner;mark(row.cells[0].paragraphs[0],owner)
            row.cells[2].text=body;mark(row.cells[2].paragraphs[0],anchor)
        word=Path(d)/'generic-fixture.docx';doc.save(word)
        ready=deepcopy(v);ready['feedbackReview'][0]['status']='ready'
        assert not audit(ready,m,word,phase='output'),audit(ready,m,word,phase='output')
        assert 'historical_feedback_closed_in_skill_and_word' in {e['code'] for e in audit(ready,m,word,phase='final')}
        v['finalReview']={'docxSha256':digest(word),'pageCount':1,'renderedPages':[dict(shot,page=1,status='reviewed',finding='synthetic fixture only',reviewedAt='2026-01-01T03:00:00Z')]}
        assert not audit(v,m,word),audit(v,m,word)
        bad=deepcopy(v);bad['actions'][0]['outcomes'][0]['wordBindings'][0]['ownerAnchor']='PAY_ROW'
        assert 'outcome_in_actual_owner_row' in {e['code'] for e in audit(bad,m,word)}
        bad=deepcopy(v);bad['feedbackReview'][0]['wordEvidence'][0]['requiredTerms']=['不存在的后续页面']
        assert 'outcome_in_actual_word_at_owner' in {e['code'] for e in audit(bad,m,word)}
        bad=deepcopy(v);bad['finalReview']['renderedPages']=[]
        assert 'every_rendered_page_reviewed' in {e['code'] for e in audit(bad,m,word)}
        bad=deepcopy(v);bad['finalReview']['docxSha256']='0'*64
        assert 'final_review_matches_actual_word' in {e['code'] for e in audit(bad,m,word)}
        return len(cases)+2+len(extra)+12
if __name__=='__main__': print(str(run())+' fresh-run and continuation regressions passed')
