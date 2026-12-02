"""Compare the interface inventory to the author model and actual Word layout."""
from pathlib import Path
from zipfile import ZipFile
import hashlib

from lxml import etree as ET

from docx_structure_contract_audit import NS, W, bookmark_name, paragraph_text

PART_KINDS = {'region', 'tab', 'tab_group', 'dialog', 'drawer', 'overlay', 'mode', 'flow', 'state', 'subpage', 'toolbar', 'table', 'body', 'header', 'popover'}


def audit(inventory, model, docx_path=None):
    errors = []
    files = {}

    def check(condition, code, **details):
        if not condition:
            errors.append({'code': code, **details})
        return bool(condition)

    def index(rows, key, code):
        result = {}
        if check(isinstance(rows, list), code):
            for row in rows:
                identity = row.get(key) if isinstance(row, dict) else None
                if check(isinstance(identity, str) and identity.strip() and identity not in result, code, identity=identity):
                    result[identity] = row
        return result

    def proof(entry):
        proof = entry.get('evidence', {})
        path, digest = proof.get('path'), proof.get('sha256')
        locator = proof.get('locator')
        if not check(bool(path and digest and locator), 'interface_evidence_required', identity=entry.get('id')):
            return
        if path not in files:
            try:
                files[path] = Path(path).read_bytes()
            except OSError:
                files[path] = b''
        data = files[path]
        anchor = proof.get('contains')
        check(bool(data) and hashlib.sha256(data).hexdigest() == digest and
              (anchor is None or bool(anchor) and anchor.encode() in data),
              'interface_evidence_mismatch', identity=entry.get('id'), locator=locator)

    structure = inventory.get('interfaceStructure')
    if not check(isinstance(structure, dict), 'independent_interface_structure_required'):
        return errors
    mode = structure.get('mode')
    check(mode in ('shared_shell', 'direct_entry') and bool(structure.get('reason')),
          'interface_mode_and_basis_required')
    shell = model.get('interfaceOverview')
    navigation = model.get('productOverview')
    if mode == 'shared_shell':
        expected = index(structure.get('regions'), 'id', 'interface_region_identity')
        actual = index(shell.get('interfaceRegions') if shell else None, 'id', 'word_interface_region_identity')
        check(bool(expected) and list(actual) == list(expected), 'interface_region_order')
        for region_id, region in expected.items():
            proof(region)
            check(region['title'] == actual.get(region_id, {}).get('title'),
                  'interface_region_title', identity=region_id)
        nav_region = expected.get(structure.get('navigationRegionId'))
        if inventory.get('structureBasis', {}).get('mode') == 'navigation':
            check(bool(nav_region) and bool(navigation) and navigation['title'] == nav_region['title'],
                  'navigation_belongs_under_interface_region')
            declared = structure.get('menuDescriptions')
            check(isinstance(declared, dict) and set(declared) == {r['id'] for r in inventory.get('navigationRoots', [])}
                  and bool(navigation) and navigation.get('menuDescriptions') == declared
                  and navigation.get('compositionMode') != 'names_only',
                  'navigation_menu_description_matches_inventory')
    elif mode == 'direct_entry':
        check(not shell, 'direct_entry_has_no_invented_shell')

    pages = index(structure.get('pages'), 'id', 'interface_page_identity')
    surfaces = {s['id']:s for s in inventory.get('surfaces', [])}
    bindings = {b['surfaceId']:b['entityId'] for b in model.get('coverageBindings', {}).get('surfaces', [])}
    model_pages = index([p for c in model['chapters'] for p in c['pages']], 'interfaceKey', 'model_page_interface_identity')
    check(bool(pages) and set(pages) == set(model_pages), 'independent_pages_match_model')
    entity_pairs = []

    def compare_parts(expected, actual, parent):
        expected_parts = index(expected, 'id', 'interface_part_identity')
        actual_parts = index(actual, 'interfaceKey', 'model_module_interface_identity')
        check(list(actual_parts) == list(expected_parts), 'direct_page_or_module_parts_match',
              parent=parent['id'], expected=list(expected_parts), actual=list(actual_parts))
        for part_id, part in expected_parts.items():
            proof(part)
            entity = actual_parts.get(part_id)
            check(part.get('kind') in PART_KINDS, 'interface_part_kind', identity=part_id)
            if entity is None:
                continue
            check(entity['title'] == part['title'], 'module_title_matches_interface', identity=part_id)
            check(entity.get('interfaceKind') == part['kind'], 'module_kind_matches_interface', identity=part_id)
            entity_pairs.append((parent, entity))
            compare_parts(part.get('parts', []), entity.get('modules', []), entity)

    for page_id, page in pages.items():
        proof(page)
        entity = model_pages.get(page_id)
        if entity is None:
            continue
        surface = surfaces.get(page.get('surfaceId'), {})
        check(surface.get('kind') == 'page' and surface.get('disposition') == 'included'
              and bindings.get(page.get('surfaceId')) == entity['id'],
              'interface_page_matches_real_surface', identity=page_id)
        check(entity['title'] == page['title'], 'page_title_matches_interface', identity=page_id)
        compare_parts(page.get('parts'), entity.get('modules', []), entity)

    if docx_path is not None:
        with ZipFile(docx_path) as archive:
            xml = __import__("docx_logical_rows").canonicalize(ET.fromstring(archive.read('word/document.xml')))
        paragraphs = list(xml.iter(f'{{{W}}}p'))
        order = {p:i for i,p in enumerate(paragraphs)}
        bookmarks = {}
        for element in xml.xpath('//w:bookmarkStart', namespaces=NS):
            bookmarks.setdefault(element.get(f'{{{W}}}name'), []).append(element.getparent())

        def read(kind, identity):
            items = bookmarks.get(bookmark_name(kind, identity), [])
            if check(len(items) == 1, 'interface_word_anchor_unique', identity=identity, kind=kind):
                return items[0]
            return None

        if shell and navigation:
            overview = read('ov', shell['id'])
            nav = read('ov', navigation['id'])
            if overview is not None and nav is not None:
                check(overview.getparent().getparent().getparent() == nav.getparent().getparent().getparent()
                      and order[overview] < order[nav], 'word_interface_precedes_navigation_in_same_overview')
            for region in shell['interfaceRegions']:
                region_p = read('child', shell['id']+'__'+region['id'])
                if region_p is not None and nav is not None:
                    check(order[region_p] < order[nav], 'word_region_visible_before_navigation',
                          identity=region['id'])
        for parent, entity in entity_pairs:
            parent_p = read('child', parent['id']+'__'+entity['id'])
            kind='heading' if model.get('schemaVersion') in ('0.3.11','0.3.12') and entity.get('outlineSection') else 'module'
            module_p = read(kind, entity['id'])
            if parent_p is not None and module_p is not None:
                check(entity['title'] in paragraph_text(parent_p) and
                      entity['title'] in paragraph_text(module_p) and
                      order[parent_p] < order[module_p],
                      'word_module_identified_under_actual_parent', identity=entity['id'])
    return errors
