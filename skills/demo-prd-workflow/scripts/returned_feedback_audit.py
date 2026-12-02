"""Discover returned/raised text candidates for caller-chain review, not automatic UI claims."""
from pathlib import Path
from hashlib import sha256
import re,json,argparse
from feedback_source_audit import LITERAL,COMMENT
PATTERN=re.compile(r'\b(?:(?P<raise>throw\s+(?:new\s+)?(?:Error|TypeError|RangeError)\s*\()|(?P<return>return\s+))')
def discover(root,files):
 root=Path(root).resolve();hits=[]
 for f in files:
  p=(root/f).resolve()
  if not p.is_relative_to(root):raise ValueError('source outside baseline')
  raw=p.read_bytes();s=raw.decode('utf-8-sig');off=0
  for no,line in enumerate(s.splitlines(keepends=True),1):
   if not COMMENT.match(line):
    for m in PATTERN.finditer(line):
     rest=s[off+m.end():].lstrip();lit=LITERAL.match(rest)
     if not lit or not lit.group('t'):continue
     hits.append(dict(id=f'{f}:{no}:{m.start()+1}',path=f,line=no,column=m.start()+1,kind='raised' if m.group('raise') else 'returned',text=lit.group('t'),dynamic='${' in lit.group('t'),sha256=sha256(raw).hexdigest(),requiresCallerReview=True))
   off+=len(line)
 return hits
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('--files',type=Path,required=True);a=p.parse_args();print(json.dumps(discover(a.root,json.loads(a.files.read_text())),ensure_ascii=False,indent=2))


def audit(inventory, model):
    """Check every returned/raised candidate and require local UI evidence for reachable feedback."""
    errors, pending = [], []
    def check(ok, code, **kw):
        if not ok: errors.append(dict(code=code, **kw))
        return ok
    plan=inventory.get('returnedFeedback')
    if not check(isinstance(plan,dict),'returned_manifest_required'):return dict(errors=errors,pending=pending)
    sources=plan.get('sources',{})
    try: originals={r['id']:r for r in discover(sources['root'],sources['files'])}
    except (OSError,KeyError,ValueError) as exc:return dict(errors=[dict(code='returned_scan_failed',detail=str(exc))],pending=[])
    rows={}
    for row in plan.get('reviews',[]):
        if check(row.get('id') in originals and row['id'] not in rows,'returned_unique_review',id=row.get('id')):rows[row['id']]=row
    check(set(rows)==set(originals),'returned_review_covers_source',missing=sorted(set(originals)-set(rows)))
    cases={c['id']:c for c in inventory.get('interfaceVariants',{}).get('cases',[])}
    bindings={c['caseId']:c for c in model.get('interfaceVariantBindings',[])}
    for ident,row in rows.items():
        source=originals[ident];check(source['sha256']==row.get('sha256'),'returned_source_changed',id=ident)
        kind=row.get('classification');check(kind in ('normal','guard','fault','excluded','internal','unverified'),'returned_classification',id=ident)
        check(bool(row.get('reason')),'returned_reason',id=ident)
        proof=row.get('callerEvidence',{})
        try:
            path=(Path(sources['root'])/proof['path']).resolve();raw=path.read_bytes()
            valid=path.is_relative_to(Path(sources['root']).resolve()) and sha256(raw).hexdigest()==proof.get('sha256') and bool(proof.get('contains')) and proof['contains'].encode() in raw
        except (KeyError,OSError,TypeError): valid=False
        check(valid,'returned_current_caller_evidence',id=ident)
        if kind=='normal':
            ids=row.get('caseIds',[]);check(bool(ids),'returned_normal_has_local_cases',id=ident)
            for cid in ids:
                case=cases.get(cid,{});bound=bindings.get(cid,{})
                check(case.get('status')=='observed' and bool(case.get('visualReview',{}).get('method')) and bool(bound.get('figureIds')),'returned_normal_has_visible_capture',id=ident,caseId=cid)
                check(bound.get('ownerId')==row.get('ownerKey') and bool(bound.get('itemIds')),'returned_local_word_owner',id=ident,caseId=cid)
                check(bool(row.get('verbatim')) and all(v in case.get('requiredText',[]) for v in row.get('verbatim',[])),'returned_verbatim',id=ident,caseId=cid)
        elif kind=='unverified':
            pending.append(dict(code='returned_caller_or_capture_unverified',id=ident,reason=row.get('reason')))
        elif kind=='fault':
            check(bool(row.get('testLimit')),'returned_fault_limit',id=ident)
    return dict(errors=errors,pending=pending,candidates=len(originals))
