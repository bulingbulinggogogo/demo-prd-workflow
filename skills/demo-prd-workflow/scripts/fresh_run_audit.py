"""Check current-run evidence and the independently frozen action graph.

This checks records, not whether source analysis exhausted all behavior. The
semantic census and screenshot review remain explicit human/agent obligations.
"""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET

def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def audit(run, model=None, docx=None, phase=None):
    phase = phase or ("final" if docx else "preflight")
    errors=[]
    review_only = phase != 'final' and run.get('deliveryStatus') == 'review_draft'
    def check(ok, code, identity=None):
        if not ok: errors.append({'code':code,'id':identity})
    def file_ok(ref):
        try: return digest(ref['path'])==ref['sha256']
        except (OSError,KeyError,TypeError): return False
    def time(value):
        try:
            parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
            return parsed if parsed.tzinfo is not None else None
        except (TypeError,AttributeError,ValueError):return None
    start=time(run.get('startedAt')); frozen=time(run.get('censusFrozenAt'))
    authored=time(run.get('authoringStartedAt'))
    check(bool(run.get('runId')) and start is not None,'fresh_run_identity')
    check(start is not None and frozen is not None and start<=frozen,'census_frozen_after_start')
    if model is not None:
        check(authored is not None and frozen is not None and frozen<=authored,'census_precedes_authoring')
    inputs=run.get('authorInputs',[])
    check(bool(inputs),'author_inputs_required')
    for entry in inputs:
        check(entry.get('role') in ('original_source','current_runtime','general_skill','style_only'),
              'historical_content_not_author_input',entry.get('path'))
        check(file_ok(entry),'author_input_hash_matches',entry.get('path'))
    def indexed(entries, code):
        ids=[e.get('id') for e in entries]
        check(all(ids) and len(ids)==len(set(ids)),code)
        return {e.get('id'):e for e in entries}
    sources=indexed(run.get('sourceCensus',[]),'source_ids_unique')
    check(bool(sources),'source_census_required')
    for identity,entry in sources.items():
        check(file_ok(entry) and bool(entry.get('locator')) and bool(entry.get('finding')),
              'source_fact_has_local_evidence',identity)
    # Freeze disposition from source analysis, not from whether prose happened to exist.
    decisions=run.get('sourceFactDecisions')
    if phase=='final' or decisions is not None:
        check(isinstance(decisions,list) and bool(decisions),'source_fact_decisions_required')
        decision_map=indexed(decisions or [],'source_fact_decisions_unique')
        check(set(decision_map)==set(sources),'source_fact_decisions_complete')
        written_sources={sid for b in (model or {}).get('freshRuleBindings',[]) for sid in b.get('sourceIds',[])}
        for sid,decision in decision_map.items():
            disposition=decision.get('disposition')
            check(disposition in ('product_rule','structure','merged','evidence_only','excluded') and bool(decision.get('reason')),'source_fact_disposition_reason',sid)
            if model is not None and disposition=='product_rule':
                check(sid in written_sources,'source_rule_lost_in_authoring',sid)
            if disposition=='merged':
                targets=decision.get('targetSourceIds',[])
                check(bool(targets) and set(targets)<=set(sources) and sid not in targets,'source_rule_merge_target_valid',sid)
                if model is not None:check(set(targets)<=written_sources,'source_merged_rule_lost',sid)
    evidence=indexed(run.get('runtimeEvidence',[]),'evidence_ids_unique')
    for identity,entry in evidence.items():
        captured=time(entry.get('capturedAt'))
        check(entry.get('runId')==run.get('runId') and captured is not None and start is not None and captured>=start,
              'runtime_evidence_is_current_run',identity)
        check(file_ok(entry),'runtime_evidence_hash_matches',identity)
        try:
            from PIL import Image
            with Image.open(entry['path']) as picture:
                valid_image=picture.format in ('PNG','JPEG','WEBP') and min(picture.size)>=16
                picture.verify()
        except (OSError,KeyError,ValueError,TypeError): valid_image=False
        check(valid_image,'runtime_evidence_is_real_image_file',identity)
        review=entry.get('stateReview',{})
        reviewed=time(review.get('reviewedAt'))
        check(review.get('status')=='matched' and bool(review.get('expected')) and bool(review.get('observed'))
              and reviewed is not None and captured is not None and reviewed>=captured,
              'captured_state_visually_reviewed',identity)
        check(review.get('basis')=='image_pixels' and review.get('visible') is True
              and bool(review.get('region')),
              'captured_state_visible_in_image',identity)
    surfaces=indexed(run.get('surfaces',[]),'surface_ids_unique')
    check(bool(surfaces),'source_surfaces_required')
    for sid,surface in surfaces.items():
        check(bool(surface.get('label')) and bool(surface.get('sourceIds'))
              and set(surface.get('sourceIds',[]))<=set(sources),'surface_from_current_source',sid)
        seen={sid};parent=surface.get('parentId')
        while parent:
            if parent not in surfaces or parent in seen:
                check(False,'surface_parent_tree_valid',sid);break
            seen.add(parent);parent=surfaces[parent].get('parentId')
    def within(child,parent):
        seen=set()
        while child and child not in seen:
            if child==parent:return True
            seen.add(child);child=surfaces.get(child,{}).get('parentId')
        return False
    actions=indexed(run.get('actions',[]),'action_ids_unique')
    outcome_map={o.get('id'):o for a in actions.values() for o in a.get('outcomes',[])}
    for choice in run.get('choiceInventories',[]):
        expected_values=choice.get('expectedValues',[])
        variants=choice.get('variants',[])
        values=[v.get('value') for v in variants]
        check(bool(expected_values) and len(expected_values)==len(set(expected_values))
              and len(values)==len(set(values)) and set(values)==set(expected_values),
              'structural_choice_values_complete',choice.get('id'))
        check(bool(choice.get('sourceIds')) and set(choice.get('sourceIds',[]))<=set(sources),
              'structural_choice_has_source',choice.get('id'))
        for variant in variants:
            ids=variant.get('outcomeIds',[])
            check(bool(ids) and all(i in outcome_map for i in ids),
                  'structural_choice_outcome_registered',choice.get('id'))
            if variant.get('normalReachable') is True:
                check(all(outcome_map.get(i,{}).get('normalReachable') is True for i in ids),
                      'structural_choice_not_excluded_by_navigation',choice.get('id'))
    expected=run.get('expectedActionIds',[])
    check(bool(expected) and len(expected)==len(set(expected)) and set(expected)==set(actions),
          'frozen_action_set_complete')
    actual_word={}
    actual_rows={}
    if docx:
        with ZipFile(docx) as z:root=ET.fromstring(z.read('word/document.xml'))
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        for mark in root.xpath('//w:bookmarkStart',namespaces=ns):
            paragraph=mark.getparent()
            name=mark.get('{'+ns['w']+'}name')
            check(name not in actual_word,'actual_word_anchor_unique',name)
            actual_word[name]=''.join(paragraph.xpath('.//w:t/text()',namespaces=ns))
            rows=paragraph.xpath('ancestor::w:tr[1]',namespaces=ns)
            actual_rows[name]=rows[0] if rows else None
    def check_bindings(bindings,identity):
        check(bool(bindings),'outcome_word_bindings_required',identity)
        for binding in bindings:
            anchor=binding.get('anchor');owner=binding.get('ownerAnchor')
            check(bool(anchor) and bool(owner) and bool(binding.get('requiredTerms')),
                  'outcome_local_word_anchor',identity)
            if docx:
                text=actual_word.get(anchor,'')
                check(bool(text) and all(t in text for t in binding.get('requiredTerms',[])),
                      'outcome_in_actual_word_at_owner',identity)
                check(owner in actual_rows and actual_rows.get(anchor) is not None
                      and actual_rows.get(anchor) is actual_rows.get(owner),
                      'outcome_in_actual_owner_row',identity)
    for identity,action in actions.items():
        check(action.get('owner') in surfaces and bool(action.get('label')) and bool(action.get('sourceIds'))
              and set(action.get('sourceIds',[]))<=set(sources),'action_has_owner_and_source',identity)
        outcomes=action.get('outcomes',[])
        expected_outcomes=action.get('expectedOutcomeIds',[])
        check(bool(expected_outcomes) and len(expected_outcomes)==len(set(expected_outcomes))
              and len(outcomes)==len(expected_outcomes)
              and set(expected_outcomes)=={e.get('id') for e in outcomes},'action_outcomes_complete',identity)
        for edge in outcomes:
            eid=edge.get('id')
            check(bool(edge.get('condition')) and bool(edge.get('result')),'outcome_condition_and_result',eid)
            target=edge.get('targetSurfaceId')
            check(bool(target) != bool(edge.get('terminalReason')),'outcome_target_or_terminal',eid)
            if target:
                next_ids=edge.get('nextActionIds',[])
                check(target in surfaces,'continuation_target_exists',eid)
                check(bool(next_ids) and set(next_ids)<=set(actions),'continuation_recursively_inventoried',eid)
                check(bool(next_ids) and all(within(actions.get(n,{}).get('owner'),target) for n in next_ids),
                      'continuation_actions_belong_to_target',eid)
                check(bool(edge.get('returnBehavior')) and bool(edge.get('context')), 'entry_context_and_return',eid)
            if edge.get('normalReachable'):
                check(edge.get('status')=='verified' and bool(edge.get('runtimeEvidenceIds'))
                      and set(edge.get('runtimeEvidenceIds',[]))<=set(evidence),'reachable_outcome_has_capture',eid)
            else:
                check(edge.get('status') in ('blocked','excluded') and bool(edge.get('reason')),
                      'unverified_outcome_has_reason',eid)
            if model is not None and edge.get('status')!='excluded':
                check_bindings(edge.get('wordBindings',[]),eid)
    # A cycle is legitimate only if it has a route to an explicit save/return end.
    terminal={identity for identity,action in actions.items()
              if any(e.get('terminalReason') for e in action.get('outcomes',[]))}
    while True:
        previous=set(terminal)
        terminal.update(identity for identity,action in actions.items()
                        if any(set(e.get('nextActionIds',[])) & terminal for e in action.get('outcomes',[])))
        if terminal==previous:break
    for identity in set(actions)-terminal:check(False,'continuation_reaches_explicit_terminal',identity)
    if model is not None:
        actual_ids={e['itemId'] for e in model.get('freshRuleBindings',[])}
        expected_ids=set(run.get('expectedRuleIds',[]))
        check(bool(expected_ids) and actual_ids==expected_ids,'every_fresh_rule_has_binding')
        for binding in model.get('freshRuleBindings',[]):
            check(bool(binding.get('sourceIds')) and set(binding.get('sourceIds',[]))<=set(sources),
                  'rule_from_current_source_census',binding.get('itemId'))
        feedback=run.get('feedbackReview',[])
        check(bool(run.get('expectedFeedbackIds'))
              and len(run['expectedFeedbackIds'])==len(set(run['expectedFeedbackIds']))==len(feedback)
              and set(run['expectedFeedbackIds'])=={f.get('id') for f in feedback},
              'historical_feedback_set_complete')
        for entry in feedback:
            identity=entry.get('id')
            check(entry.get('status') in (('verified',) if phase=='final' else ('pending','ready','verified') if review_only else ('ready','verified'))
                  and all(entry.get(k) for k in ('cause','skillFix','sourceEvidence')),
                  'historical_feedback_closed_in_skill_and_word',identity)
            check(bool(entry.get('sourceEvidence')) and set(entry.get('sourceEvidence',[]))<=set(sources),
                  'historical_feedback_current_sources',identity)
            if entry.get('disposition')=='excluded':
                check(bool(entry.get('reason')),'excluded_feedback_has_current_reason',identity)
            elif entry.get('targetKind','product_rule') != 'product_rule':
                check(entry.get('targetKind') in ('artifact','skill','delivery','traceability'),
                      'feedback_non_product_target_kind',identity)
                if phase=='final' or entry.get('status')=='verified':
                    proof=entry.get('auditEvidence',[])
                    check(bool(proof) and all(file_ok(p) and bool(p.get('finding')) for p in proof),
                          'feedback_non_product_has_actual_evidence',identity)
            elif not (review_only and entry.get('status')=='pending'):
                check_bindings(entry.get('wordEvidence',[]),identity)
    if phase=='final':
        check(run.get('deliveryStatus') != 'review_draft','review_draft_cannot_be_delivered')
    if phase=='final' and docx:
        review=run.get('finalReview',{})
        check(review.get('docxSha256')==digest(docx),'final_review_matches_actual_word')
        pages=review.get('renderedPages',[])
        check(bool(pages) and review.get('pageCount')==len(pages)
              and sorted(p.get('page') for p in pages)==list(range(1,len(pages)+1)),
              'every_rendered_page_reviewed')
        for p in pages:
            check(file_ok(p) and p.get('status')=='reviewed' and bool(p.get('finding'))
                  and time(p.get('reviewedAt')) is not None,'rendered_page_visual_receipt',p.get('page'))
    return errors


