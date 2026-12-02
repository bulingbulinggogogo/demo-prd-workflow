"""Check independently recorded operation effects and timing against PRD rules."""
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from interaction_coverage_audit import NS, W, ancestor, bm, digest, ids, nonblank

TIMING_PHASES = {"start", "during", "end"}
EVIDENCE_KINDS = {"static", "trace", "active_code", "user_statement"}


def run(inventory, model, inventory_path, docx_path=None):
    errors, pending = [], []
    inventory_path = Path(inventory_path)
    evidence_hashes = {}

    def check(ok, code, **context):
        if not ok:
            errors.append({"code": code, **context})
        return bool(ok)

    def index(rows, key, kind):
        found = {}
        if not check(isinstance(rows, list), "behavior_records_required", kind=kind):
            return found
        for row in rows:
            if not check(isinstance(row, dict) and nonblank(row.get(key)),
                         "behavior_id_required", kind=kind):
                continue
            identity = row[key]
            if check(identity not in found, "behavior_duplicate_id", kind=kind, id=identity):
                found[identity] = row
        return found

    review = inventory.get("behaviorReview")
    if check(isinstance(review, dict), "behavior_review_required"):
        status = review.get("status")
        check(status in {"verified", "pending", "not_applicable"}
              and nonblank(review.get("reviewer")) and nonblank(review.get("method")),
              "behavior_review_basis")
        if status == "pending":
            pending.append({"code": "behavior_source_review_pending"})
    else:
        status = None

    registered = {}
    for record in inventory.get("sourceFiles", []):
        registered[(inventory_path.parent / record["path"]).resolve()] = record["sha256"]

    def source_valid(effect):
        source = effect.get("evidence")
        if (not isinstance(source, dict) or not nonblank(source.get("path"))
                or not nonblank(source.get("locator"))
                or source.get("kind") not in EVIDENCE_KINDS):
            return False
        path = (inventory_path.parent / source["path"]).resolve()
        if path not in registered:
            return False
        if path not in evidence_hashes:
            evidence_hashes[path] = digest(path) if path.is_file() else None
        return evidence_hashes[path] is not None and evidence_hashes[path] == registered[path]

    surfaces = index(inventory.get("surfaces"), "id", "surfaces")
    scenarios = index(inventory.get("behaviorScenarios"), "id", "scenarios")
    bindings = index(model.get("behaviorBindings"), "effectId", "bindings")
    check(status != "not_applicable" or not scenarios, "behavior_review_scope_conflict")
    check(status != "verified" or bool(scenarios), "behavior_verified_requires_scenarios")

    items = {}

    def collect(node, owner=None):
        owner = node.get("id", owner)
        for group in node.get("groups", []):
            for item in group.get("items", []):
                items[item["itemId"]] = (owner, item)
        for field in ("chapters", "pages", "modules"):
            for child in node.get(field, []):
                collect(child, owner)

    collect(model)
    word_bookmarks = defaultdict(list)
    if docx_path is not None:
        with ZipFile(docx_path) as package:
            root = __import__("docx_logical_rows").canonicalize(etree.fromstring(package.read("word/document.xml")))
        for start in root.xpath("//w:bookmarkStart", namespaces=NS):
            word_bookmarks[start.get(f"{{{W}}}name")].append(start)

    def word_text(item_id):
        starts = word_bookmarks[bm("rule", item_id)]
        if len(starts) != 1:
            return ""
        start = starts[0]
        if start.getparent() is not ancestor(start, "p"):
            return ""
        anchor = start.get(f"{{{W}}}id")
        parts = []
        for sibling in start.itersiblings():
            if sibling.tag == f"{{{W}}}bookmarkEnd" and sibling.get(f"{{{W}}}id") == anchor:
                return "".join(parts)
            parts.extend(sibling.xpath(".//w:t/text()", namespaces=NS))
        return ""

    verified_ids, seen_ids = set(), set()
    for scenario_id, scenario in scenarios.items():
        kind = scenario.get("kind")
        surface = surfaces.get(scenario.get("surfaceId"), {})
        check(kind in {"operation", "timing"} and surface.get("disposition") == "included"
              and nonblank(scenario.get("trigger")) and nonblank(scenario.get("condition")),
              "behavior_scenario_context", scenarioId=scenario_id)
        effects = index(scenario.get("effects"), "id", "effects")
        check(bool(effects), "behavior_scenario_empty", scenarioId=scenario_id)
        phases, reviewed = set(), set()
        for effect_id, effect in effects.items():
            phase = effect.get("phase")
            disposition = effect.get("disposition")
            target = effect.get("target")
            check(effect_id not in seen_ids, "behavior_duplicate_effect", effectId=effect_id)
            seen_ids.add(effect_id)
            if nonblank(phase):
                phases.add(phase)
            if disposition != "not_applicable" and nonblank(phase):
                reviewed.add(phase)
            check((kind == "timing" and phase in TIMING_PHASES)
                  or (kind == "operation" and phase == "result"),
                  "behavior_effect_phase", effectId=effect_id)
            check(nonblank(target) and source_valid(effect) and ids(effect.get("sourceIds"), True),
                  "behavior_source_anchor", effectId=effect_id)
            check(disposition in {"verified", "unverified", "not_applicable"},
                  "behavior_effect_disposition", effectId=effect_id)
            if disposition != "verified":
                check(nonblank(effect.get("reason")) and "requiredText" not in effect,
                      "behavior_unconfirmed_requires_reason", effectId=effect_id)
                if disposition == "unverified":
                    pending.append({"code": "behavior_effect_unverified", "effectId": effect_id,
                                    "scenarioId": scenario_id, "reason": effect.get("reason")})
                continue
            verified_ids.add(effect_id)
            evidence = effect.get("evidence")
            evidence_kind = evidence.get("kind") if isinstance(evidence, dict) else None
            claim_kind = effect.get("claimKind")
            check(claim_kind in {"display", "transition"},
                  "behavior_claim_kind", effectId=effect_id)
            check(evidence_kind in EVIDENCE_KINDS
                  and (claim_kind != "transition" or evidence_kind != "static"),
                  "behavior_evidence_supports_claim_kind", effectId=effect_id)
            binding = bindings.get(effect_id)
            if not check(binding is not None, "behavior_effect_unbound", effectId=effect_id):
                continue
            item_id = binding.get("itemId")
            owner, item = items.get(item_id, (None, {}))
            required = effect.get("requiredText")
            check(owner is not None and owner == binding.get("ownerId"),
                  "behavior_rule_owner", effectId=effect_id, itemId=item_id)
            check(bool(set(effect.get("sourceIds", [])) & set(item.get("sourceIds", []))),
                  "behavior_rule_source", effectId=effect_id, itemId=item_id)
            if check(nonblank(required) and required in item.get("text", ""),
                     "behavior_effect_text_missing", effectId=effect_id, itemId=item_id) and docx_path is not None:
                check(required in word_text(item_id), "behavior_effect_missing_in_word",
                      effectId=effect_id, itemId=item_id)
        if kind == "timing":
            check(TIMING_PHASES <= phases and bool(reviewed), "behavior_timing_phases_missing",
                  scenarioId=scenario_id, missing=sorted(TIMING_PHASES - phases))
        if kind == "operation":
            check(bool(reviewed), "behavior_operation_requires_result", scenarioId=scenario_id)

    for effect_id in sorted(bindings.keys() - verified_ids):
        check(False, "behavior_unverified_or_unknown_bound", effectId=effect_id)

    return {"status": "failed" if errors else "needs_verification" if pending else "passed",
            "errors": errors, "pending": pending, "scenarios": len(scenarios),
            "effects": len(seen_ids), "verifiedEffects": len(verified_ids),
            "actualWordChecked": docx_path is not None}
