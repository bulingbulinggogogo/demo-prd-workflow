"""Connect declared writing and observed states to the final Word artifact."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from docx_structure_contract_audit import NS, W, bookmark_name, owners, paragraph_text
from written_structure_audit import audit as audit_written


def file_matches(entry, base):
    path = entry.get("path")
    return bool(path and (file := (base / path)).is_file()
                and sha256(file.read_bytes()).hexdigest() == entry.get("sha256"))


def field_binding_errors(key, census, bindings, body, word_root=None):
    """Check independent UI fields without equating UI labels with prose labels.

    This is a coverage contract, not an automatic claim of semantic equivalence.
    The independent human field review remains required by the caller.
    """
    errors=[]
    def need(ok,code,identity=None):
        if not ok:errors.append(dict(code=code,id=identity or key))
    fields=[f for f in census.get('fields',[]) if f.get('disposition','included')=='included']
    ids=[f.get('id') for f in fields]
    need(bool(ids) and all(ids) and len(ids)==len(set(ids)), 'release_source_field_ids_unique')
    local=[b for b in bindings if b.get('ownerId')==key]
    mapped=[b.get('fieldId') for b in local]
    need(len(mapped)==len(set(mapped)) and set(mapped)==set(ids), 'release_field_bindings_exact')
    by_id={f.get('id'):f for f in fields}
    rules={i['itemId']:i for g in body.get('groups',[]) for i in g.get('items',[])}
    for binding in local:
        fid=binding.get('fieldId');field=by_id.get(fid,{})
        targets=binding.get('ruleIds',[])
        need(bool(field) and binding.get('sourceLabel')==field.get('label'), 'release_field_binding_source_identity',fid)
        need(bool(binding.get('reviewer')) and bool(binding.get('semanticCoverage')), 'release_field_binding_human_review',fid)
        need(bool(targets) and len(targets)==len(set(targets)) and set(targets)<=set(rules), 'release_field_binding_local_rules',fid)
        source=set(field.get('sourceIds',[]))
        need(bool(source) and bool(source & set(binding.get('sourceIds',[])))
             and any(source & set(rules.get(rid,{}).get('sourceIds',[])) for rid in targets),
             'release_field_binding_source_intersection',fid)
        for rid in targets:
            rule=rules.get(rid,{})
            need(bool(rule.get('label')) and rule.get('text','').startswith(rule.get('label','')), 'release_field_binding_labeled_rule',rid)
            if word_root is not None:
                found=word_root.xpath('//w:bookmarkStart[@w:name="'+bookmark_name('rule',rid)+'"]',namespaces=NS)
                need(len(found)==1 and rule.get('text')==paragraph_text(found[0].getparent()), 'release_field_binding_actual_word',rid)
                if len(found)==1:
                    p=found[0].getparent()
                    need(bool(p.xpath('./w:pPr/w:numPr',namespaces=NS)), 'release_field_binding_native_list',rid)
    return errors


def audit(run, model, inventory, base, word=None, final=False):
    errors = []

    def require(condition, code, identity=None):
        if not condition:
            errors.append(dict(code=code, id=identity))
        return condition

    writing = inventory.get("writtenStructure", {})
    receipts = {e["ownerKey"]: e for e in inventory.get("fullWritingReview", {}).get("records", [])}
    inventory_owners = {e.get("ownerKey"): e for e in writing.get("surfaces", [])}
    field_census = {e.get("ownerKey"): e for e in inventory.get("fieldCensus", [])}
    require(bool(receipts) and set(receipts) == set(field_census), "release_field_census_required")
    table_parts = {e.get("partId"): e.get("columns", []) for e in inventory.get("interfaceDetails", {}).get("tables", [])}
    bodies = {e.get("interfaceKey"): e for e in owners(model) if e.get("interfaceKey")}
    field_bindings=inventory.get('fieldRuleBindings')
    field_root=None
    if field_bindings is not None:
        require(isinstance(field_bindings,list) and bool(field_bindings),'release_explicit_field_bindings_required')
        if not isinstance(field_bindings,list):field_bindings=[]
        all_ids=[b.get('fieldId') for b in field_bindings]
        require(len(all_ids)==len(set(all_ids)), 'release_global_field_bindings_unique')
        require(all(b.get('ownerId') in receipts for b in field_bindings), 'release_field_binding_owner_exists')
        if word:
            with ZipFile(word) as package:field_root=etree.fromstring(package.read('word/document.xml'))
    for key, receipt in receipts.items():
        census = field_census.get(key, {})
        if not require(census and file_matches(census.get("evidence", {}), base)
                       and bool(census.get("evidence", {}).get("locator")) and bool(census.get("reason")),
                       "release_field_census_evidence", key):
            continue
        decision = receipt.get("fieldTreatment")
        local = inventory_owners.get(key, {})
        parts = local.get("parts", [])
        expected = census.get("labels")
        require(isinstance(expected, list), "release_field_census_labels", key)
        if decision == "enumerated":
            if field_bindings is not None:
                errors.extend(field_binding_errors(key,census,field_bindings,bodies.get(key,{}),field_root))
            else:
                require(bool(expected) and [p.get("label") for p in parts if p.get("role") == "field"] == expected,
                        "release_independent_fields_as_list", key)
        elif decision == "table":
            require(bool(expected) and expected == table_parts.get(key), "release_table_columns", key)
        elif decision in ("reference", "no_independent_fields"):
            require(expected == [] and not any(p.get("role") == "field" for p in parts),
                    "release_field_absence_or_reference", key)
        else:
            require(not final, "release_field_review_pending", key)
        if final:
            require(receipt.get("fieldReview", {}).get("status") == "reviewed", "release_field_review_pending", key)
        body = bodies.get(key, {})
        items = {i["itemId"]: i for g in body.get("groups", []) for i in g.get("items", [])}
        for part in parts:
            item = items.get(part.get("itemId"), {})
            if part.get("role") in ("field", "action", "ui_section"):
                require(item.get("label") == part.get("label") and bool(item.get("label")),
                        "release_required_label_missing", part.get("key"))
    errors.extend(audit_written(inventory, model, word))

    visual = run.get("releaseVisual", {})
    photo_evidence = {r["id"]: r for r in run.get("runtimeEvidence", [])}
    declarations = {e["id"]: e for e in inventory.get("states", [])
                    if e.get("disposition") == "included" and e.get("visibleChange")}
    cases = visual.get("cases", [])
    seen = {e.get("stateId"): e for e in cases}
    require(bool(seen) and len(seen) == len(cases) and set(seen) == set(declarations),
            "release_visible_state_set_exact")
    figures = {fig["figureId"]: fig for fig in model.get("figures", [])}
    registered = {owner["id"]: owner for owner in owners(model)}
    state_owners = {r["surfaceId"]: r["entityId"] for r in model.get("coverageBindings", {}).get("surfaces", [])}
    state_owners.update({r["surfaceId"]: r["entityId"] for r in model.get("globalSurfaceBindings", [])})

    anchors = defaultdict(list)
    if word:
        with ZipFile(word) as package:
            root = etree.fromstring(package.read("word/document.xml"))
        for tag in root.xpath("//w:bookmarkStart", namespaces=NS):
            anchors[tag.get(f"{{{W}}}name")].append(tag.getparent())

    def anchor(kind, key):
        values = anchors[bookmark_name(kind, key)]
        return values[0] if len(values) == 1 else None

    verified = {}
    for state_id, case in seen.items():
        spec = declarations.get(state_id, {})
        mode = case.get("method")
        if mode == "pending":
            require(not final and bool(case.get("reason")), "release_state_pending", state_id)
            continue
        owner = case.get("ownerId")
        figure_id = case.get("figureId")
        picture = figures.get(figure_id, {})
        evidence = photo_evidence.get(case.get("evidenceId"), {})
        require(mode in ("normal_ui", "source_render"), "release_valid_capture_method", state_id)
        require(owner == state_owners.get(spec.get("surfaceId")) and
                figure_id in registered.get(owner, {}).get("figures", []), "release_capture_local_owner", state_id)
        require(bool(evidence) and file_matches(evidence, base)
                and picture.get("captureId") == evidence.get("id"), "release_current_capture_identity", state_id)
        raw_path = picture.get("rawPath") or picture.get("path")
        require(raw_path and file_matches({"path": raw_path, "sha256": evidence.get("sha256")}, base),
                "release_figure_matches_capture", state_id)
        receipt = evidence.get("stateReview", {})
        require(receipt.get("visible") is True and receipt.get("basis") == "image_pixels"
                and bool(receipt.get("observed")) and bool(case.get("visibleMarker")), "release_visible_marker_review", state_id)
        if mode == "normal_ui":
            require(bool(case.get("path")) and bool(case.get("observedResult")),
                    "release_ui_operation_result", state_id)
            if spec.get("setupRequired"):
                require(bool(case.get("setupSteps")) and bool(case.get("setupResult")),
                        "release_ui_fixture_setup_required", state_id)
        if mode == "source_render":
            prep = case.get("setup", {})
            require(prep.get("isolated") is True and bool(prep.get("reason"))
                    and file_matches(prep.get("fixture", {}), base)
                    and file_matches(prep.get("renderer", {}), base)
                    and bool(prep.get("renderer", {}).get("locator")), "release_isolated_render_proof", state_id)
            require("源码呈现" in picture.get("caption", "") and not case.get("observedResult"),
                    "release_source_render_explicit_caption", state_id)
        if word:
            image = anchor("img", owner + "__" + figure_id) if owner and figure_id else None
            caption = anchor("fig", owner + "__" + figure_id) if owner and figure_id else None
            require(image is not None and bool(image.xpath(".//wp:inline", namespaces=NS)) and caption is not None,
                    "release_image_caption_in_word", state_id)
            if caption is not None and mode == "source_render":
                require("源码呈现" in paragraph_text(caption), "release_source_render_word_caption", state_id)
        verified[state_id] = evidence.get("sha256")

    for state_id, state in declarations.items():
        for other in state.get("distinctFrom", []):
            if state_id in verified and other in verified:
                require(bool(verified[state_id]) and verified[state_id] != verified[other],
                        "release_mutually_exclusive_capture_reused", state_id)
    if final:
        gates = run.get("finalReview", {}).get("gateReports", {})
        for gate in ("navigation", "editorial", "coverage", "word", "captions", "renderedText"):
            proof = gates.get(gate, {})
            if require(file_matches(proof, base), "release_gate_report_missing", gate):
                import json
                report = json.loads((base / proof["path"]).read_text())
                require(report.get("status") == "passed" and not report.get("pending"),
                        "release_gate_incomplete", gate)
                require(proof.get("wordSha256") == sha256(word.read_bytes()).hexdigest(),
                        "release_gate_word_identity", gate)
    return errors
