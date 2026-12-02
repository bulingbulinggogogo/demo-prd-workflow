"""Test the generic review contract with a small account directory fixture."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from feedback_followup_audit import assess
from feedback_source_audit import audit as source_audit, discover


def run():
    results=[]
    with TemporaryDirectory() as temp:
        root=Path(temp); code=root/'app.js'; picture=root/'visible.png'
        code.write_text('openDialog("Remove record", body, footer);\n'
                        'toast("A saved attachment was unavailable.");\n'
                        'function old(){toast("Legacy notice.")}\n'
                        'const displayTitle = firstQuestion;\n')
        picture.write_bytes(b'fixture photo bytes')
        original=discover(root,['app.js'])
        button, missing, old=original
        origins={r['id']:r for r in original}
        key=button['id']
        digest=sha256(picture.read_bytes()).hexdigest()
        witness=dict(path=str(code),sha256=sha256(code.read_bytes()).hexdigest(),contains='displayTitle = firstQuestion')
        decisions={button['id']:dict(id=button['id'],sha256=button['sha256'],status='included',
                    requiredCapture=True,ownerKey='row',caseIds=['normal'],condition='remove',
                    verbatim=['Remove this item?'],displayRewrite={**witness,'sourceLiteral':'Remove record','reason':'Uses actual question.'}),
                   missing['id']:dict(id=missing['id'],sha256=missing['sha256'],status='included',
                    requiredCapture=True,ownerKey='row',caseIds=['fault'],condition='missing attachment',
                    verbatim=['A saved attachment was unavailable.']),
                   old['id']:dict(id=old['id'],sha256=old['sha256'],status='excluded',reason='Unused fallback')}
        cases={}
        variants={}
        records=[]
        for sourceId,cid,mode,fid,text in ((key,'normal','normal','F1','Remove this item?'),
                                          (missing['id'],'fault','isolated_fault','F2','A saved attachment was unavailable.')):
            cases[cid]=dict(id=cid,status='observed',requiredText=[text],rawSha256=digest,
                     visualReview=dict(status='visible',visibleText=text,renderedText=text,rawImageChecked=True,reviewer='fixture',method='observed'))
            variants[cid]=dict(caseId=cid,ownerId='M1',figureIds=[fid])
            records.append(dict(sourceId=sourceId,outcome='observed' if mode=='normal' else mode,
                    sourceWitness=witness,normalPath='open through current buttons',reason='actual check',
                    observations=[dict(caseId=cid,figureId=fid,sha256=digest,visibleText=text,renderedText=text,
                     mode=mode,steps='take current action',fixtureBoundary='A disposable local asset is missing.' if mode=='isolated_fault' else None)]))
        records.append(dict(sourceId=old['id'],outcome='no_normal_entry',reason='Unused fallback',normalPath='current list',sourceWitness=witness))
        plan=dict(basis='Frozen at start',targetIds=list(origins),reviews=records)
        figures={k:dict(figureId=k,rawPath=str(picture)) for k in ('F1','F2')}
        def verify(label,check):
            assert check,label
            results.append(label)
        verify('All reviewed outcomes resolve',assess(plan,origins,decisions,cases,variants,figures)==([],[]))
        def negative(label,index,field,value,expected):
            edited=deepcopy(plan)
            edited['reviews'][index][field]=value
            errors,_=assess(edited,origins,decisions,cases,variants,figures)
            verify(label,expected in {e['code'] for e in errors})
        negative('Sidelined target is detected',2,'sourceId','bogus','feedback_followup_target_has_trace')
        negative('Normal route requires a receipt',0,'observations',[],'feedback_followup_receipt_required')
        negative('Wrong text cannot certify underlying raw photo',0,'observations',
                 [{**records[0]['observations'][0],'renderedText':'Something else.'}],'feedback_followup_observation_matches_visible_copy')
        negative('Fault is not counted as normal',1,'observations',
                 [{**records[1]['observations'][0],'mode':'normal'}],'feedback_followup_reproduction_mode')
        negative('Fault records the arrangement',1,'observations',
                 [{**records[1]['observations'][0],'fixtureBoundary':None}],'feedback_followup_fault_fixture_boundary')
        negative('An unrelated figure cannot be reused',0,'observations',
                 [{**records[0]['observations'][0],'figureId':'F2'}],'feedback_followup_photo_matches_local_case')
        negative('A legacy dialog cannot borrow the current capture',2,'observations',
                 records[0]['observations'],'feedback_followup_no_false_popup_capture')
        model=dict(schemaVersion='0.3.12',chapters=[dict(pages=[dict(modules=[dict(interfaceKey='row',id='M1')])])],
                   figures=list(figures.values()),interfaceVariantBindings=list(variants.values()))
        inventory=dict(feedbackEvidence=dict(sources=dict(root=str(root),files=['app.js'],basis='active source'),
                    dispositions=list(decisions.values()),followup=plan),interfaceVariants=dict(cases=list(cases.values())))
        verify('Displayed title may differ when passing runtime evidence',not source_audit(inventory,model)['errors'])
        no_transcript=deepcopy(inventory)
        del no_transcript['interfaceVariants']['cases'][0]['visualReview']['renderedText']
        verify('A rendered rewrite needs the actual displayed transcript',
               any(e['code']=='feedback_display_rewrite_exact_visible_copy_missing' for e in source_audit(no_transcript,model)['errors']))
        wrong_transcript=deepcopy(inventory)
        wrong_transcript['interfaceVariants']['cases'][0]['visualReview']['renderedText']='Remove record'
        verify('The source parameter cannot certify different displayed text',
               any(e['code']=='feedback_display_rewrite_exact_visible_copy_missing' for e in source_audit(wrong_transcript,model)['errors']))

        decisions[key]['displayRewrite']['sourceLiteral']='incorrect'
        verify('Changed launch copy requires valid proof',any(e['code']=='feedback_display_rewrite_source_missing' for e in source_audit(inventory,model)['errors']))
    print(json.dumps({'passed':len(results),'cases':results},ensure_ascii=False))


if __name__=='__main__':
    run()
