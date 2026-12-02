"""Dispatcher orchestration tests with explicit stubs, not product acceptance."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from unittest.mock import patch
from copy import deepcopy
from types import SimpleNamespace
from docx import Document
from pypdf import PdfWriter
from final_acceptance import evaluate
from requirements_contract import digest
import json

TARGETS={
 'navigation':'navigation_structure_audit.run',
 'editorial':'presentation_editorial_audit.run',
 'coverage':'independent_coverage_audit.run',
 'word':'docx_structure_contract_audit.audit',
 'captions':'rendered_caption_audit.audit',
 'renderedText':'rendered_text_audit.audit',
 'ratios':'docx_image_ratio_audit.audit'}

def run():
 cases=[]
 def check(label,ok):
  assert ok,label
  cases.append(label)
 with TemporaryDirectory() as root:
  p=Path(root);word=p/'fixture.docx';Document().save(word)
  pdf=p/'fixture.pdf';writer=PdfWriter();writer.add_blank_page(width=500,height=700)
  with pdf.open('wb') as f:writer.write(f)
  paths={n:p/(n+'.json') for n in ('model','run','inventory','ledger')}
  model=dict(schemaVersion='0.3.12',deliveryScope=dict(artifactType='full_prd'),coverageInventory='inventory.json',freshRun='run.json')
  paths['model'].write_text(json.dumps(model));paths['inventory'].write_text(json.dumps(dict(authoringMode='fresh')))
  paths['ledger'].write_text('{}')
  receipt=dict(finalReview=dict(pdfSha256=digest(pdf),pageCount=1))
  paths['run'].write_text(json.dumps(receipt))
  def execute(fail=None,pending=None,semantic=None,fresh=None,ready=None,requirement=None,side_effect=None):
   calls={}
   with ExitStack() as stack:
    stack.enter_context(patch('final_acceptance.requirements_audit',return_value=requirement or []))
    stack.enter_context(patch('docx_structure_contract_audit.validate_model'))
    for name,target in TARGETS.items():
     result=dict(status='failed' if name==fail else 'passed',errors=[])
     if name==pending:result['pending']=['not_checked']
     if side_effect and name==side_effect:
      def mutate(*a,**kw):paths['ledger'].write_text('{"changed":true}');return dict(status='passed',errors=[])
      calls[name]=stack.enter_context(patch(target,side_effect=mutate))
     else:calls[name]=stack.enter_context(patch(target,return_value=result))
    calls['semantics']=stack.enter_context(patch('semantic_release_audit.audit',return_value=semantic or []))
    calls['fresh']=stack.enter_context(patch('fresh_run_audit.audit',return_value=fresh or []))
    calls['readiness']=stack.enter_context(patch('release_readiness.audit',return_value=ready or []))
    result=evaluate(paths['model'],word,pdf,paths['ledger'],word,p/'reports')
   return result,calls
  result,calls=execute()
  check('完整调度正向调用全部八类检查及fresh/readiness',result['status']=='passed' and all(c.call_count==1 for c in calls.values()))
  check('当前检查报告落盘且绑定成品',len(result['gateReports'])==8 and all(Path(r['path']).is_file() and r['wordSha256']==digest(word) for r in result['gateReports'].values()))
  for name in TARGETS:
   result,_=execute(fail=name)
   check(name+'失败不能正式放行',result['status']=='failed' and any(e.get('detail')==name for e in result['errors']))
  result,_=execute(pending='captions');check('待验项不能冒充通过',result['status']=='failed')
  for name,key in [('语义复核','semantic'),('独立作者与逐页回执','fresh'),('最终就绪','ready'),('稳定要求','requirement')]:
   result,_=execute(**{key:[dict(code='synthetic_failure')]})
   check(name+'失败不能放行',result['status']=='failed')
  trial=deepcopy(receipt);trial['finalReview']['pageCount']=2;paths['run'].write_text(json.dumps(trial))
  result,_=execute();check('声称pageCount与实际PDF不符拒绝',any(e['code']=='release_actual_page_count' for e in result['errors']))
  trial['finalReview'].update(pageCount=1,pdfSha256='0'*64);paths['run'].write_text(json.dumps(trial))
  result,_=execute();check('替换PDF后旧回执拒绝',any(e['code']=='release_render_pdf_identity' for e in result['errors']))
  paths['run'].write_text(json.dumps(receipt))
  result,_=execute(side_effect='ratios');check('验收期间输入变化被拒绝',any(e['code']=='release_input_changed_during_acceptance' for e in result['errors']))
  trial=deepcopy(model);trial['schemaVersion']='0.3.1';paths['model'].write_text(json.dumps(trial))
  result,_=execute();check('降低模型版本不能跳过新增检查',any(e['code']=='release_current_model_schema_required' for e in result['errors']))
 return dict(status='passed',passed=len(cases),cases=cases,limits=['使用显式桩检验调度与拒绝路径；真实检查器由各自回归验证，本测试不是完整真实PRD验收。'])
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
