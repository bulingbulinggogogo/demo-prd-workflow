"""Enumerate feedback calls across the configured first-party UI source files."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re

DEFAULT_SINKS = {
    'toast': 'toast', 'showToast': 'toast', 'alert': 'dialog', 'confirm': 'dialog',
    'openDialog': 'dialog', 'openContentDialog': 'dialog', 'openReferenceDrawer': 'drawer',
    'reportValidity': 'native_validation',
}
INLINE_NAME = r'(?:[#"' + "'" + r']?[\w.-]*(?:error|validation|notice|feedback|warning)[\w.-]*|error)'
INLINE = re.compile(r'(?P<target>(?:\$\(["\x27]' + INLINE_NAME + r'["\x27]\)|\b' + INLINE_NAME
                    + r')\s*\.\s*(?:textContent|innerText|innerHTML))\s*=(?!=)', re.I)
LITERAL = re.compile(r"""(?P<q>["'`])(?P<t>(?:\\.|(?!\1)[\s\S])*?)\1""")
COMMENT = re.compile(r'^\s*(?://|/\*|\*|<!--)')


def discover(root, files, sinks=None):
    root = Path(root).resolve()
    sinks = {**DEFAULT_SINKS, **(sinks or {})}
    if any(not re.fullmatch(r'[A-Za-z_$][\w$]*', name) for name in sinks):
        raise ValueError('反馈函数名称须使用有效标识符')
    names = '|'.join(map(re.escape, sorted(sinks, key=len, reverse=True)))
    call = re.compile(r'(?<![\w$])(?P<name>'+names+r')\s*\(')
    findings = []
    for item in files:
        path = (root / item).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f'来源文件超出基线目录：{item}')
        raw = path.read_bytes()
        checksum = sha256(raw).hexdigest()
        full = raw.decode('utf-8-sig')
        lines = full.splitlines(keepends=True)
        offset = 0
        for line_no, line in enumerate(lines, 1):
            if not COMMENT.match(line):
                found = sorted([(a, sinks[a.group('name')]) for a in call.finditer(line)] +
                               [(a, 'inline') for a in INLINE.finditer(line)], key=lambda a:a[0].start())
                for mark, kind in found:
                    if re.search(r'\bfunction\s*$', line[:mark.start()]) or re.search(r'\bconsole\s*\.\s*$', line[:mark.start()]):
                        continue
                    rest = full[offset + mark.end():].lstrip()
                    lit = LITERAL.match(rest)
                    example = lit.group('t') if lit else ''
                    if kind=='inline' and lit and not example:
                        continue
                    tail = rest[lit.end():].lstrip() if lit else ''
                    pure = bool(example and '${' not in example and tail[:1] in (',',')',';','}'))
                    static = example if pure and '\\' not in example else None
                    if kind=='native_validation':
                        static = None
                    explicit_native = mark.groupdict().get('name') in ('alert','confirm','prompt') and bool(
                        re.search(r'(?<![\w$.])(?:window|globalThis|self)\s*\.\s*$', line[:mark.start()]))
                    findings.append(dict(id=f'{item}:{line_no}:{mark.start()+1}', path=item,
                       sha256=checksum, line=line_no, column=mark.start()+1, kind=kind,
                       sink=mark.groupdict().get('name') or mark.group('target'),
                       explicitNativeDialog=explicit_native, literal=static, expression=(rest.splitlines() or [''])[0][:190]))
            offset += len(line)
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--files', type=Path, required=True, help='JSON 文件数组，相对于源码根目录')
    args = parser.parse_args()
    print(json.dumps(discover(args.root, json.loads(args.files.read_text())), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()


def audit(inventory, model):
    """Compare an independently re-scanned source manifest with the variant ledger."""
    errors, pending = [], []

    def require(ok, code, **context):
        if not ok:
            errors.append(dict(code=code, **context))
        return ok

    plan = inventory.get('feedbackEvidence')
    if not require(isinstance(plan, dict), 'feedback_source_manifest_required'):
        return dict(errors=errors, pending=pending)
    manifest = plan.get('sources', {})
    try:
        root = Path(manifest['root'])
        files = manifest['files']
        if not require(bool(files) and len(files)==len(set(files)) and bool(manifest.get('basis')),
                       'feedback_checked_source_set_required'):
            return dict(errors=errors, pending=pending)
        if model.get('freshRun'):
            required = manifest.get('requiredFiles', [])
            require(bool(required) and len(required)==len(set(required)) and set(files)==set(required),
                    'feedback_loaded_source_files_exact')
            sink_review = manifest.get('sinkReview', {})
            require(sink_review.get('status')=='reviewed' and bool(sink_review.get('method')),
                    'feedback_custom_sink_review_required')
        indexed = {r['id']: r for r in discover(root, files, manifest.get('sinks'))}
    except (KeyError, TypeError, OSError, ValueError) as exc:
        errors.append(dict(code='feedback_source_scan_failed', detail=str(exc)))
        return dict(errors=errors, pending=pending)

    variants = {c['id']: c for c in inventory.get('interfaceVariants',{}).get('cases',[])}
    bindings = {b['caseId']: b for b in model.get('interfaceVariantBindings',[])}
    from docx_structure_contract_audit import owners
    modules = {o.get('interfaceKey'): o for o in owners(model) if o.get('interfaceKey')}
    dispositions = {}
    for item in plan.get('dispositions', []):
        key = item.get('id')
        if require(key in indexed and key not in dispositions, 'feedback_unique_source_disposition', id=key):
            dispositions[key] = item
    for key in sorted(set(indexed)-set(dispositions)):
        errors.append(dict(code='feedback_call_unreviewed', id=key))

    expanded = []
    for key, review in dispositions.items():
        branches = review.get('branches')
        if branches is None:
            expanded.append((key, review))
        elif require(review.get('status') == 'included' and isinstance(branches, list) and bool(branches),
                     'feedback_branches_required', id=key):
            names = [b.get('branchId') for b in branches]
            if review.get('expectedBranchIds') is not None:
                require(set(names) == set(review['expectedBranchIds']), 'feedback_branch_coverage_exact', id=key)
            require(all(names) and len(names) == len(set(names)), 'feedback_branch_identity_unique', id=key)
            evidence_ids = [cid for b in branches for cid in b.get('caseIds', [])]
            require(len(evidence_ids) == len(set(evidence_ids)) or bool(review.get('reuseBasis')),
                    'feedback_branches_need_distinct_cases', id=key)
            for branch in branches:
                expanded.append((key, {**review, **branch}))
    for key, review in expanded:
        origin = indexed[key]
        if not require(origin['sha256']==review.get('sha256'), 'feedback_source_changed', id=key):
            continue
        status = review.get('status')
        if not require(status in ('included','excluded','delegation','unverified'), 'feedback_scope_decision_invalid', id=key):
            continue
        if status!='included':
            require(bool(review.get('reason','').strip()), 'feedback_scope_reason_required', id=key)
            if status=='unverified':
                pending.append(dict(code='feedback_reachability_unverified',id=key))
            continue
        case_ids=review.get('caseIds', [])
        owner=modules.get(review.get('ownerKey'), {})
        if not require(bool(owner) and bool(case_ids) and len(set(case_ids))==len(case_ids),
                       'feedback_reachable_has_local_rule',id=key):
            continue
        captured = False
        for cid in case_ids:
            case = variants.get(cid, {})
            bound = bindings.get(cid, {})
            words = case.get('requiredText', [])
            if not require(case and bound.get('ownerId')==owner.get('id') and bool(review.get('condition')),
                           'feedback_owner_or_condition_missing',id=key,caseId=cid):
                continue
            verbatim = review.get('verbatim', [])
            require(bool(verbatim) and all(t in words for t in verbatim),
                    'feedback_verbatim_rule_missing',id=key,caseId=cid)
            literal = origin['literal']
            if literal:
                rewrite=review.get('displayRewrite')
                if rewrite:
                    try:
                        path=Path(rewrite['path']).resolve()
                        raw=path.read_bytes()
                        code=bool(path.is_relative_to(root.resolve()) and
                                  sha256(raw).hexdigest()==rewrite.get('sha256') and
                                  rewrite['contains'].encode() in raw and rewrite['contains'])
                    except (OSError, KeyError, TypeError, AttributeError):
                        code=False
                    require(code and rewrite.get('sourceLiteral')==literal and bool(rewrite.get('reason')),
                            'feedback_display_rewrite_source_missing',id=key)
                    require(review.get('requiredCapture') is True and case.get('status')=='observed',
                            'feedback_display_rewrite_needs_actual_capture',id=key,caseId=cid)
                    visual=case.get('visualReview',{})
                    full=visual.get('renderedText')
                    local=visual.get('visibleText')
                    require(isinstance(full,str) and isinstance(local,str) and bool(local.strip())
                            and local in full and visual.get('rawImageChecked') is True,
                            'feedback_display_rewrite_exact_visible_copy_missing',id=key,caseId=cid)
                else:
                    require(literal in verbatim, 'feedback_static_source_copy_missing',id=key,text=literal)
            else:
                require(bool(review.get('expressionBasis')), 'feedback_dynamic_copy_needs_basis',id=key)
                mode=review.get('dynamicCopy')
                require(mode in ('resolved_literals','formatted','error_from_operation','observed_sample'),
                        'feedback_dynamic_copy_mode_missing',id=key)
            if case.get('status')=='observed':
                visual=case.get('visualReview',{})
                confirmed=bool(visual.get('status')=='visible' and visual.get('reviewer') and visual.get('method')
                               and visual.get('visibleText') in words)
                require(confirmed,'feedback_visible_content_review_missing',id=key,caseId=cid)
                if origin['explicitNativeDialog']:
                    confirmed = bool(require(confirmed and visual.get('captureMode')=='native_window',
                                             'feedback_native_window_capture_missing',id=key,caseId=cid))
                captured |= confirmed
        if review.get('requiredCapture'):
            require(captured, 'feedback_required_capture_missing',id=key)
    # A defensive or hidden source branch must not leak into product prose as a
    # normal visible prompt. Another included call with the same final copy is
    # a legitimate source of that text, so only flag otherwise unsupported copy.
    written=json.dumps(model.get('chapters',[]),ensure_ascii=False)
    included_copy={indexed[key]['literal'] for key,review in dispositions.items()
                   if review.get('status')=='included' and key in indexed and indexed[key]['literal']}
    for key,review in dispositions.items():
        if review.get('status')!='excluded' or key not in indexed:continue
        literal=indexed[key]['literal']
        if isinstance(literal,str) and len(literal)>=6 and literal not in included_copy and literal in written:
            errors.append(dict(code='excluded_feedback_copy_in_product_body',id=key,text=literal))
    # A source branch awaiting capture can be described as such, but its copy
    # must never read like a tested outcome in a product rule.
    def authored_rows(node):
        if isinstance(node,list):
            for child in node:yield from authored_rows(child)
        elif isinstance(node,dict):
            for name,value in node.items():
                if name in ('text','summary') and isinstance(value,str):yield value
                elif isinstance(value,(dict,list)):yield from authored_rows(value)
    rows=list(authored_rows(model.get('chapters',[])))
    for key,review in dispositions.items():
        if review.get('status')!='unverified' or key not in indexed:continue
        literal=indexed[key]['literal']
        if not isinstance(literal,str) or literal in included_copy:continue
        if len(literal)<5 and not any('“'+literal+'”' in row for row in rows):continue
        for row in rows:
            quoted='“'+literal+'”' in row
            if (literal in row if len(literal)>=5 else quoted) and not any(label in row for label in ('待实测','待核实','源码限定')):
                errors.append(dict(code='unverified_feedback_asserted_as_observed',id=key,text=literal))
    if plan.get('followupRequired') is True or 'followup' in plan:
        from feedback_followup_audit import assess
        photos={f['figureId']:f for f in model.get('figures',[])}
        extra, remaining=assess(plan.get('followup'),indexed,dispositions,variants,bindings,photos)
        errors.extend(extra)
        pending.extend(remaining)
    return dict(errors=errors, pending=pending, candidates=len(indexed))
