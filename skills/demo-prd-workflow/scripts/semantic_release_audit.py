"""Final checks bind classification and pixel-review receipts to actual artifacts."""
from pathlib import Path
from hashlib import sha256
from requirements_contract import proof_ok
from docx_structure_contract_audit import owners

def audit(run,model,inventory,base,ledger):
    errors=[];base=Path(base)
    def need(ok,code,id=None):
        if not ok:errors.append(dict(code=code,id=id))
    # Independently frozen owner census already enforced by full_writing_review.
    for record in inventory.get('fullWritingReview',{}).get('records',[]):
        key=record.get('ownerKey');c=record.get('classification',{})
        need(c.get('kind')==record.get('kind') and bool(c.get('reason')) and c.get('parentKey')==record.get('parentKey'),'classification_explicit_parent',key)
        need(proof_ok(c.get('evidence',{}),base),'classification_current_source',key)
        independent=record.get('kind') in ('page','subpage') or record.get('kind')=='tab' and record.get('tabScope')=='page'
        if independent:need(bool(c.get('workspaceBoundary')),'independent_workspace_boundary_required',key)
        if record.get('outlineSection'):need(independent and bool(c.get('workspaceBoundary')),'outline_needs_workspace_boundary',key)
        if record.get('kind')=='tab':need(record.get('tabScope') in ('page','local'),'tab_scope_explicit',key)
        if record.get('kind') in ('dialog','popover','drawer','confirm'):
            triggers=c.get('triggerOwnerKeys',[])
            need(not record.get('outlineSection') and bool(triggers) and (record.get('parentKey') in triggers or bool(c.get('sharedDefinitionReason'))),'overlay_stays_at_trigger_owner',key)
        need(record.get('nameKind') in ('ui','descriptive'),'entity_name_kind_explicit',key)
        if record.get('nameKind')=='ui':
            review=record.get('visibleNameReview',{})
            need(review.get('kind')=='visible_text' and bool(review.get('reviewer')) and proof_ok(review.get('evidence',{}),base),'ui_name_not_aria_only',key)
    placeholder=('详见本组各项规则','列出显示、触发和结果')
    for owner in owners(model):
        for node in [owner]+owner.get('groups',[]):
            need(node.get('summary','').strip() not in placeholder,'summary_not_template_placeholder',node.get('id'))
    placements=ledger.get('placements',[]);expected={p['instanceId']:p for p in placements}
    rows=run.get('figureContracts',[]);actual=[r.get('instanceId') for r in rows]
    need(len(actual)==len(set(actual)) and set(actual)==set(expected),'figure_contracts_all_actual_placements')
    for row in rows:
        rid=row.get('instanceId');p=expected.get(rid,{})
        need(row.get('ownerId')==p.get('ownerId') and row.get('imageSha256')==p.get('mediaSha256'),'figure_contract_actual_pixels',rid)
        need(row.get('captionSha256')==sha256(p.get('captionText','').encode()).hexdigest(),'figure_contract_current_caption',rid)
        claims=row.get('claimedMarkers',[]);visible=row.get('visibleMarkers',[])
        need(bool(claims) and set(claims)<=set(visible),'caption_claims_visible_in_cropped_image',rid)
        need(row.get('basis')=='embedded_image_pixels' and row.get('readable') is True and bool(row.get('reviewer')) and bool(row.get('finding')),'figure_pixels_and_readability_reviewed',rid)
    for d in inventory.get('feedbackEvidence',{}).get('dispositions',[]):
        r=d.get('reachabilityReview',{});key=d.get('id')
        need(r.get('classification') in ('normal','protective','out_of_scope','unverified') and bool(r.get('reason')) and bool(r.get('chainEvidence')) and all(proof_ok(p,base) for p in r.get('chainEvidence',[])),'feedback_reachability_chain_required',key)
        if d.get('status')=='included':need(r.get('classification')=='normal','protective_branch_not_normal_product_flow',key)
    return errors
