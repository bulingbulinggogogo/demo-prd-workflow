"""Validate actual owner rows without hiding physical cell boundaries."""
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS={'w':W}
def q(tag):return '{'+W+'}'+tag
def canonicalize(root):
    """Compatibility name: validate original XML and return it unchanged.

    Never merge rows before auditing: semantic sameness does not satisfy the
    user's requirement that one module's images and rules share actual cells.
    """
    if any(b.get(q('name'),'').startswith(('prdg_','prdc_')) for b in root.iter(q('bookmarkStart'))):
        raise ValueError('Physical continuation rows are forbidden: keep one actual row and three cells per owner')
    seen=set()
    for table in root.findall('w:body/w:tbl',NS):
        if not any(b.get(q('name'),'').startswith(('prd_module_','prd_ov_')) for b in table.iter(q('bookmarkStart'))):continue
        for row in table.findall('w:tr',NS)[1:]:
            cells=row.findall('w:tc',NS)
            if len(cells)!=3:raise ValueError('Each actual owner row must contain exactly three cells')
            if any(c.find('w:tcPr/w:vMerge',NS) is not None for c in cells):raise ValueError('Vertical merging cannot disguise split owner rows')
            owners=[b.get(q('name')) for b in cells[0].iter(q('bookmarkStart')) if b.get(q('name'),'').startswith(('prd_module_','prd_ov_'))]
            if len(owners)!=1:raise ValueError('Unowned or multiply-owned actual table row')
            if owners[0] in seen:raise ValueError('An owner was duplicated across actual rows')
            seen.add(owners[0])
    return root
def paginate(root):
    raise ValueError('finiteLogicalRows is retired; natural page breaks must stay within the same actual row')