if __name__=='__main__':
    import argparse,json
    parser=argparse.ArgumentParser(description='Verify independently frozen fresh-run evidence against actual Word')
    parser.add_argument('run',type=Path)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--docx',type=Path)
    parser.add_argument('--phase',choices=['preflight','output','final'],default='final')
    parser.add_argument('--pdf',type=Path)
    parser.add_argument('--ledger',type=Path)
    parser.add_argument('--reference',type=Path)
    parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args()
    if args.phase=='final':
        if not all((args.model,args.docx,args.pdf,args.ledger,args.reference,args.output_dir)):
            parser.error('final必须提供model/docx/pdf/ledger/reference/output-dir并重新运行全部门槛')
        from final_acceptance import evaluate
        result=evaluate(args.model,args.docx,args.pdf,args.ledger,args.reference,args.output_dir)
        args.output_dir.mkdir(parents=True,exist_ok=True)
        (args.output_dir/'final-acceptance.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        raise SystemExit(result['status']!='passed')
    if args.phase=='final' and (not args.model or not args.docx):
        parser.error('final requires both --model and --docx')
    import_value = json.loads(args.run.read_text())
    model = json.loads(args.model.read_text()) if args.model else None
    issues = audit(import_value, model, args.docx, args.phase)
    if args.phase == "final" and model.get("deliveryScope", {}).get("artifactType") == "full_prd":
        from release_readiness import audit as release_audit
        path = args.model.resolve().parent
        inventory_path = path / model["coverageInventory"]
        inventory = json.loads(inventory_path.read_text())
        issues += release_audit(import_value, model, inventory, path, args.docx, final=True)
    print(json.dumps({'phase':args.phase,'passed':not issues,'errors':issues},ensure_ascii=False,indent=2))
    raise SystemExit(1 if issues else 0)
