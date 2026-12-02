"""The sole supported formal delivery path. Re-audit, then copy without overwriting."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime
from zoneinfo import ZoneInfo
import json,re
from final_acceptance import evaluate

def release(args):
    # Deliberately no public copier taking a caller-supplied passed report.
    r=evaluate(args.model,args.word,args.pdf,args.ledger,args.reference,args.audit_dir)
    if r.get('status')!='passed' or r.get('errors'):return r
    for key,path in [('model',args.model),('pdf',args.pdf),('ledger',args.ledger),('reference',args.reference)]:
        expected=r.get(key+'Sha256')
        if expected and sha256(Path(path).read_bytes()).hexdigest()!=expected:raise ValueError('input_changed_after_acceptance_'+key)
    data=Path(args.word).read_bytes()
    if sha256(data).hexdigest()!=r.get('wordSha256'):raise ValueError('candidate_changed_after_acceptance')
    target=Path(args.output)
    if not target.parent.is_dir():raise ValueError('confirmed_output_directory_required')
    if any(c in target.name for c in '\\:*?"<>|'):raise ValueError('invalid_delivery_filename')
    stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%y%m%d_%H%M')
    if not re.fullmatch(r'.+_v\d+(?:\.\d+)*_'+stamp+r'\.docx',target.name):raise ValueError('delivery_name_version_and_actual_time_required')
    permit=target.with_suffix('.release.json')
    if target.exists() or permit.exists():raise FileExistsError('delivery_or_receipt_exists')
    with target.open('xb') as f:f.write(data)
    if sha256(target.read_bytes()).hexdigest()!=r['wordSha256']:raise ValueError('delivery_copy_identity')
    r['deliveryPath']=str(target.resolve());r['deliveryStatus']='formally_delivered'
    # Permit is an audit receipt, never accepted as input to a later release.
    with permit.open('x') as f:json.dump(r,f,ensure_ascii=False,indent=2)
    r['receipt']=str(permit);return r
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    for name in ['model','word','pdf','ledger','reference','audit-dir','output']:p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    try:r=release(a)
    except (OSError,ValueError,KeyError) as e:r=dict(status='failed',errors=[dict(code='release_refused',detail=str(e))])
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(r['status']!='passed')
