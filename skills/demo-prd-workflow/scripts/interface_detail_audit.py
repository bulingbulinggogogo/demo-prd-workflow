"""Audit source-backed layout, row/column details, dormant actions and entry context."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from lxml import etree as ET
from docx_structure_contract_audit import NS, W, bookmark_name, paragraph_text

FAMILIES = ('search', 'filter', 'hover', 'actions', 'pagination', 'empty')
NAV_ROLES = {'primary_navigation', 'context_navigation'}


def audit(inventory, model, docx_path=None):
    errors = []
    cache = {}

    def demand(condition, code, **detail):
        if not condition:
            errors.append(dict(code=code, **detail))
        return bool(condition)

    def index(rows, field):
        values = {}
        if not demand(isinstance(rows,list), 'detail_registry_array', field=field):
            return values
        for row in rows:
            key = row.get(field) if isinstance(row,dict) else None
            if demand(isinstance(key,str) and bool(key.strip()) and key not in values, 'detail_identity', key=key, field=field):
                values[key] = row
        return values

    def evidence(row):
        for proof in row.get('sources', []):
            path, token = proof.get('path'),proof.get('contains')
            if not demand(bool(path and token and proof.get('sha256')), 'detail_source_locator_required', id=row.get('id')):
                continue
            if path not in cache:
                try:
                    cache[path] = Path(path).read_bytes()
                except OSError:
                    cache[path] = b''
            raw = cache[path]
            demand(sha256(raw).hexdigest()==proof['sha256'] and token.encode() in raw,
                   'detail_source_mismatch', id=row.get('id'), locator=token)
        demand(bool(row.get('sources')), 'detail_source_evidence_required', id=row.get('id'))

    structure = inventory.get('interfaceStructure', {})
    details = inventory.get('interfaceDetails')
    if not demand(isinstance(details,dict), 'independent_interface_details_required'):
        return errors

    sources = {}
    def visit_source(part, parent=None):
        key=part['id']
        demand(key not in sources, 'detail_structure_identity_unique', id=key)
        sources[key]=(part,parent)
        for child in part.get('parts',[]):
            visit_source(child,key)
    for page in structure.get('pages',[]):
        visit_source(page)

    by_key={}
    items={}
    item_owners={}
    def visit(node, parent=None):
        key=node.get('interfaceKey')
        if key:
            by_key[key]=(node,parent)
        for group in node.get('groups',[]):
            items[group['id']]=group
            item_owners[group['id']]=key
            for item in group.get('items',[]):
                items[item['itemId']]=item
                item_owners[item['itemId']]=key
        for child in node.get('modules',[]):
            visit(child,key)
    for chapter in model.get('chapters',[]):
        for page in chapter.get('pages',[]):
            visit(page)

    word_rules={}
    if docx_path:
        with ZipFile(docx_path) as bundle:
            xml=__import__("docx_logical_rows").canonicalize(ET.fromstring(bundle.read('word/document.xml')))
        for start in xml.xpath('//w:bookmarkStart',namespaces=NS):
            name=start.get(f'{{{W}}}name')
            word_rules.setdefault(name,[]).append(start.getparent())

    def anchored_text(kind, identity, authored):
        if not docx_path:
            return authored
        paragraphs=word_rules.get(bookmark_name(kind,identity),[])
        if not demand(len(paragraphs)==1,'detail_word_anchor',id=identity,kind=kind):
            return ''
        rendered=paragraph_text(paragraphs[0])
        demand(rendered==authored or kind=='child' and authored in rendered,'detail_word_text',id=identity,kind=kind)
        return rendered

    shell=model.get('interfaceOverview',{})
    global_roles=index(details.get('navigation'), 'regionId')
    actual_regions={r['id']:r for r in shell.get('interfaceRegions',[])}
    source_regions={r['id']:r for r in structure.get('regions',[])}
    expected_nav={i for i,region in source_regions.items() if region.get('role') in NAV_ROLES}
    demand(set(global_roles)==expected_nav,'all_global_navigation_regions_documented', expected=sorted(expected_nav))
    if structure.get('mode')=='shared_shell':
        demand(bool(expected_nav) or bool(details.get('navigationAbsence')),'global_navigation_review')
    for region_id,record in global_roles.items():
        evidence(record)
        region=actual_regions.get(region_id,{})
        demand(record.get('role')==region.get('role')==source_regions.get(region_id,{}).get('role'),
               'global_navigation_role',id=region_id)
        text=anchored_text('child',shell['id']+'__'+region_id,region.get('summary',''))
        demand(bool(record.get('requiredText')) and all(s in text for s in record['requiredText']),
               'global_navigation_behavior_covered',id=region_id)

    bindings=model.get('interfaceDetailBindings',{})
    declared_tables=index(details.get('tables'),'partId')
    actual_tables=index(bindings.get('tables'),'partId')
    table_parts={key for key,(part,_) in sources.items() if part.get('kind')=='table'}
    demand(set(declared_tables)==table_parts==set(actual_tables),'every_table_has_owned_schema', expected=sorted(table_parts))
    for key,table in declared_tables.items():
        evidence(table)
        binding=actual_tables.get(key,{})
        expected=table.get('columns')
        ids=binding.get('columnItemIds',[])
        group_id=binding.get('columnParentId')
        demand(isinstance(expected,list) and bool(expected) and len(ids)==len(expected) and len(set(ids))==len(ids),
               'table_columns_count_and_uniqueness',id=key)
        demand(item_owners.get(group_id)==key,'table_columns_parent_in_own_table',id=key)
        for label,item_id in zip(expected if isinstance(expected,list) else [],ids):
            item=items.get(item_id,{})
            text=anchored_text('rule',item_id,item.get('text',''))
            demand(item_owners.get(item_id)==key and item.get('parentId')==group_id and
                   item.get('label','').strip()==label and text.lstrip().startswith(label),
                   'table_column_order_label_and_owner',id=key,column=label)
        node=by_key.get(key, ({},None))[0]
        printed=[i['itemId'] for g in node.get('groups',[]) for i in g['items'] if i.get('parentId')==group_id]
        demand(printed==ids,'table_printed_column_sequence',id=key)
        facts=index(table.get('facts'),'id')
        assigned=binding.get('factItemIds',{})
        checked=table.get('reviewedFamilies')
        demand(isinstance(checked,dict) and set(checked)==set(FAMILIES) and all(checked.values()),
               'table_review_includes_filters_hover_actions_and_absence',id=key)
        if isinstance(checked, dict):
            for family, review in checked.items():
                valid = isinstance(review, dict) and review.get('status') in ('present', 'absent') and bool(review.get('reason'))
                demand(valid, 'table_family_explicit_source_decision', id=key, family=family)
                if not valid:
                    continue
                evidence(dict(id=key+'__'+family, sources=review.get('sources', [])))
                expected_facts = review.get('factIds', [])
                demand(isinstance(expected_facts,list) and len(expected_facts)==len(set(expected_facts))
                       and all(fid in facts for fid in expected_facts)
                       and (bool(expected_facts) if review['status']=='present' else not expected_facts),
                       'table_family_present_requires_local_facts', id=key, family=family)
        demand(set(facts)==set(assigned),'table_actions_and_dormant_facts_mapped',id=key)
        for fact_id,fact in facts.items():
            evidence(fact)
            item_id=assigned.get(fact_id)
            item=items.get(item_id,{})
            column=fact.get('column')
            parent_id=ids[expected.index(column)] if isinstance(expected,list) and column in expected and len(ids)==len(expected) else None
            if column is not None:
                demand(parent_id is not None and item.get('parentId')==parent_id,
                       'table_control_under_actual_column',id=fact_id,column=column)
            owner=fact.get('ownerKey',key)
            text=anchored_text('rule',item_id,item.get('text','')) if item_id else ''
            demand(item_owners.get(item_id)==owner and bool(fact.get('requiredText')) and
                   all(term in text for term in fact['requiredText']), 'table_control_effect_and_text',id=fact_id)

    declared_entries=index(details.get('entries'),'targetId')
    actual_entries=index(bindings.get('entries'),'targetId')
    target_parts={key for key,(part,_) in sources.items() if part.get('kind')=='subpage'}
    demand(set(declared_entries)==target_parts==set(actual_entries),'every_subpage_has_entry_return_contract',ids=sorted(target_parts))

    def beneath(key,parent_key):
        seen=set()
        while key in by_key and key not in seen:
            seen.add(key)
            key=by_key[key][1]
            if key==parent_key:
                return True
        return False
    for target,edge in declared_entries.items():
        evidence(edge)
        origin=edge.get('originId')
        entry=actual_entries.get(target,{})
        returned=edge.get('returnToId')
        route_valid=bool(returned) and returned==entry.get('returnToId')
        if model.get('schemaVersion') not in ('0.3.8','0.3.9', '0.3.10', '0.3.11', '0.3.12'):
            route_valid=route_valid and returned==origin
        demand(origin in by_key and beneath(target,origin) and route_valid,
               'subpage_retains_origin_and_return_context',id=target,origin=origin)
        for side,tokens in [('entry',edge.get('entryText')),('return',edge.get('returnText'))]:
            item_id=entry.get(side+'ItemId')
            text=anchored_text('rule',item_id,items.get(item_id,{}).get('text','')) if item_id else ''
            demand(item_owners.get(item_id)==target and bool(tokens) and all(token in text for token in tokens),
                   'subpage_trigger_return_text',id=target,side=side)
        distinguish=edge.get('distinctFeatures',[])
        node=by_key.get(target,({} ,None))[0]
        child_labels={part.get('title') for part in node.get('modules',[])}
        stated=bool(distinguish) or model.get('schemaVersion') in ('0.3.8','0.3.9', '0.3.10', '0.3.11', '0.3.12')
        demand(stated and set(distinguish)<=child_labels,
               'subpage_actual_layout_differences_preserved',id=target)
    return errors
