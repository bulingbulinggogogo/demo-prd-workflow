"""Compare source-discovered UI variants and local evidence with actual Word rows."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from lxml import etree as ET
from docx_structure_contract_audit import NS, W, bookmark_name, owners, paragraph_text, resolve_path


def audit(inventory, model, docx_path=None, model_base=Path('.')):
    errors, pending = [], []
    cached = {}

    def require(test, code, **values):
        if not test:
            errors.append({'code': code, **values})
        return bool(test)

    def index(rows, field, category):
        result = {}
        if require(isinstance(rows, list), 'variant_registry_array', category=category):
            for row in rows:
                identity = row.get(field) if isinstance(row, dict) else None
                if require(isinstance(identity, str) and bool(identity.strip()) and identity not in result,
                           'variant_registry_unique_identity', category=category, id=identity):
                    result[identity] = row
        return result

    def read_path(value):
        if not isinstance(value, str) or not value:
            return None
        p = resolve_path(value, model_base)
        if p not in cached:
            try:
                cached[p] = p.read_bytes()
            except OSError:
                cached[p] = None
        return cached[p]

    def source_valid(path, expected, anchor):
        raw = read_path(path)
        return bool(raw) and sha256(raw).hexdigest() == expected and bool(anchor) and anchor.encode() in raw

    planning = inventory.get('interfaceVariants')
    if not require(isinstance(planning, dict), 'independent_variant_inventory_required'):
        return {'errors': errors, 'pending': pending}
    reviews = index(planning.get('sourceReviews'), 'rootId', 'source_reviews')
    expected_roots = {item['id'] for item in inventory.get('navigationRoots', [])}
    require(set(reviews) == expected_roots, 'source_review_covers_navigation_roots', expected=sorted(expected_roots))
    shared = planning.get('sharedSourceReview')
    if shared is not None and require(isinstance(shared, dict) and shared.get('rootId') == 'COMMON_SOURCE'
                                      and 'COMMON_SOURCE' not in reviews,
                                      'shared_feedback_review_invalid'):
        reviews['COMMON_SOURCE'] = shared
    candidates = {}
    for root_id, item in reviews.items():
        require(bool(item.get('method')) and item.get('status') in ('reviewed', 'partial'),
                'source_review_basis', rootId=root_id)
        listed = index(item.get('openers'), 'id', 'openers')
        require(bool(listed) or bool(item.get('noOpenersReason')), 'openers_or_scope_basis_required', rootId=root_id)
        if item.get('status') == 'partial':
            pending.append({'code':'source_discovery_partial','rootId':root_id})
        for key, candidate in listed.items():
            require(key not in candidates, 'opener_identity_unique', id=key)
            candidates[key] = candidate
            source = candidate.get('source', {})
            require(source_valid(source.get('path'), source.get('sha256'), source.get('contains')),
                    'opener_source_evidence', id=key)

    registered = index(planning.get('cases'), 'id', 'variant_cases')
    bindings = index(model.get('interfaceVariantBindings'), 'caseId', 'variant_bindings')
    require(set(bindings) == set(registered), 'variant_case_bindings_exact')
    model_owners = {o['id']:o for o in owners(model)}
    entities = {o.get('interfaceKey'):o for o in model_owners.values() if o.get('interfaceKey')}
    surfaces = {record['id']: record for record in inventory.get('surfaces', [])}
    mapped_surfaces = {r['surfaceId']:r['entityId'] for r in model.get('coverageBindings', {}).get('surfaces', [])}
    # Global shell/login is not a product navigation root; retain explicit local binding.
    globals_ = index(planning.get('globalSurfaces', []), 'id', 'global_surfaces')
    global_bindings = index(model.get('globalSurfaceBindings', []), 'surfaceId', 'global_bindings')
    require(set(globals_) == set(global_bindings), 'global_variant_bindings_exact')
    front_ids = {model.get('interfaceOverview', {}).get('id'), model.get('productOverview', {}).get('id')} - {None}
    for gid, surface in globals_.items():
        target = global_bindings.get(gid, {}).get('entityId')
        require(gid not in surfaces and target in front_ids and surface.get('disposition') == 'included',
                'global_variant_bound_to_actual_front', id=gid)
        surfaces[gid] = surface
        mapped_surfaces[gid] = target
    figures = {record['figureId']: record for record in model.get('figures', [])}
    all_capture_hashes = {}
    actual = {}
    if docx_path is not None:
        with ZipFile(docx_path) as z:
            xml = __import__("docx_logical_rows").canonicalize(ET.fromstring(z.read('word/document.xml')))
        for element in xml.xpath('//w:bookmarkStart', namespaces=NS):
            actual.setdefault(element.get(f'{{{W}}}name'), []).append(element.getparent())

    def anchor(kind, id):
        result = actual.get(bookmark_name(kind, id), [])
        if require(len(result) == 1, 'variant_actual_word_anchor', id=id, kind=kind):
            return result[0]
        return None

    def tr(paragraph):
        while paragraph is not None and paragraph.tag != f'{{{W}}}tr':
            paragraph = paragraph.getparent()
        return paragraph

    for candidate_id, candidate in candidates.items():
        state = candidate.get('status')
        require(state in ('included','excluded','unverified'), 'opener_scope_status', id=candidate_id)
        if state == 'included':
            require(candidate.get('ownerKey') in entities, 'reachable_opener_has_word_owner', id=candidate_id)
            ids = candidate.get('caseIds')
            require(isinstance(ids,list) and bool(ids) and all(
                cid in registered and registered[cid].get('openerId')==candidate_id for cid in ids),
                'opener_states_have_local_cases', id=candidate_id)
        else:
            require(bool(candidate.get('reason')), 'opener_exclusion_or_unverified_reason', id=candidate_id)
            if state=='unverified':
                pending.append({'code':'opener_unverified','id':candidate_id})

    for case_id, case in registered.items():
        bound = bindings.get(case_id, {})
        candidate = candidates.get(case.get('openerId'), {})
        require(candidate.get('status')=='included' and case_id in candidate.get('caseIds',[]),
                'case_belongs_to_source_opener', id=case_id)
        owner_id = mapped_surfaces.get(case.get('surfaceId'))
        owner = model_owners.get(owner_id, {})
        surface = surfaces.get(case.get('surfaceId'),{})
        require(surface.get('disposition')=='included' and owner_id==bound.get('ownerId') and bool(owner),
                'variant_at_declared_local_owner', id=case_id)
        source = case.get('source', {})
        require(source_valid(source.get('path'), source.get('sha256'), source.get('contains')),
                'variant_source_evidence', id=case_id)
        require(bool(case.get('condition')), 'variant_observation_conditions', id=case_id)
        text_evidence = case.get('requiredText')
        items = {entry['itemId']:entry['text'] for g in owner.get('groups',[]) for entry in g.get('items',[])}
        ids = bound.get('itemIds', [])
        require(bool(ids) and len(ids)==len(set(ids)) and all(r in items for r in ids),
                'variant_rule_within_local_owner', id=case_id)
        overview_ids={x.get('id') for x in [model.get('interfaceOverview',{}),model.get('productOverview',{}),*model.get('chapters',[]),*[p for c in model.get('chapters',[]) for p in c.get('pages',[])]]}
        p_owner = anchor('ov' if owner_id in overview_ids else 'module', owner_id) if docx_path and owner else None
        rendered = []
        for iid in ids:
            if docx_path:
                p=anchor('rule',iid)
                if p is not None:
                    require(tr(p)==tr(p_owner), 'variant_word_rule_within_local_row', id=case_id, itemId=iid)
                    rendered.append(paragraph_text(p))
            else:
                rendered.append(items.get(iid,''))
        # Exact visible container titles may live in the local module heading.
        # They do not require a redundant body paragraph; rule text still stays local.
        if owner.get('title'):
            if not docx_path:rendered.append(owner['title'])
            elif p_owner is not None:
                if owner['title'] in paragraph_text(p_owner):
                    rendered.append(owner['title'])
                elif owner_id in overview_ids or owner.get("outlineSection"):
                    # A page's name is in its own numbered heading, while its
                    # table anchor intentionally says 'page overview'. Only
                    # the matching owner's unique heading proves that name.
                    heading = actual.get(bookmark_name('heading', owner_id), [])
                    if len(heading)==1 and paragraph_text(heading[0]).strip().endswith(owner['title']):
                        rendered.append(owner['title'])
        require(isinstance(text_evidence,list) and bool(text_evidence) and all(
                term and any(term in text for text in rendered) for term in text_evidence),
                'variant_concrete_display_or_action_in_word', id=case_id)
        ordered_labels=case.get('orderedLabels')
        if ordered_labels is not None:
            all_items=[entry for group in owner.get('groups',[]) for entry in group.get('items',[])]
            selected=[entry for entry in all_items if entry['itemId'] in ids]
            paragraphs=[anchor('rule',entry['itemId']) for entry in selected] if docx_path else []
            require(isinstance(ordered_labels,list) and len(ordered_labels)>1
                    and [entry.get('label','').strip() for entry in selected]==ordered_labels
                    and len({entry.get('parentId') for entry in selected})==1
                    and (not docx_path or all(p is not None and paragraph_text(p).strip().startswith(label)
                                             for label,p in zip(ordered_labels,paragraphs))),
                    'ordered_ui_labels_match_local_siblings',id=case_id)
            require(case.get('status')=='observed' and bool(case.get('visualReview',{}).get('method')),
                    'ordered_ui_controls_require_matching_capture',id=case_id)
        status = case.get('status')
        require(status in ('observed','source_only'), 'variant_evidence_status', id=case_id)
        hashes = set()
        visuals = bound.get('figureIds',[])
        if case.get('transientTrigger'):
            require(case['transientTrigger'] in ('pointer','keyboard','action_feedback'),
                    'transient_variant_has_trigger_type', id=case_id)
            if status=='observed':
                review=case.get('visualReview',{})
                require(review.get('rawImageChecked') is True and review.get('settledVisible') is True
                        and bool(review.get('method')) and bool(review.get('reviewer'))
                        and review.get('visibleText') in (text_evidence or []),
                        'transient_variant_requires_visible_settled_photo', id=case_id)
        if status == 'observed':
            accepted = case.get('rawSha256')
            require(bool(visuals) and bool(accepted), 'observed_variant_requires_local_figure', id=case_id)
            for fid in visuals:
                fig=figures.get(fid,{})
                require(fid in owner.get('figures',[]), 'variant_image_in_required_local_row', id=case_id, figureId=fid)
                raw = read_path(fig.get('rawPath') or fig.get('path'))
                digest = sha256(raw).hexdigest() if raw else None
                require(digest==accepted and digest is not None, 'variant_actual_observation_fingerprint', id=case_id, figureId=fid)
                if digest:
                    hashes.add(digest)
                if docx_path:
                    marker=anchor('img',owner_id+'__'+fid)
                    require(marker is not None and tr(marker)==tr(p_owner) and bool(marker.xpath('.//wp:inline',namespaces=NS)),
                            'variant_local_word_figure_embedded', id=case_id, figureId=fid)
        elif status=='source_only' and case.get('visualRequired',True):
            pending.append({'code':'variant_visual_still_pending','id':case_id})
            require(not visuals, 'source_only_case_must_not_claim_a_capture', id=case_id)
        all_capture_hashes[case_id]=hashes
    for opener_id,candidate in candidates.items():
        contract=candidate.get('controlVisibility')
        if contract is None:
            continue
        ids=candidate.get('caseIds',[])
        states=contract.get('states',{}) if isinstance(contract,dict) else {}
        if not require(isinstance(states,dict) and set(states)==set(ids)
                       and set(ids)<=set(registered) and 'visible' in states.values()
                       and any(s in ('hidden','disabled') for s in states.values())
                       and all(s in ('visible','hidden','disabled') for s in states.values())
                       and bool(contract.get('control')), 'visibility_comparison_incomplete', id=opener_id):
            continue
        by_state={}
        for case_id,state in states.items():
            visual=registered[case_id].get('visualReview',{})
            require(bool(all_capture_hashes[case_id]) and visual.get('controlState')==state
                    and visual.get('control')==contract['control'] and bool(visual.get('method'))
                    and bool(visual.get('reviewer')) and bool(visual.get('visibleText')),
                    'visibility_comparison_matching_capture_required', id=case_id, expected=state)
            by_state.setdefault(state,set()).update(all_capture_hashes[case_id])
        require(sum(map(len,by_state.values()))==len(set().union(*by_state.values())),
                'visibility_comparison_reuses_conflicting_capture', id=opener_id)
    for case_id, case in registered.items():
        for other in case.get('distinctFrom', []):
            require(other in registered and other!=case_id, 'distinct_variant_case_known', id=case_id, other=other)
            require(not all_capture_hashes[case_id].intersection(all_capture_hashes.get(other,set())),
                    'mutually_exclusive_variants_reuse_one_observation', id=case_id, other=other)
    return {'errors':errors,'pending':pending}
