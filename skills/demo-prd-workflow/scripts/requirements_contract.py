"""Validate two independent reads of the stable requirements; not semantic proof."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime
import json,re

def digest(path):return sha256(Path(path).read_bytes()).hexdigest()
def load_manifest(reference_root=None):
    base=Path(reference_root) if reference_root else Path(__file__).resolve().parents[1]/'references'
    manifest=json.loads((base/'requirements-manifest.json').read_text())
    document=base/manifest['document']
    if digest(document)!=manifest['sha256']:raise ValueError('stable_requirements_document_changed')
    raw=document.read_text()
    entries=[]
    for match in re.finditer(r'^### (R\d{2}) (.+)\n\n要求：(.+)\n\n通过标准：(.+)$',raw,re.M):
        entries.append(dict(zip(('id','title','requirement','acceptance'),match.groups())))
    if entries!=manifest.get('requirements') or len(entries)!=37 or len({r['id'] for r in entries})!=37:
        raise ValueError('stable_requirements_manifest_does_not_match_full_document')
    return manifest,document

def proof_ok(proof,base):
    try:return digest(base/proof['path'])==proof['sha256'] and bool(proof.get('locator')) and bool(proof.get('finding'))
    except (OSError,KeyError,TypeError):return False

def timestamp(value):
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'));return d if d.tzinfo else None
    except (AttributeError,TypeError,ValueError):return None

def audit(run,base,phase='start',word=None):
    errors=[];base=Path(base)
    def need(ok,code,id=None):
        if not ok:errors.append(dict(code=code,id=id))
    try:manifest,document=load_manifest()
    except (OSError,KeyError,ValueError) as e:return [dict(code='requirements_baseline_invalid',detail=str(e))]
    ids=[e['id'] for e in manifest['requirements']]
    binding=run.get('requirements',{})
    need(binding.get('version')==manifest['version'] and binding.get('sha256')==manifest['sha256'],'requirements_version_and_hash')
    receipt=binding.get(phase,{})
    read=timestamp(receipt.get('readAt'));started=timestamp(run.get('startedAt'))
    need(receipt.get('runId')==run.get('runId') and bool(run.get('runId')) and read and started and read>=started,'requirements_current_read')
    need(receipt.get('taskPhase') in ('prd_authoring','prd_revision','prd_review','skill_repair','diagnosis','planning'),'requirements_task_phase')
    if receipt.get('taskPhase') in ('prd_authoring','prd_revision'):
        need('write_prd' in receipt.get('authorizedActions',[]),'requirements_current_authoring_authorized')
    if phase=='start' and run.get('authoringStartedAt'):
        authored=timestamp(run.get('authoringStartedAt'))
        need(read and authored and read<=authored,'requirements_read_before_authoring')
    rows=receipt.get('records',[]);actual=[r.get('id') for r in rows]
    need(len(actual)==len(set(actual)) and set(actual)==set(ids),'requirements_all_ids_exact')
    first={r.get('id'):r for r in binding.get('start',{}).get('records',[])}
    for row in rows:
        rid=row.get('id');app=row.get('applicability')
        need(app in ('applicable','not_applicable') and bool(row.get('reason')),'requirements_applicability_reason',rid)
        need(bool(row.get('skillLocation')) and bool(row.get('method')),'requirements_execution_method',rid)
        if phase=='start':need(row.get('status')=='planned','requirements_start_plan',rid)
        else:
            need(row.get('status')==('passed' if app=='applicable' else 'not_applicable'),'requirements_final_no_pending',rid)
            need(rid in first and first[rid].get('applicability')==app,'requirements_scope_unchanged',rid)
            need(bool(row.get('evidence')) and all(proof_ok(p,base) for p in row.get('evidence',[])),'requirements_actual_evidence',rid)
    if phase=='final':
        first_read=timestamp(binding.get('start',{}).get('readAt'))
        need(read and first_read and read>first_read,'requirements_read_again_at_final')
        need(receipt.get('taskPhase') in ('prd_authoring','prd_revision','prd_review'),'requirements_final_prd_phase')
        need(word and receipt.get('wordSha256')==digest(word),'requirements_final_word_identity')
    return errors

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--phase',choices=['start','final'],default='start');p.add_argument('--word',type=Path);a=p.parse_args()
    run=json.loads(a.run.read_text());errors=audit(run,a.run.parent,a.phase,a.word)
    print(json.dumps(dict(status='passed' if not errors else 'failed',errors=errors),ensure_ascii=False,indent=2));raise SystemExit(bool(errors))
