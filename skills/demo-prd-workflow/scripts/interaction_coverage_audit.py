#!/usr/bin/env python3
"""Audit declared interaction identity and condition/phase coverage.

The source inventory is independent of the authored model. This audit checks its
declared coverage, not whether an author discovered every real source branch.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo
from lxml import etree as ET

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W}

def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def nonblank(v): return isinstance(v, str) and bool(v.strip())
def ids(v, required=False): return isinstance(v, list) and (bool(v) or not required) and all(nonblank(x) for x in v) and len(v) == len(set(v))
def bm(kind, identity):
    clean = re.sub(r'[^A-Za-z0-9_]', '_', str(identity))[:15]
    return f'prd_{kind}_{clean}_{hashlib.sha256(str(identity).encode()).hexdigest()[:10]}'[:40]
def ancestor(e, tag):
    while e is not None and e.tag != '{'+W+'}'+tag: e = e.getparent()
    return e

def run(inventory_path, model_path, docx_path=None):
    errors, pending, families_result, cases_result = [], [], [], []
    checks = Counter()
    inputs = {}
    def check(ok, code, **ctx):
        checks[code] += 1
        if not ok: errors.append({'code': code, **ctx})
        return bool(ok)
    def result(required=True):
        return {'schemaVersion': 'interaction-coverage-v1', 'generatedAt': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'),
                'required': required, 'status': 'not_required' if not required else 'failed' if errors else 'needs_verification' if pending else 'passed',
                'validationPassed': not errors, 'actualWordChecked': docx_path is not None, 'inputs': inputs,
                'checks': dict(checks), 'errors': errors, 'pending': pending, 'families': families_result, 'cases': cases_result,
                'limits': ['Declared identity and condition coverage only; omitted source settings/phases still need independent source review.',
                           'Difference evidence and condition wording need semantic review; a title change is not behavioral evidence.',
                           'Image meaning, real transitions and rendered pagination are not inferred from a successful structural check.']}
    def index(rows, key, label):
        out = {}
        if not check(isinstance(rows, list), 'interaction_records_array', kind=label): return out
        for r in rows:
            if not check(isinstance(r, dict) and nonblank(r.get(key)), 'interaction_record_identity', kind=label): continue
            ident = r[key]
            check(ident not in out, 'interaction_record_unique', kind=label, id=ident)
            out[ident] = r
        return out
    try:
        model_path, inventory_path = Path(model_path).resolve(), Path(inventory_path).resolve()
        m = json.loads(model_path.read_text()); inputs['model'] = digest(model_path)
        if m.get('schemaVersion') not in ('0.3.3','0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'): return result(False)
        inv = json.loads(inventory_path.read_text()); inputs['inventory'] = digest(inventory_path)
        check(m.get('coverageBindings', {}).get('inventorySha256') == inputs['inventory'], 'interaction_inventory_frozen')
        review = inv.get('interactionReview', {})
        check(review.get('status') in ('verified', 'pending') and nonblank(review.get('reviewer')) and nonblank(review.get('method')), 'interaction_independent_review')
        if review.get('status') != 'verified': pending.append({'code': 'interaction_source_review_pending'})
        owners, items, item_owners, parents, module_ids = {}, {}, {}, {}, set()
        def tree(node, parent=None, kind=None):
            identity = node.get('id')
            if identity: owners[identity] = node; parents[identity] = parent
            if identity and kind == 'modules': module_ids.add(identity)
            for g in node.get('groups', []):
                for item in g.get('items', []): items[item['itemId']] = item; item_owners[item['itemId']] = identity
            for field in ('chapters', 'pages', 'modules'):
                for child in node.get(field, []): tree(child, identity, field)
        tree(m)
        def within(child, parent):
            seen = set()
            while child is not None and child not in seen:
                if child == parent: return True
                seen.add(child); child = parents.get(child)
            return False
        # A source-proven independent workspace can own a cross-page flow.
        # A chapter/overview cannot become a flow owner merely by being an ancestor.
        surface_defs={s.get('id'):s for s in inv.get('surfaces',[]) if s.get('disposition')=='included'}
        surface_entities={b.get('entityId'):surface_defs.get(b.get('surfaceId'),{}) for b in m.get('coverageBindings',{}).get('surfaces',[])}
        top_pages={p['id'] for c in m.get('chapters',[]) for p in c.get('pages',[])}
        independent_pages={identity for identity,source in surface_entities.items()
            if identity in owners and (identity in top_pages or owners[identity].get('outlineSection') is True)
            and source.get('kind') in ('page','tab','subpage') and source.get('requiresOwnIdentity') is True
            and bool(source.get('sourceIds')) and source.get('title')==owners[identity].get('title')}
        interaction_owners=module_ids | independent_pages
        family_defs = index(inv.get('interactionFamilies'), 'id', 'interaction_families')
        family_bindings = index(m.get('interactionFamilyBindings'), 'familyId', 'family_bindings')
        check(set(family_defs) == set(family_bindings), 'interaction_families_complete', missing=sorted(set(family_defs)-set(family_bindings)), extra=sorted(set(family_bindings)-set(family_defs)))
        for fid, family in family_defs.items():
            check(ids(family.get('sourceIds'), True) and nonblank(family.get('reason')), 'interaction_family_basis', familyId=fid)
            members = index(family.get('members'), 'id', 'family_members')
            check(bool(members), 'interaction_family_nonempty', familyId=fid)
            b = family_bindings.get(fid, {}); canonical = b.get('canonicalOwnerId')
            check(canonical in interaction_owners, 'interaction_canonical_owner', familyId=fid, ownerId=canonical)
            if canonical in owners: check(bool(set(family.get('sourceIds', [])) & set(owners[canonical].get('sourceIds', []))), 'interaction_canonical_source', familyId=fid)
            bound = index(b.get('members'), 'memberId', 'family_member_bindings')
            check(set(members) == set(bound), 'interaction_members_complete', familyId=fid)
            for mid, member in members.items():
                variation = member.get('variation'); owner = bound.get(mid, {}).get('ownerId')
                check(variation in ('data_only', 'behavioral'), 'interaction_member_variation', memberId=mid)
                check(ids(member.get('sourceIds'), True), 'interaction_member_sources', memberId=mid)
                check(owner in interaction_owners, 'interaction_member_owner', memberId=mid)
                if owner in owners: check(bool(set(member.get('sourceIds', [])) & set(owners[owner].get('sourceIds', []))), 'interaction_member_owner_source', memberId=mid)
                if variation == 'data_only':
                    check(owner == canonical, 'data_only_variant_shared_identity', familyId=fid, memberId=mid, actual=owner, expected=canonical)
                else:
                    ev = member.get('differenceEvidence', {})
                    check(isinstance(ev, dict) and nonblank(ev.get('reason')) and ids(ev.get('sourceIds'), True) and bool(set(ev.get('sourceIds', [])) & set(member.get('sourceIds', []))), 'behavioral_variant_evidence', memberId=mid)
            families_result.append({'familyId': fid, 'canonicalOwnerId': canonical, 'members': len(members)})
        flow_defs = index(inv.get('flowExpectations'), 'id', 'flow_expectations')
        flow_bindings = index(m.get('flowBindings'), 'flowId', 'flow_bindings')
        check(set(flow_defs) == set(flow_bindings), 'interaction_flows_complete', missing=sorted(set(flow_defs)-set(flow_bindings)), extra=sorted(set(flow_bindings)-set(flow_defs)))
        states = {s['id']: s for s in inv.get('states', [])}
        state_bindings = {s['stateId']: s for s in m.get('coverageBindings', {}).get('states', [])}
        starts = {}
        if docx_path is not None:
            docx_path = Path(docx_path).resolve(); inputs['docx'] = digest(docx_path)
            with ZipFile(docx_path) as z: xml = __import__("docx_logical_rows").canonicalize(ET.fromstring(z.read('word/document.xml')))
            for e in xml.xpath('//w:bookmarkStart', namespaces=NS): starts.setdefault(e.get('{'+W+'}name'), []).append(e)
        for fid, flow in flow_defs.items():
            check(ids(flow.get('sourceIds'), True), 'flow_sources', flowId=fid)
            drivers = index(flow.get('drivers'), 'id', 'flow_drivers'); phases = index(flow.get('phases'), 'id', 'flow_phases'); cases = index(flow.get('cases'), 'id', 'flow_cases')
            check(bool(phases) and bool(cases), 'flow_phase_case_nonempty', flowId=fid)
            for did, d in drivers.items():
                values = d.get('values')
                valid = isinstance(values, list) and bool(values) and all(isinstance(v, (str, int, float, bool)) and (not isinstance(v, str) or nonblank(v)) for v in values)
                check(valid and len(values) == len({json.dumps(v) for v in values}), 'flow_driver_values', flowId=fid, driverId=did)
                check(ids(d.get('sourceIds'), True), 'flow_driver_sources', driverId=did)
            for pid, phase in phases.items(): check(nonblank(phase.get('title')) and ids(phase.get('sourceIds'), True), 'flow_phase_basis', phaseId=pid)
            b = flow_bindings.get(fid, {}); owner = b.get('ownerId'); bound = index(b.get('cases'), 'caseId', 'flow_case_bindings')
            check(owner in interaction_owners, 'flow_common_owner', flowId=fid)
            check(set(cases) == set(bound), 'flow_cases_bound', flowId=fid, missing=sorted(set(cases)-set(bound)), extra=sorted(set(bound)-set(cases)))
            covered_values, covered_phases = set(), set()
            for cid, case in cases.items():
                phase = case.get('phaseId'); status = case.get('disposition'); conditions = case.get('conditions'); source_ids = case.get('sourceIds', [])
                check(phase in phases, 'flow_case_phase', caseId=cid); covered_phases.add(phase)
                check(status in ('included', 'unverified', 'excluded'), 'flow_case_disposition', caseId=cid)
                check(ids(source_ids, True) and bool(set(source_ids) & set(flow.get('sourceIds', []))), 'flow_case_sources', caseId=cid)
                check(nonblank(case.get('reason')), 'flow_case_basis', caseId=cid)
                if check(isinstance(conditions, list), 'flow_conditions_array', caseId=cid):
                    if drivers and not conditions:
                        check(case.get('conditionStatus') in ('unknown', 'not_applicable') and nonblank(case.get('conditionReason')), 'flow_empty_conditions_explained', caseId=cid)
                        if case.get('conditionStatus') == 'unknown':
                            pending.append({'code': 'flow_case_condition_unknown', 'flowId': fid, 'caseId': cid, 'reason': case.get('conditionReason')})
                    seen_drivers = set()
                    for cond in conditions:
                        if not check(isinstance(cond, dict), 'flow_condition_object', caseId=cid): continue
                        did = cond.get('driverId'); value = cond.get('value')
                        check(did in drivers and json.dumps(value) in {json.dumps(x) for x in drivers.get(did, {}).get('values', [])}, 'flow_condition_value', caseId=cid, driverId=did)
                        check(did not in seen_drivers, 'flow_condition_unique', caseId=cid, driverId=did); seen_drivers.add(did); covered_values.add((did, json.dumps(value)))
                targets = bound.get(cid, {}).get('itemIds', []); state_ids = case.get('stateIds', [])
                check(ids(targets), 'flow_case_item_ids', caseId=cid); check(ids(state_ids), 'flow_case_state_ids', caseId=cid)
                if status == 'included':
                    check(bool(targets) and bool(state_ids), 'included_phase_requires_rule_and_state', caseId=cid)
                    for sid in state_ids:
                        state = states.get(sid, {})
                        check(state.get('disposition') == 'included', 'flow_observed_state_registered', caseId=cid, stateId=sid)
                        check(bool(set(source_ids) & set(state.get('sourceIds', []))), 'flow_state_source_intersection', caseId=cid, stateId=sid)
                        check(bool(set(targets) & set(state_bindings.get(sid, {}).get('itemIds', []))), 'flow_state_body_binding', caseId=cid, stateId=sid)
                    for target in targets:
                        if check(target in items, 'flow_body_item_exists', caseId=cid, itemId=target):
                            check(within(item_owners[target], owner), 'phase_written_under_common_flow', caseId=cid, itemId=target, commonOwnerId=owner, actualOwnerId=item_owners[target])
                            check(bool(set(source_ids) & set(items[target].get('sourceIds', []))), 'flow_rule_source_intersection', caseId=cid, itemId=target)
                            if docx_path is not None:
                                found = starts.get(bm('rule', target), [])
                                if check(len(found) == 1, 'flow_word_rule_anchor', caseId=cid, itemId=target):
                                    own = starts.get(bm('ov' if item_owners[target] in top_pages else 'module', item_owners[target]), [])
                                    if check(len(own) == 1, 'flow_word_owner_anchor', caseId=cid, itemId=target):
                                        row = ancestor(own[0], 'tr'); tc = ancestor(found[0], 'tc'); cells = row.findall('{'+W+'}tc') if row is not None else []
                                        check(len(cells) == 3 and tc == cells[2], 'flow_word_rule_in_common_detail_cell', caseId=cid, itemId=target)
                else:
                    check(not targets, 'unobserved_case_not_written_as_rule', caseId=cid)
                    if status == 'unverified': pending.append({'code': 'flow_case_unverified', 'flowId': fid, 'caseId': cid, 'reason': case.get('reason')})
                cases_result.append({'flowId': fid, 'caseId': cid, 'disposition': status, 'phaseId': phase, 'itemIds': targets, 'stateIds': state_ids})
            for did, driver in drivers.items():
                for value in driver.get('values', []): check((did, json.dumps(value)) in covered_values, 'every_declared_setting_value_disposed', flowId=fid, driverId=did, value=value)
            check(set(phases) <= covered_phases, 'every_declared_phase_disposed', flowId=fid, missing=sorted(set(phases)-covered_phases))
        check(digest(model_path) == inputs['model'] and digest(inventory_path) == inputs['inventory'], 'interaction_inputs_stable')
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        check(False, 'interaction_read_error', error=str(exc))
    return result()

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('inventory', type=Path); p.add_argument('--model', type=Path, required=True); p.add_argument('--docx', type=Path); p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(); r = run(a.inventory, a.model, a.docx); a.out.parent.mkdir(parents=True, exist_ok=True); a.out.write_text(json.dumps(r, ensure_ascii=False, indent=2)); print(json.dumps({'status': r['status'], 'errors': len(r['errors']), 'pending': len(r['pending'])})); return int(not r['validationPassed'])
if __name__ == '__main__': raise SystemExit(main())
