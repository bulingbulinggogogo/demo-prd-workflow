"""Check independently specified UI labels and rule hierarchy in the model and Word."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from collections import defaultdict
import re
from lxml import etree as ET

from docx_structure_contract_audit import NS, W, bookmark_name, owners, paragraph_text, direct_children


def normalized(value):
    # Whitespace can reflect layout (such as line breaks in form labels).
    return re.sub(r'\s+', '', value or '')


def audit(inventory, model, docx_path=None):
    errors = []

    def check(ok, code, **detail):
        if not ok:
            errors.append(dict(code=code, **detail))
        return ok

    contract = inventory.get('writtenStructure')
    if not check(isinstance(contract,dict) and bool(contract.get('basis')), 'written_structure_source_plan_required'):
        return errors
    modules = {o['interfaceKey']:o for o in owners(model) if o.get('interfaceKey')}
    expected_owners = contract.get('surfaces', [])
    if not check(isinstance(expected_owners,list) and bool(expected_owners), 'written_structure_reviewed_surfaces_required'):
        return errors
    seen_owners = set()
    raw_by_path = {}
    bookmarks = defaultdict(list)
    if docx_path:
        with ZipFile(docx_path) as z:
            root = __import__("docx_logical_rows").canonicalize(ET.fromstring(z.read('word/document.xml')))
        for p in root.xpath('//w:bookmarkStart',namespaces=NS):
            bookmarks[p.get(f'{{{W}}}name')].append(p.getparent())

    def source_valid(record):
        if not isinstance(record,dict) or not record.get('path') or not record.get('contains'):
            return False
        path=record['path']
        if path not in raw_by_path:
            try:
                raw_by_path[path]=Path(path).read_bytes()
            except OSError:
                raw_by_path[path]=b''
        raw=raw_by_path[path]
        return bool(raw and sha256(raw).hexdigest()==record.get('sha256') and record['contains'].encode() in raw)

    def get_anchor(kind,key):
        ps=bookmarks[bookmark_name(kind,key)]
        return ps[0] if len(ps)==1 else None

    def ancestor(element, name):
        while element is not None and element.tag!=f'{{{W}}}{name}':
            element=element.getparent()
        return element

    for surface in expected_owners:
        key=surface.get('ownerKey')
        if not check(key in modules and key not in seen_owners,'written_structure_unique_local_owner',ownerKey=key):
            continue
        seen_owners.add(key)
        owner=modules[key]
        groups=owner.get('groups',[])
        items={}
        order={}
        parent_is_group={g['id'] for g in groups}
        for group in groups:
            for item in group['items']:
                order[item['itemId']]=len(order)
                items[item['itemId']]=item
        expected={}
        placements={}
        claimed=set()
        # Top-level page rows use the overview anchor; nested tab/subpage rows use module.
        top_page_ids={p.get('id') for c in model.get('chapters',[]) for p in c.get('pages',[]) if p.get('id')}
        owner_anchor_kind='ov' if owner['id'] in top_page_ids else 'module'
        module_anchor=get_anchor(owner_anchor_kind,owner['id']) if docx_path else None
        module_row=ancestor(module_anchor,'tr')
        if docx_path:
            check(module_row is not None,'written_structure_actual_word_owner',ownerKey=key)

        for part in surface.get('parts', []):
            id=part.get('key')
            item_id=part.get('itemId')
            if not check(id and id not in expected and item_id in items and item_id not in claimed,
                         'written_structure_distinct_rule_per_part',ownerKey=key,key=id):
                continue
            expected[id]=part
            placements[id]=item_id
            claimed.add(item_id)
            role=part.get('role')
            check(role in ('ui_section','field','action','state','feedback'), 'written_structure_precise_part_role',key=id)
            evidence=part.get('source')
            label=part.get('label')
            ok=check(source_valid(evidence) and bool(label), 'written_structure_source_label_proof',ownerKey=key,key=id)
            if ok and part.get('nameKind')=='ui':
                check(normalized(label) in normalized(re.sub(r'<br\s*/?>', '', evidence['contains'], flags=re.I)),
                      'written_structure_ui_label_from_evidence_excerpt',ownerKey=key,key=id)
            elif ok:
                check(part.get('nameKind')=='descriptive' and bool(part.get('labelReason')),
                      'written_structure_descriptive_label_basis',ownerKey=key,key=id)
            item=items[item_id]
            prefix=item.get('label','')
            check(normalized(prefix)==normalized(label),
                  'written_structure_exact_label',ownerKey=key,key=id,expected=label,actual=prefix.strip())
            if part.get('requiredText') and part.get('detailLocation')!='branch':
                check(all(phrase in item['text'] for phrase in part['requiredText']),
                      'written_structure_expected_local_information',ownerKey=key,key=id)
            if docx_path:
                word=get_anchor('rule',item_id)
                check(word is not None and module_row is not None and ancestor(word,'tr')==module_row,
                      'written_structure_part_in_actual_local_row',ownerKey=key,key=id)
                if word is not None:
                    text=paragraph_text(word)
                    check(normalized(text).startswith(normalized(label)) and
                          (part.get('detailLocation')=='branch' or all(phrase in text for phrase in part.get('requiredText',[]))),
                          'written_structure_exact_label_and_information_in_word',ownerKey=key,key=id)
        for region in surface.get('requiredInlineRegions', []):
            matches = [p for p in expected.values() if p.get('sourceKey') == region.get('id')]
            check(len(matches) == 1 and matches[0].get('role') == 'ui_section',
                  'written_structure_source_region_written_once', ownerKey=key, sourceKey=region.get('id'))
            if len(matches) == 1:
                check(matches[0].get('label') == region.get('title'),
                      'written_structure_source_region_exact_title', ownerKey=key, sourceKey=region.get('id'))
        for item in items.values():
            text = item.get('text', '')
            check(text.count('“') == text.count('”') and text.count('‘') == text.count('’'),
                  'written_structure_quoted_copy_kept_together', ownerKey=key, itemId=item['itemId'])
            check(not re.search(r'展示或维护当前对象的|展示当前记录对应的|列出显示、触发和结果|展示当前操作所需内容|提供本页新增或搜索入口，目标页面及结果按下文定义|应独立成页|按当前对象、编辑模式及数据条件处理下列行为|按实际区域、字段和操作说明当前界面', item.get('text', '')),
                  'written_structure_placeholder_rule', ownerKey=key, itemId=item['itemId'])
        def descendants(id):
            out=[]
            for iid,child in items.items():
                if child.get('parentId')==id:
                    out.append(iid)
                    out.extend(descendants(iid))
            return out

        for id,part in expected.items():
            iid=placements[id]
            branch=descendants(iid) if part.get('detailLocation')=='branch' else []
            required=part.get('requiredText',[])
            if branch:
                context=[items[n]['text'] for n in [iid,*branch]]
                check(all(any(phrase in line for line in context) for phrase in required),
                      'written_structure_expected_branch_information',ownerKey=key,key=id)
                if docx_path:
                    context=[paragraph_text(doc) for n in [iid,*branch] if (doc:=get_anchor('rule',n)) is not None]
                    check(all(any(phrase in line for line in context) for phrase in required),
                          'written_structure_branch_information_in_word',ownerKey=key,key=id)

        seen_positions={}
        for id, part in expected.items():
            iid=placements[id]
            item=items[iid]
            parent=part.get('parentKey')
            actual_parent=item.get('parentId')
            direct=parent in placements and actual_parent==placements[parent] if parent else actual_parent in parent_is_group
            check(direct, 'written_structure_direct_parent',ownerKey=key,key=id,parentKey=parent)
            if parent:
                if parent in placements:
                    check(order[placements[parent]]<order[iid], 'written_structure_parent_precedes_child',ownerKey=key,key=id)
            check(order[iid]>seen_positions.get(parent,-1),'written_structure_sibling_order',ownerKey=key,key=id)
            seen_positions[parent]=order[iid]
            if docx_path:
                word=get_anchor('rule',iid)
                level=word.xpath('./w:pPr/w:numPr/w:ilvl/@w:val',namespaces=NS) if word is not None else []
                check(level==[str(item['level'])],'written_structure_native_paragraph_level',ownerKey=key,key=id)
                if parent in placements and word is not None:
                    parent_word=get_anchor('rule',placements[parent])
                    siblings=list(word.getparent()) if parent_word is not None and parent_word.getparent()==word.getparent() else []
                    actual_id=None
                    for elem in reversed(siblings[:siblings.index(word)] if siblings else []):
                        depth=elem.xpath('./w:pPr/w:numPr/w:ilvl/@w:val',namespaces=NS)
                        if depth and int(depth[0])<item['level']:
                            actual_id=elem
                            break
                    check(actual_id is not None and actual_id is parent_word,
                          'written_structure_actual_direct_parent',ownerKey=key,key=id)
        branch_parents={p['parentKey'] for p in expected.values() if p.get('parentKey')}
        for id in branch_parents & set(expected):
            item=items[placements[id]]
            body=item['text'][len(item.get('label','')):]
            check(bool(normalized(body).strip('。；，：')),
                  'written_structure_parent_introduces_branch',ownerKey=key,key=id)
    for overview in contract.get('componentOverviews', []):
        key=overview['ownerKey']
        owner=modules.get(key)
        expected=overview.get('childTitles',[])
        if not check(owner is not None and source_valid(overview.get('source')),
                     'written_structure_source_backed_overview',ownerKey=key):
            continue
        children=direct_children(owner)
        check([c.get('title') for c in children]==expected,
              'written_structure_overview_only_actual_interfaces',ownerKey=key)
        if docx_path:
            row=ancestor(get_anchor('ov' if owner['id'] in {p.get('id') for c in model.get('chapters',[]) for p in c.get('pages',[]) if p.get('id')} else 'module',owner['id']),'tr')
            seen=[]
            for child in children:
                paragraph=get_anchor('child',owner['id']+'__'+child['id'])
                if paragraph is not None and ancestor(paragraph,'tr')==row and child.get('title') in paragraph_text(paragraph):
                    seen.append(child['title'])
            check(seen==expected,'written_structure_actual_overview_labels',ownerKey=key)
    from literal_options_audit import audit as audit_literal_options
    errors.extend(audit_literal_options(inventory,model,docx_path))
    return errors
