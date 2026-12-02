"""Recompute complete acceptance on the exact candidate; never trust pass flags alone."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime
from zoneinfo import ZoneInfo
import json
from requirements_contract import audit as requirements_audit, digest

def evaluate(model_path,word,pdf,ledger_path,reference,out):
    model_path=Path(model_path).resolve();word=Path(word).resolve();out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    errors=[];reports={};base=model_path.parent
    def need(ok,code,detail=None):
        if not ok:errors.append(dict(code=code,detail=detail))
    try:
        model=json.loads(model_path.read_text())
        need(model.get('schemaVersion')=='0.3.12','release_current_model_schema_required')
        need(model.get('deliveryScope',{}).get('artifactType') in ('full_prd','scoped_prd'),'release_scope_explicit')
        for key in ['coverageInventory','freshRun']:need(bool(model.get(key)),'release_input_required',key)
        if errors:return dict(status='failed',errors=errors)
        inv_path=(base/model['coverageInventory']).resolve();run_path=(base/model['freshRun']).resolve()
        inventory=json.loads(inv_path.read_text());run=json.loads(run_path.read_text());ledger=json.loads(Path(ledger_path).read_text())
        inputs=dict(model=model_path,run=run_path,inventory=inv_path,word=word,pdf=Path(pdf),ledger=Path(ledger_path),reference=Path(reference))
        input_hashes={name:digest(path) for name,path in inputs.items()}
        # Receipts use model-directory-relative paths, documented in invocation contract.
        need(inventory.get('authoringMode')=='fresh','release_independent_authoring_required')
        need(run.get('deliveryStatus')!='review_draft','release_run_not_final')
        errors+=requirements_audit(run,base,'start')+requirements_audit(run,base,'final',word)
        from docx_structure_contract_audit import validate_model
        validate_model(model)
        from navigation_structure_audit import run as navigation
        from presentation_editorial_audit import run as editorial
        from independent_coverage_audit import run as coverage
        from docx_structure_contract_audit import audit as word_audit
        from rendered_caption_audit import audit as captions
        from rendered_text_audit import audit as text
        from docx_image_ratio_audit import audit as ratio
        from semantic_release_audit import audit as semantic
        from fresh_run_audit import audit as fresh
        from release_readiness import audit as readiness
        reports['navigation']=navigation(inv_path,model_path,word)
        reports['editorial']=editorial(inv_path,model_path,word)
        reports['coverage']=coverage(inv_path,model_path,word,Path(ledger_path))
        reports['word']=word_audit(model,word,base,Path(ledger_path),Path(reference),model_path=model_path)
        reports['captions']=captions(Path(pdf),Path(ledger_path),word)
        reports['renderedText']=text(word,Path(pdf))
        reports['ratios']=ratio(word)
        reports['semantics']={'status':'passed','errors':semantic(run,model,inventory,base,ledger)}
        if reports['semantics']['errors']:reports['semantics']['status']='failed'
        current={};wh=digest(word)
        for name,report in reports.items():
            passed=report.get('status')=='passed' if 'status' in report else report.get('passed') is True
            need(passed and not report.get('errors') and not report.get('pending'),'release_actual_gate_failed',name)
            file=out/(name+'.json');file.write_text(json.dumps(report,ensure_ascii=False,indent=2))
            current[name]=dict(path=str(file),sha256=digest(file),wordSha256=wh)
        run.setdefault('finalReview',{})['gateReports']=current
        # Fresh audit validates actual Word anchors and every page receipt, not a pageCount flag.
        errors+=fresh(run,model,word,phase='final')
        errors+=readiness(run,model,inventory,base,word,final=True)
        need(run.get('finalReview',{}).get('pdfSha256')==digest(pdf),'release_render_pdf_identity')
        from pypdf import PdfReader
        need(run.get('finalReview',{}).get('pageCount')==len(PdfReader(pdf).pages),'release_actual_page_count')
        for name,path in inputs.items():need(digest(path)==input_hashes[name],'release_input_changed_during_acceptance',name)
        return dict(status='passed' if not errors else 'failed',errors=errors,wordSha256=wh,
                    modelSha256=digest(model_path),runSha256=digest(run_path),inventorySha256=digest(inv_path),
                    pdfSha256=digest(pdf),ledgerSha256=digest(ledger_path),referenceSha256=digest(reference),
                    checkedAt=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),gateReports=current,
                    limits=['记录与指纹检查不替代来源穷尽、产品语义及真实像素审阅。','此报告不是可复用发布权限；正式复制必须由release_prd重新执行。'])
    except (OSError,ValueError,KeyError,TypeError,AttributeError,ImportError) as e:
        return dict(status='failed',errors=errors+[dict(code='release_input_or_contract_invalid',detail=str(e))])

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True);p.add_argument('--word',type=Path,required=True);p.add_argument('--pdf',type=Path,required=True);p.add_argument('--ledger',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    r=evaluate(a.model,a.word,a.pdf,a.ledger,a.reference,a.output_dir)
    (a.output_dir/'final-acceptance.json').write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(r['status']!='passed')
