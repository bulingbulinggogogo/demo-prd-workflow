"""Audit a frozen feedback recheck against the current UI observation and Word binding."""
from hashlib import sha256
from pathlib import Path


def assess(plan, origins, dispositions, cases, bindings, figures):
    errors, pending = [], []
    def require(ok, code, key):
        if not ok:
            errors.append(dict(code=code, id=key))
        return ok

    if not require(isinstance(plan, dict), 'feedback_followup_required', None):
        return errors, pending
    targets = plan.get('targetIds', [])
    if not require(bool(plan.get('basis')) and bool(targets) and len(targets)==len(set(targets)),
                   'feedback_followup_frozen_targets', None):
        return errors, pending
    reviews = {}
    for item in plan.get('reviews', []):
        key = item.get('sourceId')
        if require(key in targets and key not in reviews, 'feedback_followup_unique_review', key):
            reviews[key] = item
    for key in targets:
        origin = origins.get(key)
        decision = dispositions.get(key, {})
        item = reviews.get(key)
        if not require(bool(origin and decision and item), 'feedback_followup_target_has_trace', key):
            continue
        outcome = item.get('outcome')
        if not require(outcome in ('no_normal_entry','observed','isolated_fault','fixture_unavailable','unresolved'),
                       'feedback_followup_valid_outcome', key):
            continue
        require(bool(item.get('reason') and item.get('normalPath')), 'feedback_followup_route_reason', key)
        path = item.get('sourceWitness', {})
        try:
            raw = Path(path['path']).read_bytes()
            supported = (sha256(raw).hexdigest()==path.get('sha256')
                         and bool(path.get('contains')) and path['contains'].encode() in raw)
        except (OSError, KeyError, AttributeError, TypeError):
            supported = False
        require(supported, 'feedback_followup_active_binding_evidence', key)
        if outcome=='no_normal_entry':
            require(decision.get('status') in ('excluded','delegation'), 'feedback_followup_excluded_from_word', key)
            require(not item.get('observations'), 'feedback_followup_no_false_popup_capture', key)
            continue
        if outcome in ('fixture_unavailable','unresolved'):
            pending.append(dict(code='feedback_followup_pending_reproduction', id=key, reason=item.get('reason','')))
            continue

        require(decision.get('status')=='included' and decision.get('requiredCapture') is True,
                'feedback_followup_visible_requires_capture', key)
        expected_mode = 'normal' if outcome=='observed' else 'isolated_fault'
        observations = item.get('observations', [])
        if not require(bool(observations), 'feedback_followup_receipt_required', key):
            continue
        for observed in observations:
            case_id=observed.get('caseId')
            case=cases.get(case_id,{})
            binding=bindings.get(case_id,{})
            require(case_id in decision.get('caseIds',[]) and case.get('status')=='observed',
                    'feedback_followup_observed_case_binding', key)
            if expected_mode=='isolated_fault':
                require(bool(observed.get('fixtureBoundary')), 'feedback_followup_fault_fixture_boundary', key)
            require(observed.get('mode')==expected_mode and bool(observed.get('steps')),
                    'feedback_followup_reproduction_mode', key)
            text=observed.get('visibleText')
            rendered=observed.get('renderedText','')
            require(bool(text and rendered) and text in rendered
                    and text==case.get('visualReview',{}).get('visibleText') and text in decision.get('verbatim',[]),
                    'feedback_followup_observation_matches_visible_copy', key)
            figure_id=observed.get('figureId')
            photo=figures.get(figure_id,{})
            try:
                photo_path=Path(photo['rawPath'])
                fingerprint=sha256(photo_path.read_bytes()).hexdigest()
            except (OSError, KeyError, TypeError):
                fingerprint=None
            require(bool(fingerprint) and figure_id in binding.get('figureIds',[])
                    and fingerprint==observed.get('sha256')==case.get('rawSha256'),
                    'feedback_followup_photo_matches_local_case', key)
    return errors, pending
