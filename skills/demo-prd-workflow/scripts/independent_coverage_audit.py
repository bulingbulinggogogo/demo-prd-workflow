#!/usr/bin/env python3
"""Bind an independently frozen visible inventory to recursive PRD and actual Word.

The inventory is input, never inferred from figures/model. This checks records and
real files; source completeness and image semantics still need actual review.
"""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
from collections import Counter
from docx_structure_contract_audit import (
    audit as word_audit, validate_model, owners, resolve_path, output_path, now, crop_geometry,
)

def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def nonblank(v): return isinstance(v, str) and bool(v.strip())
def idlist(v): return isinstance(v,list) and all(nonblank(x) for x in v) and len(v)==len(set(v))

def run(inventory_path, model_path, docx_path=None, ledger_path=None):
    inventory_path=Path(inventory_path).resolve();model_path=Path(model_path).resolve()
    inventory=json.loads(inventory_path.read_text(encoding='utf-8'))
    if not isinstance(inventory,dict):raise ValueError('独立清单顶层必须为对象')
    model=json.loads(model_path.read_text(encoding='utf-8'));validate_model(model)
    errors=[];pending=[];checks=Counter();results=[];inputs={'inventory':digest(inventory_path),'model':digest(model_path)}
    def check(ok,code,**context):
        checks[code]+=1
        if not ok:errors.append({'code':code,**context})
        return bool(ok)
    def wait(code,**context):pending.append({'code':code,**context})
    def index(rows,kind):
        out={}
        check(isinstance(rows,list),'inventory_array',kind=kind)
        for row in rows if isinstance(rows,list) else []:
            if not check(isinstance(row,dict) and nonblank(row.get('id')),'inventory_identity',kind=kind):continue
            check(row['id'] not in out,'inventory_unique_id',kind=kind,id=row['id']);out[row['id']]=row
            check(row.get('disposition') in ('included','excluded','unverified'),'inventory_disposition',kind=kind,id=row['id'])
            check(idlist(row.get('sourceIds')) and bool(row.get('sourceIds')),'inventory_sources',kind=kind,id=row['id'])
            if row.get('disposition')!='included':check(nonblank(row.get('reason')),'range_reason',kind=kind,id=row['id'])
        return out
    check(inventory.get('schemaVersion')=='independent-coverage-v1','inventory_schema')
    check(nonblank(inventory.get('scope')),'inventory_scope')
    review=inventory.get('inventoryReview',{})
    if not isinstance(review,dict):raise ValueError('inventoryReview必须为对象')
    check(isinstance(review,dict) and nonblank(review.get('reviewer')) and nonblank(review.get('method')),'inventory_review_record')
    if review.get('status')!='verified':wait('independent_inventory_review_pending')
    check(review.get('status') in ('verified','pending'),'inventory_review_status')
    source_files=inventory.get('sourceFiles',[])
    checked_source_files={}
    check(isinstance(source_files,list) and bool(source_files),'source_files_nonempty')
    for source in source_files if isinstance(source_files,list) else []:
        try:
            path=resolve_path(source['path'],inventory_path.parent)
            actual=digest(path) if path.is_file() else None
            check(actual==source.get('sha256') and actual is not None,'baseline_source_hash',path=str(path))
            if actual is not None:checked_source_files[str(path)]=actual
        except (KeyError,OSError,TypeError) as e:check(False,'baseline_source_hash',error=str(e))
    surfaces=index(inventory.get('surfaces'),'surface');states=index(inventory.get('states'),'state');consequences=index(inventory.get('consequences',[]),'consequence')
    check(bool(surfaces),'surfaces_nonempty');check(bool(states),'states_nonempty')
    for sid,surface in surfaces.items():
        check(nonblank(surface.get('title')) and surface.get('kind') in ('page','dialog','drawer','region'),'surface_title_kind',id=sid)
    for sid,s in states.items():
        check(s.get('surfaceId') in surfaces,'state_surface_exists',id=sid)
        check(nonblank(s.get('trigger')) and nonblank(s.get('expectedVisible')),'state_observable_condition',id=sid)
        check(type(s.get('visibleChange')) is bool and type(s.get('overviewRequired',False)) is bool,'state_visual_flags',id=sid)
        check(idlist(s.get('distinctFrom',[])),'state_distinct_ids',id=sid)
        for other in s.get('distinctFrom',[]):check(other in states and other!=sid,'state_distinct_target',id=sid,target=other)
        if s.get('disposition')=='included':check(surfaces.get(s.get('surfaceId'),{}).get('disposition')=='included','state_scope_consistency',id=sid)
    for cid,c in consequences.items():
        check(c.get('surfaceId') in surfaces,'consequence_surface_exists',id=cid)
        check(nonblank(c.get('trigger')) and nonblank(c.get('description')),'consequence_condition_result',id=cid)
    editorial_report=None
    if model.get('schemaVersion') in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
        from presentation_editorial_audit import run as editorial_audit
        editorial_report=editorial_audit(inventory_path,model_path,docx_path)
        check(not editorial_report.get('errors'),'presentation_editorial_contract',errors=editorial_report.get('errors',[]))
        pending.extend(editorial_report.get('pending',[]))
    owner_map={x['id']:x for x in owners(model)};items={};item_owners={};refs={};ref_owners={}
    for owner in owner_map.values():
        for group in owner.get('groups',[]):
            for item in group.get('items',[]):items[item['itemId']]=item;item_owners[item['itemId']]=owner['id']
        for ref in owner.get('sharedRefs',[]):refs[ref['id']]=ref;ref_owners[ref['id']]=owner['id']
    figures={x['figureId']:x for x in model.get('figures',[])}
    bindings=model.get('coverageBindings',{})
    if not isinstance(bindings,dict):raise ValueError('coverageBindings必须为对象')
    check(isinstance(bindings,dict),'coverage_bindings_object')
    check(bindings.get('inventorySha256')==inputs['inventory'],'frozen_inventory_sha')
    if model.get('coverageInventory'):
        check(resolve_path(model['coverageInventory'],model_path.parent)==inventory_path,'inventory_path_matches')
    def bind_index(name,key,source_map):
        records=bindings.get(name,[]);out={}
        check(isinstance(records,list),'bindings_array',kind=name)
        for b in records if isinstance(records,list) else []:
            if not check(isinstance(b,dict) and nonblank(b.get(key)),'binding_identity',kind=name):continue
            identity=b[key];check(identity not in out,'binding_unique',kind=name,id=identity);out[identity]=b
            check(identity in source_map,'binding_registered',kind=name,id=identity)
            check(source_map.get(identity,{}).get('disposition')=='included','binding_included_only',kind=name,id=identity)
        for identity,s in source_map.items():
            if s.get('disposition')=='included':check(identity in out,'independent_entry_missing',kind=name,id=identity)
        return out
    sb=bind_index('surfaces','surfaceId',surfaces);tb=bind_index('states','stateId',states);cb=bind_index('consequences','consequenceId',consequences)
    identity_owners={}
    for sid,b in sb.items():
        entity=b.get('entityId');surface=surfaces.get(sid,{})
        check(entity in owner_map,'surface_named_owner_exists',surfaceId=sid,entityId=entity)
        if surface.get('requiresOwnIdentity'):
            check(entity not in identity_owners,'independent_container_swallowed',surfaceId=sid,entityId=entity,other=identity_owners.get(entity))
            identity_owners[entity]=sid
        parent=surface.get('overviewParentId',sid)
        check(parent in surfaces and surfaces[parent].get('disposition')=='included','overview_parent_registered',surfaceId=sid,parent=parent)
    descendants={}
    def collect_descendants(owner):
        result={owner['id']}
        for child in owner.get('pages',[])+owner.get('modules',[]):result|=collect_descendants(child)
        descendants[owner['id']]=result
        return result
    for chapter in model['chapters']:collect_descendants(chapter)
    figure_info={}
    def inspect_figure(fid,sid,full=False):
        f=figures.get(fid)
        if not check(f is not None,'state_figure_exists',stateId=sid,figureId=fid):return None
        if fid not in figure_info:
            try:
                path=resolve_path(f['path'],model_path.parent);raw=resolve_path(f.get('rawPath',f['path']),model_path.parent)
                check(path.is_file() and raw.is_file(),'capture_files_exist',figureId=fid)
                info={'path':str(path),'rawPath':str(raw),'imageSha256':digest(path),'rawSha256':digest(raw)}
                from PIL import Image
                with Image.open(path) as im:info['imageSize']=list(im.size);info['rgbSHA256']=hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()
                figure_info[fid]=info
            except (OSError,KeyError,ValueError) as e:
                check(False,'capture_readable',figureId=fid,error=str(e));figure_info[fid]={}
        info=figure_info[fid];r=f.get('evidenceReview',{})
        if f.get('cropPx') is not None:
            try:
                crop_geometry(f,*info.get('imageSize',[0,0]));check(not full,'cropped_figure_not_full_frame',figureId=fid,stateId=sid)
                check(info.get('imageSha256')==info.get('rawSha256'),'crop_original_bytes',figureId=fid)
            except ValueError as e:check(False,'crop_geometry',figureId=fid,error=str(e))
        if r.get('status')!='verified':wait('figure_review_pending',figureId=fid,stateId=sid)
        else:
            check(nonblank(r.get('reviewer')) and nonblank(r.get('method')),'figure_review_identity',figureId=fid)
            check(r.get('imageSha256')==info.get('imageSha256') and r.get('rawSha256')==info.get('rawSha256'),'figure_review_current_hash',figureId=fid)
            check(sid in r.get('verifiedStateIds',[]),'state_actually_reviewed',figureId=fid,stateId=sid)
            if full:check(sid in r.get('fullFrameStateIds',[]),'overview_full_frame_review',figureId=fid,stateId=sid)
        return info
    def body_binding(b,source,identity,owner_required=None):
        ids=b.get('itemIds',[]);check(idlist(ids),'binding_item_ids',id=identity)
        for item in ids:
            if check(item in items,'bound_item_exists',id=identity,itemId=item):
                check(bool(set(source.get('sourceIds',[]))&set(items[item].get('sourceIds',[]))),'bound_item_source_intersection',id=identity,itemId=item)
                if owner_required:check(item_owners[item]==owner_required,'bound_item_local_owner',id=identity,itemId=item,expectedOwner=owner_required)
        return ids
    for sid,b in tb.items():
        state=states.get(sid,{})
        if b.get('status','documented')=='pending':
            check(nonblank(b.get('reason')),'pending_reason',stateId=sid);wait('state_pending',stateId=sid,reason=b.get('reason'));continue
        check(b.get('status','documented')=='documented','state_binding_status',stateId=sid)
        its=body_binding(b,state,sid)
        summary_owners=b.get('summaryOwnerIds',[])
        if not check(idlist(summary_owners),'state_summary_owner_ids',stateId=sid):summary_owners=[]
        if summary_owners:check(model.get('schemaVersion') in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'),'state_summary_schema',stateId=sid)
        for owner_id in summary_owners:
            owner=owner_map.get(owner_id,{})
            if check(owner_id in owner_map,'state_summary_owner_exists',stateId=sid,ownerId=owner_id):
                check(owner.get('bodyMode')!='rules_only' and nonblank(owner.get('summary')),'state_summary_is_printed',stateId=sid,ownerId=owner_id)
                check(bool(set(state.get('sourceIds',[]))&set(owner.get('sourceIds',[]))),'state_summary_source_intersection',stateId=sid,ownerId=owner_id)
        check(bool(its or summary_owners) or nonblank(b.get('reason')),'state_body_or_reason',stateId=sid)
        fs=b.get('figureIds',[]);check(idlist(fs),'state_figure_ids',stateId=sid)
        if state.get('visibleChange'):check(bool(fs),'visible_state_needs_figure',stateId=sid)
        else:
            shares=b.get('sharesVisualWith',[])
            check(nonblank(b.get('reason')) and idlist(shares) and bool(shares),'equivalent_visual_reason',stateId=sid)
            for other in shares:check(other in states and other!=sid,'equivalent_state_registered',stateId=sid,other=other)
        surface=surfaces.get(state.get('surfaceId'),{});local_entity=sb.get(surface.get('id'),{}).get('entityId')
        used_owners=[o['id'] for o in owner_map.values() if set(fs)&set(o.get('figures',[]))]
        check(bool(used_owners) or not fs,'state_figures_actually_used',stateId=sid)
        detail_owners=descendants.get(local_entity,set())|{item_owners[i] for i in its if i in item_owners}|{o for o in summary_owners if o in owner_map}
        if fs:
            check(any(fid in owner_map[o].get('figures',[]) for fid in fs for o in detail_owners),'state_detail_in_own_surface',stateId=sid,entityId=local_entity,actionOwnerIds=sorted(detail_owners))
        for fid in fs:inspect_figure(fid,sid)
        of=b.get('overviewFigureIds',[]);check(idlist(of),'overview_figure_ids',stateId=sid)
        if state.get('overviewRequired'):
            parent=surface.get('overviewParentId',surface.get('id'));parent_entity=sb.get(parent,{}).get('entityId');owner=owner_map.get(parent_entity,{})
            check(bool(of),'required_parent_overview_missing',stateId=sid,parentEntity=parent_entity)
            for fid in of:
                check(fid in owner.get('figures',[]),'overview_figure_in_parent_row',stateId=sid,figureId=fid,parentEntity=parent_entity)
                inspect_figure(fid,sid,True)
        if state.get('requiresChangedValue'):
            proof=b.get('valueChangeProof',{})
            check(proof.get('beforeStateId') in states and nonblank(proof.get('field')) and nonblank(proof.get('before')) and nonblank(proof.get('after')) and proof.get('before')!=proof.get('after'),'visible_value_change_proof',stateId=sid)
            other=proof.get('beforeStateId')
            for fid in fs:
                for ofid in tb.get(other,{}).get('figureIds',[]):
                    if fid in figure_info and ofid in figure_info:check(figure_info[fid].get('rawSha256')!=figure_info[ofid].get('rawSha256'),'value_change_uses_different_capture',stateId=sid)
        results.append({'kind':'state','id':sid,'figureIds':fs,'overviewFigureIds':of,'itemIds':its,'summaryOwnerIds':summary_owners,'wordOwnerIds':used_owners})
    for sid,state in states.items():
        if state.get('disposition')!='included':continue
        for other in state.get('distinctFrom',[]):
            for f1 in tb.get(sid,{}).get('figureIds',[]):
                for f2 in tb.get(other,{}).get('figureIds',[]):
                    if f1 in figure_info and f2 in figure_info:
                        a,c=figure_info[f1],figure_info[f2]
                        check(a.get('rawSha256')!=c.get('rawSha256'),'distinct_states_share_static_capture',stateId=sid,other=other)
                        check((a.get('imageSize'),a.get('rgbSHA256'))!=(c.get('imageSize'),c.get('rgbSHA256')),'distinct_states_share_identical_pixels',stateId=sid,other=other)
    for cid,b in cb.items():
        consequence=consequences.get(cid,{})
        if b.get('status')=='evidence_only':
            fact_id=b.get('editorialFactId')
            fact=next((f for f in inventory.get('editorialFacts',[]) if f.get('id')==fact_id),{})
            disposition=next((d for d in model.get('editorialDispositions',[]) if d.get('factId')==fact_id),{})
            check(model.get('schemaVersion') in ('0.3.2','0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12') and editorial_report is not None and not editorial_report.get('errors'),'evidence_only_editorial_gate',id=cid)
            check(consequence.get('factRole') in ('sample_observation','unresolved') and consequence.get('editorialFactId')==fact_id and fact.get('factRole') in ('sample_observation','unresolved'),'evidence_only_consequence_role',id=cid)
            check(disposition.get('treatment') in ('evidence_only','pending_question'),'evidence_only_consequence_disposition',id=cid)
            check(bool(set(consequence.get('sourceIds',[]))&set(fact.get('sourceIds',[]))),'evidence_only_consequence_source',id=cid)
            results.append({'kind':'consequence','id':cid,'status':'evidence_only','editorialFactId':fact_id,'questionId':disposition.get('questionId')})
            continue
        if b.get('status','documented')=='pending':
            check(nonblank(b.get('reason')),'pending_consequence_reason',id=cid);wait('consequence_pending',id=cid);continue
        owner=b.get('ownerId');check(owner in owner_map,'consequence_owner_exists',id=cid,ownerId=owner)
        its=body_binding(b,consequence,cid,owner);rs=b.get('sharedRefIds',[]);check(idlist(rs),'consequence_ref_ids',id=cid)
        check(bool(its or rs),'consequence_result_missing',id=cid)
        for refid in rs:
            if check(refid in refs,'consequence_shared_ref_exists',id=cid,refId=refid):
                check(ref_owners[refid]==owner,'consequence_ref_at_action',id=cid,refId=refid)
                check(nonblank(b.get('context')),'shared_result_local_context',id=cid,refId=refid)
        results.append({'kind':'consequence','id':cid,'ownerId':owner,'itemIds':its,'sharedRefIds':rs})
    old_map=bindings.get('oldFigureDispositions',[])
    check(isinstance(old_map,list),'old_figure_disposition_array')
    old_ids=set()
    for b in old_map if isinstance(old_map,list) else []:
        oid=b.get('oldId');check(nonblank(oid) and oid not in old_ids,'old_figure_identity',oldId=oid);old_ids.add(oid)
        check(b.get('disposition') in ('retained','moved','equivalent','out_of_scope','invalid_evidence','pending'),'old_figure_disposition',oldId=oid)
        check(nonblank(b.get('reason')),'old_figure_reason',oldId=oid)
        if b.get('disposition') in ('retained','moved','equivalent'):
            check(idlist(b.get('figureIds')) and bool(b.get('figureIds')) and all(f in figures for f in b.get('figureIds',[])),'old_figure_destination',oldId=oid)
        if b.get('disposition')=='pending':wait('old_figure_pending',oldId=oid)
    expected_old=inventory.get('referenceFigureIds',[])
    check(idlist(expected_old),'reference_figure_ids')
    check(set(expected_old)==old_ids,'old_figure_dispositions_complete',missing=sorted(set(expected_old)-old_ids),unknown=sorted(old_ids-set(expected_old)))
    word=None;actual_word_bound=False
    if docx_path is not None:
        docx_path=Path(docx_path).resolve();inputs['docx']=digest(docx_path)
        word=word_audit(model,docx_path,model_path.parent,Path(ledger_path).resolve() if ledger_path else None,model_path=model_path)
        actual_word_bound=word['status']=='passed';check(actual_word_bound,'actual_word_contract',failures=word.get('errors',[]))
        placement={(x['ownerId'],x['figureId']) for x in word.get('actualImagePlacements',[])}
        # Retain compatibility with earlier structure reports, with the real Word audit required.
        if not placement:placement={(x['ownerId'],x['figureId']) for x in word.get('imageChecks',[])}
        if not placement and ledger_path:
            ledger=json.loads(Path(ledger_path).read_text());placement={(x['ownerId'],x['figureId']) for x in ledger.get('placements',[])}
        for sid,b in tb.items():
            if b.get('status','documented')=='pending':continue
            state=states.get(sid,{});surface=surfaces.get(state.get('surfaceId'),{})
            for owner_id in b.get('summaryOwnerIds',[]):
                summary_anchors=[a for a in word.get('actualWordAnchors',[]) if a.get('kind')=='summary' and a.get('id')==owner_id]
                check(len(summary_anchors)==1 and nonblank(summary_anchors[0].get('text')),'state_summary_in_actual_word',stateId=sid,ownerId=owner_id)
            for fid in b.get('figureIds',[]):check(any(f==fid for _,f in placement),'state_image_in_actual_word',stateId=sid,figureId=fid)
            if state.get('overviewRequired'):
                parent=surface.get('overviewParentId',surface.get('id'));entity=sb.get(parent,{}).get('entityId')
                for fid in b.get('overviewFigureIds',[]):check((entity,fid) in placement,'parent_overview_in_actual_word',stateId=sid,figureId=fid,ownerId=entity)
    else:wait('actual_word_not_supplied')
    check(digest(inventory_path)==inputs['inventory'] and digest(model_path)==inputs['model'],'inputs_stable_during_audit')
    for path,expected in checked_source_files.items():check(digest(path)==expected,'source_stable_during_audit',path=path)
    # Pending review may be repeated for a reused figure; retain one exact entry.
    pending=list({json.dumps(x,sort_keys=True,ensure_ascii=False):x for x in pending}.values())
    complete=not errors and not pending and actual_word_bound
    return {'schemaVersion':'independent-coverage-report-v1','generatedAt':now(),'status':'passed' if complete else 'failed' if errors else 'needs_verification','validationPassed':not errors,'declaredInventoryCovered':not errors and not pending,'coverageComplete':complete,'overallComplete':complete,'scope':inventory.get('scope'),'inputs':inputs,'inventoryReview':review,'summary':{'surfaces':len(surfaces),'states':len(states),'consequences':len(consequences),'includedSurfaces':sum(x.get('disposition')=='included' for x in surfaces.values()),'includedStates':sum(x.get('disposition')=='included' for x in states.values()),'errors':len(errors),'pending':len(pending),'actualWordBound':actual_word_bound},'checks':dict(checks),'errors':errors,'pending':pending,'bindingsChecked':results,'figureFilesRead':figure_info,'limits':['仅覆盖本次独立冻结并经实际复核的正常可见清单；不自动发现清单之外的源分支。','verified是实际复核记录，工具核当前文件和映射，不自动识别画面语义或证明用户接受。','总览组成、正文条件/例外、图片状态及裁图焦点仍需真实语义/目视复核；同图/不同图均不单独证明状态等价。','不证明设备/业务实测或钉钉导入；来源绑定需另运行source_bindings_audit。']}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inventory',type=Path);p.add_argument('--model',required=True,type=Path);p.add_argument('--docx',type=Path);p.add_argument('--image-ledger',type=Path);p.add_argument('--out-dir',required=True,type=Path);a=p.parse_args(argv)
    try:r=run(a.inventory,a.model,a.docx,a.image_ledger)
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as e:r={'generatedAt':now(),'status':'error','validationPassed':False,'coverageComplete':False,'overallComplete':False,'error':str(e)}
    a.out_dir.mkdir(parents=True,exist_ok=True);path=output_path(a.out_dir,'独立清单与实际Word覆盖核验','.json');path.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'report':str(path),'status':r['status'],**r.get('summary',{})},ensure_ascii=False));return 0 if r.get('coverageComplete') else 1
if __name__=='__main__':raise SystemExit(main())
