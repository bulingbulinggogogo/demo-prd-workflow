"""Guard accepted navigation entries, local parentage, and release names."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from datetime import datetime
import re

from lxml import etree as ET
from docx_structure_contract_audit import NS, W, bookmark_name, paragraph_text, title


def audit(inventory, model, docx_path=None):
    errors = []

    def check(ok, code, **info):
        if not ok:
            errors.append(dict(code=code, **info))
        return ok

    plan = inventory.get('entryHierarchy')
    if not check(isinstance(plan,dict), 'entry_hierarchy_contract_required'):
        return errors

    def source_matches(proof):
        try:
            raw = Path(proof['path']).read_bytes()
            return sha256(raw).hexdigest()==proof['sha256'] and bool(proof['contains']) and proof['contains'].encode() in raw
        except (KeyError, TypeError, OSError):
            return False

    product = {c.get('navigationRootId'): c for c in model['chapters'] if c.get('chapterType')=='product'}
    roots = plan.get('roots', [])
    root_ids = [r.get('rootId') for r in roots]
    check(len(root_ids)==len(set(root_ids)) and set(root_ids)==set(product), 'entry_hierarchy_all_navigation_roots')
    nodes = {}
    for root in roots:
        root_id = root['rootId']
        chapter = product.get(root_id, {})
        pages = chapter.get('pages', [])
        expected = root.get('entries', [])
        check([p.get('interfaceKey') for p in pages]==[e.get('key') for e in expected],
              'only_confirmed_navigation_targets_are_page_sections', rootId=root_id)
        for entry in expected:
            check(source_matches(entry.get('source',{})), 'root_navigation_entry_source_required', key=entry.get('key'))
        def walk(items,parent):
            for node in items:
                nodes[node.get('interfaceKey')] = (node,parent)
                walk(node.get('modules',[]),node.get('interfaceKey'))
        walk(pages,root_id)

    # Common workspaces are not product navigation roots, but their local
    # controls and dialogs obey the same direct-parent contract.
    def walk_common(items,parent):
        for node in items:
            nodes[node.get('interfaceKey')] = (node,parent)
            walk_common(node.get('modules',[]),node.get('interfaceKey'))
    for chapter in model.get('chapters',[]):
        if chapter.get('chapterType') == 'shared':
            walk_common(chapter.get('pages',[]),chapter.get('id'))

    actual = {}
    if docx_path:
        with ZipFile(docx_path) as archive:
            doc = __import__("docx_logical_rows").canonicalize(ET.fromstring(archive.read('word/document.xml')))
        for marker in doc.xpath('//w:bookmarkStart',namespaces=NS):
            actual.setdefault(marker.get(f'{{{W}}}name'),[]).append(marker.getparent())

    def in_word(kind, identity, token):
        ps=actual.get(bookmark_name(kind,identity),[])
        return len(ps)==1 and token in paragraph_text(ps[0])

    claimed = set()
    for item in plan.get('protectedChildren', []):
        key = item.get('key')
        node, parent = nodes.get(key, ({},None))
        expected = item.get('parentKey')
        check(bool(key) and key not in claimed and source_matches(item.get('source',{})),
              'entry_relation_supported_by_evidence', key=key)
        claimed.add(key)
        if not check(bool(node) and parent==expected and expected in nodes,
                     'entry_subview_or_dialog_under_triggering_parent', key=key, expected=expected, actual=parent):
            continue
        check(not item.get('displayId') or item['displayId']==node.get('displayId',node['id']),
              'approved_local_number_preserved', key=key)
        if docx_path:
            p = nodes[parent][0]
            anchor='heading' if model.get('schemaVersion') in ('0.3.11','0.3.12') and node.get('outlineSection') else 'module'
            check(in_word(anchor,node['id'],title(node)) and
                  in_word('child',f"{p['id']}__{node['id']}",title(node)),
                  'entry_actual_word_parent_summary_and_row', key=key)
    return errors


def validate_delivery_names(plan, paths):
    """Validate final Word and confirmation paths with their stable series names."""
    expected = plan['series']
    version = plan['version']
    if not re.fullmatch(r'v[1-9]\d*',version):
        raise ValueError('交付版本号须单独递增')
    if set(paths)!=set(expected):
        raise ValueError('正式交付件与命名约定不一致')
    for kind, path in paths.items():
        basename=Path(path).name
        ext=expected[kind]['extension']
        prefix=expected[kind]['stem']
        found=re.fullmatch(re.escape(prefix+'_'+version)+r'_(\d{6}_\d{4})'+re.escape(ext),basename)
        if not found or re.search(r'[\\:*?"<>|]',basename):
            raise ValueError(f'{kind} 文件名未遵循核定主体、独立版本号和北京时间格式')
        datetime.strptime(found[1],'%y%m%d_%H%M')
    return True
