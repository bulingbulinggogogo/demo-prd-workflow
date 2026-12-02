"""Check the independent source typing and cross-page links of a fresh PRD."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from lxml import etree as ET

from docx_structure_contract_audit import NS, W, bookmark_name, owners, paragraph_text
from outline_structure import display_identifier, index


def audit(inventory, model, docx_path=None):
    if inventory.get('authoringMode') != 'fresh':
        return []
    errors = []

    def check(ok, code, identity=None):
        if not ok:
            errors.append(dict(code=code, id=identity))

    baseline = inventory.get('sourceBaseline', {})
    try:
        verified_source = sha256(Path(baseline['path']).read_bytes()).hexdigest() == baseline['sha256']
    except (KeyError, OSError, TypeError):
        verified_source = False
    check(verified_source, 'original_baseline_matches')
    check(not inventory.get('deliveryScope', {}).get('baselineModel')
          and not inventory.get('referenceFigureIds'), 'historical_authoring_inputs_excluded')
    entity_map = {node['id']: node for node in owners(model)}
    interface = {node.get('interfaceKey'): node for node in entity_map.values() if node.get('interfaceKey')}
    outline = index(model)[0]
    actual = {}
    if docx_path is not None:
        with ZipFile(docx_path) as doc:
            xml = __import__("docx_logical_rows").canonicalize(ET.fromstring(doc.read('word/document.xml')))
        for element in xml.xpath('//w:bookmarkStart', namespaces=NS):
            name = element.get(f'{{{W}}}name')
            actual.setdefault(name, []).append(element.getparent())

    def anchor(kind, identity):
        matches = actual.get(bookmark_name(kind, identity), [])
        return matches[0] if len(matches) == 1 else None

    page_tabs = {}

    def visit(children, parent):
        for part in children:
            key, kind = part['id'], part.get('kind')
            entity = interface.get(key, {})
            if kind == 'tab':
                check(part.get('tabScope') in ('page', 'local'), 'tab_scope_declared_from_interface', key)
                if part.get('tabScope') == 'page':
                    page_tabs.setdefault(parent, []).append(entity)
            if kind in ('tab', 'subpage'):
                should_section = kind == 'subpage' or part.get('tabScope') == 'page'
                check(bool(entity.get('outlineSection')) == should_section, 'content_page_matches_outline', key)
                if should_section and docx_path is not None and entity:
                    heading = anchor('heading', entity['id'])
                    check(heading is not None and bool(heading.xpath('./w:pPr/w:outlineLvl|./w:pPr/w:pStyle', namespaces=NS)),
                          'content_page_has_actual_word_outline', key)
            if part.get('triggerOwnerKey'):
                check(part['triggerOwnerKey'] == parent, 'overlay_under_trigger_owner', key)
            visit(part.get('parts', []), key)

    for page in inventory.get('interfaceStructure', {}).get('pages', []):
        visit(page.get('parts', []), page['id'])

    reviewed_hosts = set()
    for host in inventory.get('tabHostInventories', []):
        host_key = host.get('hostKey')
        check(host_key and host_key not in reviewed_hosts, 'page_tab_host_unique', host_key)
        reviewed_hosts.add(host_key)
        evidence = host.get('evidence', {})
        try:
            valid_evidence = (evidence.get('kind') in ('runtime', 'active_source')
                              and sha256(Path(evidence['path']).read_bytes()).hexdigest() == evidence['sha256'])
        except (KeyError, OSError, TypeError):
            valid_evidence = False
        check(valid_evidence, 'page_tab_inventory_has_source', host_key)
        expected = host.get('orderedLabels', [])
        declared = page_tabs.get(host_key, [])
        check(bool(expected) and [tab.get('title') for tab in declared] == expected,
              'page_tab_inventory_matches_outline', host_key)
        if docx_path is not None:
            headings = [anchor('heading', tab['id']) for tab in declared if tab]
            native_order = [len(heading.xpath('preceding::w:p', namespaces=NS)) for heading in headings if heading is not None]
            titles_match = all(expected_label in paragraph_text(heading) for expected_label, heading in zip(expected, headings)
                               if heading is not None)
            check(len(native_order) == len(expected) and native_order == sorted(set(native_order)) and titles_match,
                  'page_tab_inventory_matches_word_order', host_key)
    for host_key in sorted(set(page_tabs) - reviewed_hosts):
        check(False, 'page_tab_host_inventory_required', host_key)

    for edge in inventory.get('navigationLinks', []):
        check(bool(edge.get('sectionId')) and 'targetSectionId' not in edge, 'navigation_link_uses_canonical_section_id', edge.get('itemId'))
        start, end, item = edge.get('ownerId'), edge.get('sectionId'), edge.get('itemId')
        target = entity_map.get(end, {})
        source_items = {r['itemId']:r.get('text','') for group in entity_map.get(start,{}).get('groups', [])
                        for r in group.get('items',[])}
        text = source_items.get(item, '')
        if docx_path is not None:
            rule = anchor('rule', item)
            text = paragraph_text(rule) if rule is not None else ''
        section_number = display_identifier(model, target) if target else ''
        kind=edge.get('linkKind','navigation')
        target_valid=end in outline if kind=='navigation' else end in entity_map if kind=='shared_rules' else False
        check(target_valid and start != end and bool(section_number)
              and section_number in text and target['title'] in text, 'entry_links_to_numbered_section', item)

    targets = set(inventory.get('frontOnlyReferences', []))
    front_owner = model.get('interfaceOverview', {})
    front = front_owner.get('id')
    if targets:
        terms = inventory.get('frontEntryRequiredText', [])
        intro = front_owner.get('summary', '')
        if docx_path is not None:
            bound_intro = anchor('summary', front)
            intro = paragraph_text(bound_intro) if bound_intro is not None else ''
        check(bool(terms) and all(term in intro for term in terms), 'global_entry_described_in_intro', front)
    for node in entity_map.values():
        for ref in node.get('sharedRefs', []):
            if ref.get('targetId') in targets:
                check(node['id'] == front, 'global_entry_only_in_front_matter', node['id'])

    return errors
