#!/usr/bin/env python3
"""Compare independently recorded entry ownership with the model and optional Word.

This gate checks declared evidence identities and actual Word placement. A pass
does not discover navigation or prove that a human's source interpretation is true.
The model validator is deliberately not imported, so callers can use this gate
before constructing a document without an import cycle.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
TAG = "{" + W + "}"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def id_list(value, nonempty=False):
    return (isinstance(value, list) and (bool(value) or not nonempty)
            and all(nonblank(item) for item in value)
            and len(value) == len(set(value)))


def bookmark_name(kind, identifier):
    clean = re.sub(r"[^A-Za-z0-9_]", "_", str(identifier))[:15]
    suffix = hashlib.sha256(str(identifier).encode()).hexdigest()[:10]
    return f"prd_{kind}_{clean}_{suffix}"[:40]


def run(inventory_path, model_path, docx_path=None):
    errors, pending = [], []
    checks = Counter()
    inputs = {}
    root_results, surface_results = [], []
    delivery_report = None

    def check(condition, code, **context):
        checks[code] += 1
        if not condition:
            errors.append({"code": code, **context})
        return bool(condition)

    def report(required=True, status=None):
        passed = not errors
        complete = passed and not pending
        return {
            "schemaVersion": "navigation-structure-report-v1",
            "generatedAt": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds"),
            "required": required,
            "status": status or ("failed" if errors else "needs_verification" if pending else "passed"),
            "validationPassed": passed,
            "structureComplete": complete if required else False,
            "actualWordChecked": "docx" in inputs,
            "inputs": inputs,
            "checks": dict(checks),
            "errors": errors,
            "pending": pending,
            "rootsChecked": root_results,
            "surfaceChecks": surface_results,
            "deliveryScopeReport": delivery_report,
            "limits": [
                "Checks recorded entry roots, source ownership and container relations; source interpretation still needs independent review.",
                "A model-only pass permits construction. It does not certify Word placement, image content, pagination or business behavior.",
                "No product-specific root count, root name or route is built into this audit.",
            ],
        }

    try:
        model_path = Path(model_path).resolve()
        model = json.loads(model_path.read_text(encoding="utf-8"))
        inputs["model"] = digest(model_path)
        version = str(model.get("schemaVersion", ""))
        if version not in ("0.3.1", "0.3.2", "0.3.3", "0.3.4", "0.3.5", "0.3.6", "0.3.7", "0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", version)
            older = match and tuple(map(int, match.groups())) < (0, 3, 1)
            if older:
                return report(required=False, status="not_required")
            check(False, "unsupported_model_schema", actual=version)
            return report()

        inventory_path = Path(inventory_path).resolve()
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        inputs["inventory"] = digest(inventory_path)
        if version in ('0.3.4', '0.3.5', '0.3.6', '0.3.7', '0.3.8', '0.3.9', '0.3.10', '0.3.11', '0.3.12'):
            from delivery_scope_audit import run as delivery_scope_audit
            delivery_report = delivery_scope_audit(inventory_path, model_path, docx_path)
            errors.extend(dict(entry, gate="delivery_scope") for entry in delivery_report.get("errors", []))
        if version in ("0.3.6", "0.3.7", "0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from interface_structure_audit import audit as interface_audit
            interface_errors = interface_audit(inventory, model, docx_path)
            errors.extend(dict(entry, gate="interface_structure") for entry in interface_errors)
        if version in ("0.3.7", "0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from interface_detail_audit import audit as detail_audit
            detail_errors = detail_audit(inventory, model, docx_path)
            errors.extend(dict(entry, gate="interface_details") for entry in detail_errors)
        if version in ("0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from interface_variant_audit import audit as variant_audit
            variants = variant_audit(inventory, model, docx_path, model_path.parent)
            errors.extend(dict(entry, gate="interface_variants") for entry in variants["errors"])
            pending.extend(dict(entry, gate="interface_variants") for entry in variants["pending"])
        if version in ("0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from feedback_source_audit import audit as audit_feedback
            feedback = audit_feedback(inventory, model)
            errors.extend(dict(entry, gate="feedback_sources") for entry in feedback["errors"])
            pending.extend(dict(entry, gate="feedback_sources") for entry in feedback["pending"])
            if model.get('freshRun') or inventory.get('returnedFeedbackRequired') or 'returnedFeedback' in inventory:
                from returned_feedback_audit import audit as audit_returned
                returned = audit_returned(inventory, model)
                errors.extend(dict(entry, gate="returned_feedback") for entry in returned["errors"])
                pending.extend(dict(entry, gate="returned_feedback") for entry in returned["pending"])
            from entry_hierarchy_audit import audit as audit_hierarchy
            errors.extend(dict(entry, gate="entry_hierarchy") for entry in audit_hierarchy(inventory, model, docx_path))
        if version in ("0.3.10", "0.3.11", "0.3.12"):
            from written_structure_audit import audit as audit_writing
            errors.extend(dict(entry, gate="written_structure") for entry in audit_writing(inventory, model, docx_path))
        if version in ("0.3.11", "0.3.12"):
            from full_writing_review import audit as audit_full_writing, audit_field_receipts
            errors.extend(dict(entry, gate="full_writing_review") for entry in audit_full_writing(inventory, model, docx_path))
            field_receipts = audit_field_receipts(inventory)
            errors.extend(dict(entry, gate="full_writing_review") for entry in field_receipts["errors"])
            pending.extend(dict(entry, gate="full_writing_review") for entry in field_receipts["pending"])
        check(inventory.get("schemaVersion") == "independent-coverage-v1", "independent_inventory_schema")
        basis = inventory.get("structureBasis", {})
        check(isinstance(basis, dict), "structure_basis_object")
        basis = basis if isinstance(basis, dict) else {}
        check(basis.get("mode") in ("navigation", "linear", "user_defined"), "structure_basis_mode")
        check(nonblank(basis.get("description")), "structure_basis_description")
        check(id_list(basis.get("sourceIds"), True), "structure_basis_sources")
        review = inventory.get("structureReview", {})
        check(isinstance(review, dict), "structure_review_object")
        review = review if isinstance(review, dict) else {}
        check(review.get("status") in ("verified", "pending"), "structure_review_status")
        check(nonblank(review.get("reviewer")) and nonblank(review.get("method")), "structure_review_record")
        if review.get("status") == "pending":
            pending.append({"code": "structure_review_pending"})

        def indexed(rows, kind):
            result = {}
            if not check(isinstance(rows, list), "collection_array", kind=kind):
                return result
            for row in rows:
                if not check(isinstance(row, dict) and nonblank(row.get("id")), "record_identity", kind=kind):
                    continue
                identity = row["id"]
                check(identity not in result, "duplicate_identity", kind=kind, id=identity)
                result[identity] = row
            return result

        roots = indexed(inventory.get("navigationRoots"), "navigationRoots")
        check(bool(roots), "navigation_roots_nonempty")
        surfaces = indexed(inventory.get("surfaces"), "surfaces")
        included = {key: value for key, value in surfaces.items() if value.get("disposition") == "included"}
        for key, value in roots.items():
            check(nonblank(value.get("title")), "navigation_root_title", rootId=key)
            check(id_list(value.get("sourceIds"), True), "navigation_root_sources", rootId=key)
            check(value.get("entrySurfaceId") in included, "root_entry_surface_included", rootId=key)

        nodes, parents, chapter_for, kinds = {}, {}, {}, {}
        references = []
        chapters = model.get("chapters", [])
        check(isinstance(chapters, list) and bool(chapters), "model_chapters_nonempty")

        def visit(node, parent, chapter, kind):
            if not check(isinstance(node, dict) and nonblank(node.get("id")), "model_node_identity", kind=kind):
                return
            key = node["id"]
            if not check(key not in nodes, "model_node_unique", id=key):
                return
            nodes[key], parents[key], chapter_for[key], kinds[key] = node, parent, chapter, kind
            refs = node.get("sharedRefs", [])
            if check(isinstance(refs, list), "shared_refs_array", id=key):
                for ref in refs:
                    if check(isinstance(ref, dict), "shared_ref_object", ownerId=key):
                        references.append((key, ref))
            for field, next_kind in (("pages", "page"), ("modules", "module")):
                children = node.get(field, [])
                if check(isinstance(children, list), "model_children_array", id=key, field=field):
                    for child in children:
                        visit(child, key, chapter, next_kind)

        for chapter in chapters if isinstance(chapters, list) else []:
            visit(chapter, None, chapter.get("id") if isinstance(chapter, dict) else None, "chapter")

        def is_descendant(entity, ancestor):
            seen = set()
            while entity in nodes and entity not in seen:
                if entity == ancestor:
                    return True
                seen.add(entity)
                entity = parents[entity]
            return False

        product = []
        shared_chapters = set()
        for chapter in chapters if isinstance(chapters, list) else []:
            if not isinstance(chapter, dict):
                continue
            cid = chapter.get("id")
            role = chapter.get("chapterType")
            check(role in ("product", "shared"), "chapter_type", chapterId=cid)
            if role == "product":
                root_id = chapter.get("navigationRootId")
                product.append(root_id)
                if check(root_id in roots, "chapter_navigation_root", chapterId=cid, rootId=root_id):
                    check(chapter.get("title") == roots[root_id].get("title"), "chapter_root_title",
                          chapterId=cid, expected=roots[root_id].get("title"), actual=chapter.get("title"))
                    root_results.append({"rootId": root_id, "chapterId": cid, "title": chapter.get("title")})
            elif role == "shared":
                shared_chapters.add(cid)
                check("navigationRootId" not in chapter, "shared_chapter_has_no_navigation_root", chapterId=cid)
        check(product == list(roots), "product_root_order_exact", expected=list(roots), actual=product)
        chapter_by_root = {row["rootId"]: row["chapterId"] for row in root_results}

        bindings = model.get("coverageBindings", {})
        check(isinstance(bindings, dict), "coverage_bindings_object")
        bindings = bindings if isinstance(bindings, dict) else {}
        check(bindings.get("inventorySha256") == inputs["inventory"], "frozen_structure_inventory_sha")
        declared_inventory = model.get("coverageInventory")
        if nonblank(declared_inventory):
            bound_path = Path(declared_inventory)
            if not bound_path.is_absolute():
                bound_path = model_path.parent / bound_path
            check(bound_path.resolve() == inventory_path, "structure_inventory_path")

        surface_bindings = {}
        binding_rows = bindings.get("surfaces", [])
        if check(isinstance(binding_rows, list), "surface_bindings_array"):
            for binding in binding_rows:
                if not check(isinstance(binding, dict), "surface_binding_object"):
                    continue
                sid = binding.get("surfaceId")
                if not check(nonblank(sid), "surface_binding_identity"):
                    continue
                check(sid not in surface_bindings, "surface_binding_unique", surfaceId=sid)
                check(sid in included, "surface_binding_included", surfaceId=sid)
                entity = binding.get("entityId")
                check(entity in nodes, "surface_entity_exists", surfaceId=sid, entityId=entity)
                surface_bindings[sid] = entity
        check(set(surface_bindings) == set(included), "surface_bindings_complete",
              missing=sorted(set(included) - set(surface_bindings)), unknown=sorted(set(surface_bindings) - set(included)))
        source_entities = set(surface_bindings.values())

        def nearest_source_entity(entity, include_self=False):
            """Ignore editorial wrappers, never skip a mapped actual surface."""
            current = entity if include_self else parents.get(entity)
            seen = set()
            while current in nodes and current not in seen:
                if current in source_entities:
                    return current
                seen.add(current)
                current = parents[current]
            return None

        def reference_preserves_parent(entity, parent_entity):
            # A definition may be reused under another actual host. A direct
            # reference to that definition is valid; referencing its containing
            # screen must not erase the intervening real source container.
            for owner, target, _ in valid_refs:
                if not is_descendant(owner, parent_entity) or not is_descendant(entity, target):
                    continue
                if nearest_source_entity(owner, include_self=True) != parent_entity:
                    continue
                current = parents.get(entity)
                crossed_source = False
                while current in nodes and is_descendant(current, target):
                    if current in source_entities:
                        crossed_source = True
                        break
                    current = parents[current]
                if not crossed_source:
                    return True
            return False

        valid_refs = []
        ref_ids = set()
        for owner, ref in references:
            rid, target = ref.get("id"), ref.get("targetId")
            ok = check(nonblank(rid) and rid not in ref_ids, "shared_ref_unique_identity", ownerId=owner, refId=rid)
            if nonblank(rid):
                ref_ids.add(rid)
            ok = check(nonblank(ref.get("applicability")), "shared_ref_context", refId=rid) and ok
            ok = check(id_list(ref.get("sourceIds"), True), "shared_ref_sources", refId=rid) and ok
            ok = check(kinds.get(target) in ("page", "module"), "shared_ref_target_kind", refId=rid, targetId=target) and ok
            definition = nodes.get(target, {}).get("sharedDefinition")
            ok = check(isinstance(definition, dict), "shared_ref_definition", refId=rid, targetId=target) and ok
            applies = definition.get("appliesTo", []) if isinstance(definition, dict) else []
            ok = check(id_list(applies, True) and owner in applies, "shared_ref_applies_to",
                       refId=rid, ownerId=owner, targetId=target) and ok
            if ok:
                valid_refs.append((owner, target, rid))

        def applicable_refs(entity, root_id, within=None):
            root_chapter = chapter_by_root.get(root_id)
            # Valid common workspaces can open another common workspace. Follow
            # only real, source-bound references reachable from this product root.
            reachable = {key for key in nodes if chapter_for.get(key) == root_chapter
                         and (within is None or is_descendant(key, within))}
            found = []
            seen_refs = set()
            changed = True
            while changed:
                changed = False
                for owner, target, rid in valid_refs:
                    if rid in seen_refs or owner not in reachable:
                        continue
                    seen_refs.add(rid)
                    if is_descendant(entity, target): found.append(rid)
                    additions = {key for key in nodes if is_descendant(key, target)} - reachable
                    if additions:
                        reachable.update(additions); changed = True
            return found

        entry_ids = [root.get("entrySurfaceId") for root in roots.values()]
        check(len(entry_ids) == len(set(entry_ids)), "root_entry_surfaces_unique")
        for root_id, root in roots.items():
            sid = root.get("entrySurfaceId")
            check(surface_bindings.get(sid) == chapter_by_root.get(root_id), "root_surface_bound_to_chapter",
                  rootId=root_id, surfaceId=sid, entityId=surface_bindings.get(sid))
            if sid in included:
                check(included[sid].get("navigationOwnerIds") == [root_id], "root_surface_ownership", rootId=root_id)
                check(included[sid].get("parentSurfaceIds") == [], "root_surface_has_no_parent", rootId=root_id)

        for sid, surface in included.items():
            owner_ids = surface.get("navigationOwnerIds")
            parent_ids = surface.get("parentSurfaceIds")
            check(id_list(surface.get("sourceIds"), True), "surface_structure_sources", surfaceId=sid)
            entity = surface_bindings.get(sid)
            global_entry = entity in inventory.get("frontOnlyReferences", []) and chapter_for.get(entity) in shared_chapters
            good_owners = check(id_list(owner_ids, not global_entry), "surface_navigation_owner_ids", surfaceId=sid)
            if global_entry:
                check(owner_ids == [], "global_entry_has_no_product_navigation_owner", surfaceId=sid)
            good_parents = check(id_list(parent_ids), "surface_parent_ids", surfaceId=sid)
            owner_ids = owner_ids if good_owners else []
            parent_ids = parent_ids if good_parents else []
            check(set(owner_ids) <= set(roots), "surface_navigation_owners_registered", surfaceId=sid)
            check(all(parent in included and parent != sid for parent in parent_ids),
                  "surface_parents_registered", surfaceId=sid, parentSurfaceIds=parent_ids)
            entity = surface_bindings.get(sid)
            if entity not in nodes:
                continue
            actual_chapter = chapter_for[entity]
            actual_root = nodes[actual_chapter].get("navigationRootId")
            shared = actual_chapter in shared_chapters
            usage = {}
            if shared:
                for root_id in owner_ids:
                    found = applicable_refs(entity, root_id)
                    usage[root_id] = found
                    check(bool(found), "shared_surface_reference_at_root", surfaceId=sid,
                          entityId=entity, rootId=root_id)
            else:
                check(owner_ids == [actual_root], "surface_navigation_owner_exact",
                      surfaceId=sid, entityId=entity, expected=owner_ids, actual=[actual_root])
            for parent_id in parent_ids:
                parent_entity = surface_bindings.get(parent_id)
                if parent_entity not in nodes:
                    continue
                same_allowed = (surface.get("kind") == "region" and not surface.get("requiresOwnIdentity"))
                ancestry_ok = is_descendant(entity, parent_entity) and (entity != parent_entity or same_allowed)
                nearest = nearest_source_entity(entity)
                direct_ok = ancestry_ok and (entity == parent_entity or nearest == parent_entity)
                # Only an explicit reuse can relocate a definition. A merely
                # reachable but wrong direct ancestor may not use a broad ref
                # to silently flatten another mapped source container.
                reused_ok = False
                if not direct_ok and shared and not ancestry_ok:
                    relevant_roots = set(owner_ids) & set(included.get(parent_id, {}).get("navigationOwnerIds", []))
                    reused_ok = bool(relevant_roots) and reference_preserves_parent(entity, parent_entity)
                direct_ok = direct_ok or reused_ok
                if ancestry_ok and entity != parent_entity:
                    check(nearest == parent_entity, "surface_nearest_source_parent_matches",
                          surfaceId=sid, parentSurfaceId=parent_id, entityId=entity,
                          expectedParentEntityId=parent_entity, actualParentEntityId=nearest)
                check(direct_ok, "surface_container_parent_matches", surfaceId=sid, parentSurfaceId=parent_id,
                      entityId=entity, parentEntityId=parent_entity)
            surface_results.append({"surfaceId": sid, "entityId": entity, "chapterId": actual_chapter,
                                    "navigationOwnerIds": owner_ids, "parentSurfaceIds": parent_ids,
                                    "sharedReferences": usage})

        # A shared chapter may have organizational containers, but every module
        # carrying rules must lie within an explicitly reusable definition.
        for entity, node in nodes.items():
            if chapter_for[entity] not in shared_chapters or not node.get("groups"):
                continue
            definitions = [key for key, candidate in nodes.items()
                           if kinds[key] in ("page", "module") and is_descendant(entity, key)
                           and isinstance(candidate.get("sharedDefinition"), dict)]
            check(bool(definitions) or entity in inventory.get("frontOnlyReferences", []),
                  "shared_rules_have_definition", entityId=entity)

        def parent_cycle(sid, trail):
            if sid in trail:
                return True
            parents_for = included.get(sid, {}).get("parentSurfaceIds", [])
            return any(parent_cycle(parent, trail | {sid}) for parent in parents_for if parent in included)
        for sid in included:
            check(not parent_cycle(sid, set()), "source_container_cycle", surfaceId=sid)

        if docx_path is not None:
            docx_path = Path(docx_path).resolve()
            inputs["docx"] = digest(docx_path)
            _audit_word(docx_path, model, nodes, chapter_for, kinds, check)

        check(digest(inventory_path) == inputs["inventory"] and digest(model_path) == inputs["model"],
              "navigation_inputs_stable")
        return report()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, BadZipFile, ET.ParseError) as exc:
        check(False, "navigation_invalid_input", detail=str(exc))
        return report()


def _audit_word(path, model, nodes, chapter_for, kinds, check):
    chapters = model["chapters"]
    # Import the pure title formatter only after the caller is fully initialized.
    # This never calls the model validator or the structural auditor.
    from docx_structure_contract_audit import heading_text, pending_heading
    with ZipFile(path) as archive:
        root = __import__("docx_logical_rows").canonicalize(ET.fromstring(archive.read("word/document.xml")))
        styles = ET.fromstring(archive.read("word/styles.xml"))
    parents = {child: parent for parent in root.iter() for child in parent}
    paragraphs = list(root.iter(TAG + "p"))
    order = {paragraph: index for index, paragraph in enumerate(paragraphs)}
    starts = {}
    ends = {element.get(TAG + "id"): element for element in root.iter(TAG + "bookmarkEnd")}
    for bookmark in root.iter(TAG + "bookmarkStart"):
        starts.setdefault(bookmark.get(TAG + "name"), []).append(bookmark)
    style_map = {s.get(TAG + "styleId"): s for s in styles.findall("w:style", NS)}

    def paragraph_for(name, expected=None):
        candidates = starts.get(name, [])
        if not check(len(candidates) == 1, "word_structure_bookmark_unique", bookmark=name):
            return None
        marker = candidates[0]
        paragraph = marker
        while paragraph is not None and paragraph.tag != TAG + "p":
            paragraph = parents.get(paragraph)
        if not check(paragraph is not None, "word_structure_bookmark_paragraph", bookmark=name):
            return None
        end = ends.get(marker.get(TAG + "id"))
        if not check(end is not None and parents.get(end) is parents.get(marker),
                     "word_structure_bookmark_range", bookmark=name):
            return None
        siblings = list(parents[marker])
        marked = siblings[siblings.index(marker) + 1:siblings.index(end)]
        actual = "".join(t.text or "" for item in marked for t in item.iter(TAG + "t"))
        if expected is not None:
            check(actual == expected, "word_structure_heading_text", bookmark=name, expected=expected, actual=actual)
        return paragraph

    def effective_outline(paragraph):
        direct = paragraph.find("w:pPr/w:outlineLvl", NS)
        if direct is not None:
            return direct.get(TAG + "val")
        style = paragraph.find("w:pPr/w:pStyle", NS)
        sid = style.get(TAG + "val") if style is not None else None
        seen = set()
        while sid in style_map and sid not in seen:
            seen.add(sid)
            style = style_map[sid]
            outline = style.find("w:pPr/w:outlineLvl", NS)
            if outline is not None:
                return outline.get(TAG + "val")
            based_on = style.find("w:basedOn", NS)
            sid = based_on.get(TAG + "val") if based_on is not None else None
        return None

    chapter_positions, chapter_paragraphs = [], set()
    for chapter in chapters:
        cid = chapter["id"]
        paragraph = paragraph_for(bookmark_name("heading", cid), heading_text(model, chapter))
        if paragraph is None:
            continue
        chapter_positions.append((order[paragraph], cid))
        chapter_paragraphs.add(paragraph)
        if chapter.get("chapterType") == "product":
            check(effective_outline(paragraph) == "0", "word_product_root_outline", chapterId=cid)
            level = paragraph.find("w:pPr/w:numPr/w:ilvl", NS)
            check(level is not None and level.get(TAG + "val") == "0", "word_product_root_numbering", chapterId=cid)
        else:
            # Appendix headings may be navigable at outline level 0, but they
            # must not acquire the product chapter's native decimal numbering.
            check(paragraph.find("w:pPr/w:numPr", NS) is None, "word_shared_root_not_product_numbered", chapterId=cid)
    check([cid for _, cid in sorted(chapter_positions)] == [chapter["id"] for chapter in chapters],
          "word_chapter_order_exact")
    if model.get("pendingQuestions"):
        paragraph = paragraph_for(bookmark_name("appendix", "pendingQuestions"), pending_heading(model))
        if paragraph is not None:
            chapter_paragraphs.add(paragraph)
            check(paragraph.find("w:pPr/w:numPr", NS) is None, "word_pending_appendix_not_product_numbered")
    body = root.find("w:body", NS)
    for paragraph in body.findall("w:p", NS) if body is not None else []:
        if effective_outline(paragraph) == "0":
            check(paragraph in chapter_paragraphs, "word_unbound_root_heading",
                  text="".join(t.text or "" for t in paragraph.iter(TAG + "t")))

    positions = sorted(chapter_positions)
    for entity, node in nodes.items():
        if kinds[entity] == "chapter":
            continue
        kind = "heading" if kinds[entity] == "page" else "module"
        paragraph = paragraph_for(bookmark_name(kind, entity))
        if paragraph is None:
            continue
        preceding = [cid for position, cid in positions if position <= order[paragraph]]
        actual = preceding[-1] if preceding else None
        check(actual == chapter_for[entity], "word_entity_chapter_ownership", entityId=entity,
              expectedChapterId=chapter_for[entity], actualChapterId=actual)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--docx", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    protected = {args.inventory.resolve(), args.model.resolve()}
    if args.docx:
        protected.add(args.docx.resolve())
    if args.out.resolve() in protected:
        parser.error("Report path must differ from read-only inputs")
    result = run(args.inventory, args.model, args.docx)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%y%m%d_%H%M")
    basename = re.sub(r"_\d{6}_\d{4}$", "", args.out.stem)
    destination = args.out.with_name(f"{basename}_{stamp}{args.out.suffix or '.json'}")
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(destination), "status": result["status"],
                      "errors": len(result["errors"]), "pending": len(result["pending"])}, ensure_ascii=False))
    return 0 if result["status"] in ("passed", "not_required") else 1


if __name__ == "__main__":
    raise SystemExit(main())
