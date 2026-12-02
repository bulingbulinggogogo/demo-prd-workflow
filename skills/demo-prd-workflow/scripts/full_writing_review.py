"""Enforce source-to-Word ownership and coverage for the complete scope."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import re

from lxml import etree as ET
from docx_structure_contract_audit import NS, W, bookmark_name, paragraph_text
from written_structure_audit import normalized


def audit(inventory, model, docx_path=None):
    errors = []

    def check(condition, code, key=None, **detail):
        if not condition:
            errors.append(dict(code=code, ownerKey=key, **detail))
        return condition

    review = inventory.get("fullWritingReview") or {}
    if not check(review.get("basis") and isinstance(review.get("records"), list) and review["records"],
                 "full_writing_source_census_required"):
        return errors

    expected = {}
    children = defaultdict(list)
    source_cache = {}
    for record in review["records"]:
        key = record.get("ownerKey")
        if not check(key and key not in expected, "full_writing_owner_unique", key):
            continue
        expected[key] = record
        children[record.get("parentKey")].append(key)
        source = record.get("source") or {}
        path = source.get("path")
        if path and path not in source_cache:
            try:
                content = Path(path).read_bytes()
            except OSError:
                content = b""
            source_cache[path] = (content, sha256(content).hexdigest())
        content, digest = source_cache.get(path, (b"", None))
        excerpt = source.get("contains", "")
        check(content and excerpt and excerpt.encode() in content and digest==source.get("sha256"),
              "full_writing_owner_source", key)
        if record.get("nameKind") == "ui":
            display = record.get("visibleTitle", "")
            check(bool(display and normalized(display) in normalized(excerpt)
                       and normalized(display) == normalized(record.get("title"))),
                  "full_writing_visible_title", key)
        else:
            check(record.get("nameKind")=="descriptive" and bool(record.get("nameReason")),
                  "full_writing_descriptive_title_reason", key)
        check(record.get("kind") and record.get("fieldTreatment") in ("enumerated", "table", "reference", "no_independent_fields", "pending")
              and record.get("fieldEvidence"), "full_writing_fields_disposition", key)

    actual = {}
    actual_children = defaultdict(list)

    def visit(owner, parent, anchor, kind):
        key = owner.get("interfaceKey")
        if not check(key and key not in actual, "full_writing_model_owner_unique", key):
            return
        actual[key] = owner, parent, anchor, kind
        actual_children[parent].append(key)
        for child in owner.get("modules", []):
            visit(child, key, "module", child.get("interfaceKind"))

    for chapter in model.get("chapters", []):
        for page in chapter.get("pages", []):
            visit(page, chapter["id"], "ov", "page")

    check(set(expected)==set(actual), "full_writing_inventory_model_parity",
          missing=sorted(set(expected)-set(actual)), undocumented=sorted(set(actual)-set(expected)))
    for parent in children.keys() | actual_children.keys():
        check(children[parent]==actual_children[parent], "full_writing_direct_children_order", parent,
              expected=children[parent], actual=actual_children[parent])

    parts = {r["ownerKey"]: r.get("parts", []) for r in inventory.get("writtenStructure", {}).get("surfaces", [])}
    tables = {r["partId"] for r in inventory.get("interfaceDetails", {}).get("tables", [])}
    for key, record in expected.items():
        if record.get("fieldTreatment")=="enumerated":
            check(bool(parts.get(key)), "full_writing_fields_need_list", key)
        if record.get("fieldTreatment")=="table":
            check(key in tables, "full_writing_fields_need_table_review", key)
        if key not in actual:
            continue
        owner, parent, _, kind = actual[key]
        check(parent==record.get("parentKey") and kind==record.get("kind"),
              "full_writing_owner_binding", key, expectedParent=record.get("parentKey"), actualParent=parent)
        check(owner.get("title")==record.get("title"), "full_writing_owner_title", key,
              expected=record.get("title"), actual=owner.get("title"))
        intro = re.sub(r"[\W_]+", "", owner.get("summary", ""))
        title = re.sub(r"[\W_]+", "", owner.get("title", ""))
        check(bool(intro) and intro!=title, "full_writing_owner_summary", key)
        if record.get("outlineSection"):
            check(kind in ("page","subpage") or kind=="tab" and record.get("tabScope")=="page",
                  "full_writing_outline_only_independent_page", key)
        check(bool(record.get("outlineSection")) == bool(owner.get("outlineSection")),
              "full_writing_outline_role", key)
        if owner.get("modules"):
            check(owner.get("compositionScope")=="interface_only" or not owner.get("groups"),
                  "full_writing_interface_composition", key)

    if not docx_path:
        return errors
    with ZipFile(docx_path) as package:
        root = __import__("docx_logical_rows").canonicalize(ET.fromstring(package.read("word/document.xml")))
    bookmarks = defaultdict(list)
    for point in root.xpath("//w:bookmarkStart", namespaces=NS):
        bookmarks[point.get(f"{{{W}}}name")].append(point.getparent())

    def paragraph(kind, identifier):
        found = bookmarks[bookmark_name(kind, identifier)]
        return found[0] if len(found)==1 else None

    for key, record in expected.items():
        if key not in actual:
            continue
        owner, parent, anchor, _ = actual[key]
        identifier = owner["id"]
        printed = paragraph(anchor, identifier)
        title = normalized(record.get("title"))
        heading_expected = anchor=="ov" or record.get("outlineSection") is True
        check(printed is not None and (heading_expected or normalized(paragraph_text(printed)).endswith(title)),
              "full_writing_actual_owner_title", key)
        if heading_expected:
            heading = paragraph("heading", identifier)
            check(heading is not None and normalized(paragraph_text(heading)).endswith(title),
                  "full_writing_actual_page_heading", key)
        summary = paragraph("summary", identifier)
        if check(summary is not None and bool(normalized(paragraph_text(summary))),
                 "full_writing_actual_summary", key):
            local = summary.getparent()
            actual_text = [normalized(paragraph_text(p)) for p in local.findall("w:p", NS)]
            for literal in record.get("literalTerms", []):
                check(normalized(literal) and any(normalized(literal) in x for x in actual_text),
                      "full_writing_actual_visible_term", key, expected=literal)
        if parent in actual:
            p_owner = actual[parent][0]
            link = paragraph("child", p_owner["id"]+"__"+identifier)
            check(link is not None and title in normalized(paragraph_text(link)),
                  "full_writing_actual_parent_lists_child", key, expectedParent=parent)
        seen = set()
        for group in owner.get("groups", []):
            for item in group.get("items", []):
                point = paragraph("rule", item["itemId"])
                check(point is not None and summary is not None and point not in seen and point.getparent()==summary.getparent(),
                      "full_writing_actual_distinct_local_rule", key, ruleId=item["itemId"])
                if point is not None:
                    seen.add(point)
    return errors

def audit_field_receipts(inventory):
    """Distinguish full field review from a structure-only preview."""
    errors, pending = [], []
    if inventory.get("authoringMode") != "fresh":
        return {"errors": errors, "pending": pending}
    field_lists = {item["ownerKey"]: [part["label"] for part in item.get("parts", [])]
                   for item in inventory.get("writtenStructure", {}).get("surfaces", [])}
    census=inventory.get('fieldCensus')
    if census is not None:
        entries={x.get('ownerKey'):x for x in census}
        expected_keys={x['ownerKey'] for x in inventory.get('fullWritingReview',{}).get('records',[])}
        if len(entries)!=len(census) or set(entries)!=expected_keys:
            errors.append(dict(code='independent_field_census_full_scope'))
        for key,entry in entries.items():
            evidence=entry.get('evidence',{})
            try:
                raw=Path(evidence['path']).read_bytes()
                valid=sha256(raw).hexdigest()==evidence.get('sha256') and bool(evidence.get('locator'))
            except (KeyError,OSError,TypeError):valid=False
            if not valid or not isinstance(entry.get('labels'),list) or not entry.get('reason'):
                errors.append(dict(code='independent_field_census_source',ownerKey=key))
        field_lists={key:entry.get('labels',[]) for key,entry in entries.items()}
    columns = {item["partId"]: item.get("columns", [])
               for item in inventory.get("interfaceDetails", {}).get("tables", [])}
    for record in inventory.get("fullWritingReview", {}).get("records", []):
        key = record["ownerKey"]
        review = record.get("fieldReview") or {}
        if review.get("status") == "pending":
            if not str(review.get("reason") or "").strip():
                errors.append(dict(code="full_field_pending_requires_reason", ownerKey=key))
            pending.append(dict(code="full_field_review_pending", ownerKey=key, reason=review.get("reason")))
            continue
        if review.get("status") != "reviewed":
            errors.append(dict(code="full_field_review_required", ownerKey=key))
            continue
        evidence = review.get("evidence", {})
        try:
            present = (evidence.get("kind") in ("runtime", "active_source")
                       and sha256(Path(evidence["path"]).read_bytes()).hexdigest() == evidence["sha256"])
        except (KeyError, OSError, TypeError):
            present = False
        if not present:
            errors.append(dict(code="full_field_review_evidence", ownerKey=key))
        decision = record["fieldTreatment"]
        labels = review.get("labels")
        expected = field_lists.get(key, []) if decision == "enumerated" else columns.get(key, []) if decision == "table" else []
        if labels != expected or (decision in ("enumerated", "table") and not expected):
            errors.append(dict(code="full_field_review_matches_independent_labels", ownerKey=key))
        if decision in ("no_independent_fields", "reference") and not str(review.get("reason") or "").strip():
            errors.append(dict(code="full_field_review_reason", ownerKey=key))
    return {"errors": errors, "pending": pending}
