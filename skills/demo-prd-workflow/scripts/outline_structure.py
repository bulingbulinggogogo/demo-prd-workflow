"""Separate document sections from feature references and paragraph bullets."""
from functools import lru_cache


def in_scope_order(entries, order):
    if not order:
        return entries
    by_id = {entry[0]: entry for entry in entries}
    if len(order) != len(by_id) or set(order) != by_id.keys():
        raise ValueError('outlineOrder 必须完整列出本章下一层实际页面，一次且仅一次')
    return [by_id[identifier] for identifier in order]


@lru_cache(maxsize=8)
def _compute(tree):
    sections = {}
    modules = {}
    section_chapters = {}

    def scan(nodes, numbers, chapter, shared, order=()):
        deferred = []
        def collect(items):
            for identifier, is_section, children, outline_order in items:
                if is_section:
                    deferred.append((identifier,children,outline_order))
                else:
                    modules[identifier] = f'M{len(modules) + 1}'
                    collect(children)
        collect(nodes)
        for i, (identifier, children, child_order) in enumerate(in_scope_order(deferred, order), 1):
            number = (*numbers,i)
            sections[identifier] = number, shared
            section_chapters[identifier] = chapter
            scan(children, number, chapter, shared, child_order)

    for chapter, shared, prefix, pages in tree:
        numbers = (prefix,)
        sections[chapter] = numbers, shared
        section_chapters[chapter] = chapter
        scan(pages, numbers, chapter, shared)
    return sections, modules, section_chapters


def index(model):
    def freeze(nodes, pages=False):
        return tuple((
            node['id'], pages or node.get('outlineSection') is True,
            freeze(node.get('modules', [])), tuple(node.get('outlineOrder', [])),
        ) for node in nodes)
    product = appendix = 0
    trees = []
    for chapter in model.get('chapters', []):
        shared = chapter.get('chapterType')=='shared'
        if shared:
            letter = ''
            value = appendix
            while value >= 0:
                value, rem = divmod(value, 26)
                letter = chr(65 + rem) + letter
                value -= 1
            prefix = letter
            appendix += 1
        else:
            product += 1
            prefix = product
        trees.append((chapter['id'], shared, prefix, freeze(chapter.get('pages', []), pages=True)))
    return _compute(tuple(trees))


def is_section(node):
    return node.get('outlineSection') is True


def section_level(model, node):
    sections, _, _ = index(model)
    return len(sections[node['id']][0])-1


def display_identifier(model, node):
    sections, modules, _ = index(model)
    identity = node['id']
    if identity not in sections:
        return modules.get(identity, '')
    numbers, shared = sections[identity]
    label = '.'.join(map(str, numbers))
    return '附录 '+label if shared and len(numbers)==1 else label


def rendered_children(owner):
    """Keep the parent's module rows before its subordinate outline headings."""
    modules, sections = [], []
    def visit(parent):
        for child in parent.get("modules", []):
            if is_section(child):
                sections.append((child,parent))
            else:
                modules.append((child,parent))
                visit(child)
    visit(owner)
    by_id = {child['id']: (child, parent) for child, parent in sections}
    return modules, [by_id[item[0]] for item in in_scope_order(tuple(by_id.items()), owner.get('outlineOrder', []))]
