#!/usr/bin/env python3
"""Audit the sourceIds/sourceFacts model contract against real sources and Word.

This is an alternative input contract to joint_coverage_audit's controls/states
inventory, not a converter to that inventory and not proof of source semantics,
state exhaustiveness, screenshot meaning, visibility, or overall completion.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from docx_structure_contract_audit import (
    audit, bookmark_name, load_model, now, output_path, resolve_path,
    owners, direct_children, has_composition, walk_modules, coverage_identity,
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entities(model: dict):
    """Every content entity and its actual bookmark ranges, including shared uses."""
    yield {"kind": "title", "id": "document", "node": model, "anchors": [("doc", "document")]}
    def module(m, parent):
        mid = m["id"]
        anchors = [("module", mid), ("summary", mid), ("child", f"{parent['id']}__{mid}")]
        if has_composition(model, m):
            anchors.append(("comp", mid))
        elif m.get("sharedRefs"):
            anchors.append(("sharedrefsintro", mid))
        if "sharedDefinition" in m:
            anchors.append(("shareddef", mid))
        yield {"kind": "module", "id": mid, "node": m, "anchors": anchors}
        for g in m.get("groups", []):
            ga = [("rule", g["id"])]
            if has_composition(model, m):
                ga.append(("child", f"{mid}__{g['id']}"))
            yield {"kind": "group", "id": g["id"], "node": g, "anchors": ga}
            for item in g["items"]:
                yield {"kind": "item", "id": item["itemId"], "node": item, "anchors": [("rule", item["itemId"])]}
        for ref in m.get("sharedRefs", []):
            yield {"kind": "sharedRef", "id": ref["id"], "node": ref, "anchors": [("child", f"{mid}__{ref['id']}")]}
        for child in m.get("modules", []):
            yield from module(child, m)
    for c in model["chapters"]:
        cid = c["id"]
        yield {"kind": "chapter", "id": cid, "node": c, "anchors": [(k, cid) for k in ("heading", "ov", "summary", "comp")]}
        for p in c["pages"]:
            pid = p["id"]
            yield {"kind": "page", "id": pid, "node": p, "anchors": [(k, pid) for k in ("heading", "ov", "summary", "comp")] + [("child", f"{cid}__{pid}")]}
            for m in p.get("modules", []):
                yield from module(m, p)
            for ref in p.get("sharedRefs", []):
                yield {"kind": "sharedRef", "id": ref["id"], "node": ref, "anchors": [("child", f"{pid}__{ref['id']}")]}
    for owner in owners(model):
        for index, entry in enumerate(owner.get("overviewCoverage", [])):
            yield {"kind": "overviewLocator", "id": coverage_identity(owner, index), "node": owner,
                   "anchors": [("map", coverage_identity(owner, index))]}
    for f in model.get("figures", []):
        fid = f["figureId"]
        yield {"kind": "figure", "id": fid, "node": f,
               "anchors": [(kind, f"{o['id']}__{fid}") for o in owners(model) if fid in o.get("figures", []) for kind in ("img", "fig")]}


def run(model_path: Path, facts_path: Path, docx_path: Path, ledger_path: Path) -> dict:
    paths = {"model": model_path.resolve(), "sourceFacts": facts_path.resolve(),
             "docx": docx_path.resolve(), "imageLedger": ledger_path.resolve()}
    input_hashes = {key: sha256(value) for key, value in paths.items()}
    model = load_model(paths["model"])
    facts_document = json.loads(paths["sourceFacts"].read_text(encoding="utf-8"))
    ledger = json.loads(paths["imageLedger"].read_text(encoding="utf-8"))
    checks = Counter()
    errors = []

    def check(condition, area, code, detail, **context):
        checks[f"{area}.{code}"] += 1
        if not condition:
            errors.append({"area": area, "code": code, "detail": detail, **context})
        return bool(condition)

    facts = facts_document.get("sourceFacts")
    check(isinstance(facts, list) and bool(facts), "source", "facts_nonempty",
          "source-facts顶层sourceFacts必须是非空数组")
    facts = facts if isinstance(facts, list) else []
    fact_map = {}
    file_cache = {}
    fact_results = []
    for index, fact in enumerate(facts):
        if not isinstance(fact, dict):
            check(False, "source", "fact_object", "sourceFacts每项必须为对象", index=index)
            continue
        fid = fact.get("id")
        valid_id = check(isinstance(fid, str) and bool(fid.strip()), "source", "fact_identity",
                         "每条sourceFact必须有非空id", index=index)
        if valid_id:
            check(fid not in fact_map, "source", "fact_id_unique", "sourceFacts存在重复ID", id=fid)
            fact_map[fid] = fact
        sources = fact.get("source")
        check(isinstance(sources, list) and bool(sources), "source", "sources_nonempty",
              "sourceFact.source必须是非空来源数组", id=fid)
        source_results = []
        for si, source in enumerate(sources if isinstance(sources, list) else []):
            before_errors = len(errors)
            if not isinstance(source, dict):
                check(False, "source", "source_object", "source项必须为对象", id=fid, sourceIndex=si)
                continue
            source_name = source.get("path")
            path_valid = check(isinstance(source_name, str) and bool(source_name.strip()), "source", "source_path",
                               "来源必须给出非空path", id=fid, sourceIndex=si)
            if not path_valid:
                continue
            source_path = resolve_path(source_name, paths["sourceFacts"].parent)
            result = {"path": str(source_path), "declaredSha256": source.get("sha256"),
                      "startLine": source.get("startLine"), "endLine": source.get("endLine"),
                      "exactText": source.get("exactText")}
            if not check(source_path.is_file(), "source", "source_file_exists", "来源文件不存在", id=fid, path=str(source_path)):
                result["passed"] = False
                source_results.append(result)
                continue
            if source_path not in file_cache:
                raw = source_path.read_bytes()
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    text = None
                file_cache[source_path] = {"sha256": hashlib.sha256(raw).hexdigest(), "text": text,
                                          "lines": text.splitlines(keepends=True) if text is not None else []}
            actual = file_cache[source_path]
            result["actualSha256"] = actual["sha256"]
            result["fileLineCount"] = len(actual["lines"])
            expected_hash = source.get("sha256")
            check(isinstance(expected_hash, str) and bool(re.fullmatch(r"[0-9a-f]{64}", expected_hash)),
                  "source", "sha256_format", "来源SHA必须是64位小写十六进制", id=fid, path=str(source_path))
            check(expected_hash == actual["sha256"], "source", "source_sha256", "来源真实文件SHA与声明不符", id=fid, path=str(source_path))
            utf8_valid = check(actual["text"] is not None, "source", "source_utf8", "来源文件必须是可读取的UTF-8文本", id=fid, path=str(source_path))
            start, end = source.get("startLine"), source.get("endLine")
            valid_range = type(start) is int and type(end) is int and 1 <= start <= end <= len(actual["lines"])
            check(valid_range, "source", "source_line_range", "来源行段必须存在且有效", id=fid,
                  path=str(source_path), startLine=start, endLine=end, lineCount=len(actual["lines"]))
            exact = source.get("exactText")
            valid_exact = check(isinstance(exact, str) and bool(exact), "source", "exact_text_nonempty",
                                "exactText必须是非空精确原文", id=fid, path=str(source_path))
            if utf8_valid and valid_range and valid_exact:
                region = "".join(actual["lines"][start - 1:end])
                check(exact in region, "source", "exact_text_in_declared_lines",
                      "exactText未逐字符出现在声明的真实来源行段", id=fid, path=str(source_path), startLine=start, endLine=end)
            result["passed"] = before_errors == len(errors)
            source_results.append(result)
        fact_results.append({"id": fid, "sources": source_results,
                             "sourceCheckPassed": bool(source_results) and all(s.get("passed", False) for s in source_results)})

    entity_results = []
    used_facts = defaultdict(list)
    all_entities = list(entities(model))
    for entity in all_entities:
        refs = entity["node"].get("sourceIds")
        valid_refs = isinstance(refs, list) and bool(refs) and all(isinstance(x, str) and x.strip() for x in refs)
        check(valid_refs, "source", "entity_source_ids", "每个正文实体及共用引用必须有非空sourceIds",
              kind=entity["kind"], id=entity["id"])
        refs = refs if isinstance(refs, list) else []
        check(len(refs) == len({str(x) for x in refs}), "source", "entity_source_ids_unique",
              "同一实体sourceIds不得重复", kind=entity["kind"], id=entity["id"])
        unresolved = []
        for fid in refs:
            if not isinstance(fid, str):
                unresolved.append(fid)
                continue
            if check(fid in fact_map, "source", "entity_source_exists", "正文实体sourceId未在独立sourceFacts登记",
                     kind=entity["kind"], id=entity["id"], sourceId=fid):
                used_facts[fid].append({"kind": entity["kind"], "id": entity["id"]})
            else:
                unresolved.append(fid)
        entity_results.append({"kind": entity["kind"], "id": entity["id"], "sourceIds": refs,
                               "unresolvedSourceIds": unresolved,
                               "expectedWordAnchors": [bookmark_name(k, i) for k, i in entity["anchors"]]})

    reference = resolve_path(model["referenceDocx"], paths["model"].parent) if model.get("referenceDocx") else None
    word_report = audit(model, paths["docx"], paths["model"].parent, paths["imageLedger"], reference)
    check(word_report["status"] == "passed", "word", "actual_structure_contract",
          "模型到真实Word的逐段文字、原生层级、逻辑行及实际嵌图审核未通过",
          structureErrors=word_report.get("errors", []))
    actual_anchors = {a["bookmark"]: a for a in word_report.get("actualWordAnchors", [])}
    declared_anchors = {}
    for anchor in ledger.get("wordAnchors", []):
        name = anchor.get("bookmark")
        check(name not in declared_anchors, "mapping", "ledger_anchor_unique", "图账本有重复书签身份", bookmark=name)
        declared_anchors[name] = anchor
    for entity in all_entities:
        refs = entity["node"].get("sourceIds", [])
        for kind, identifier in entity["anchors"]:
            name = bookmark_name(kind, identifier)
            actual = actual_anchors.get(name)
            declared = declared_anchors.get(name)
            check(actual is not None, "mapping", "entity_anchor_actual", "实体对应书签在实际Word缺失", kind=entity["kind"], id=entity["id"], bookmark=name)
            check(declared is not None and declared.get("sourceIds") == refs, "mapping", "entity_anchor_source_ids",
                  "图账本书签sourceIds与实际模型实体不一致", kind=entity["kind"], id=entity["id"], bookmark=name,
                  expected=refs, actual=declared.get("sourceIds") if declared else None)
    figure_by_id = {f["figureId"]: f for f in model.get("figures", [])}
    for placement in ledger.get("placements", []):
        fid = placement.get("figureId")
        figure = figure_by_id.get(fid)
        check(figure is not None and placement.get("sourceIds") == figure.get("sourceIds"), "mapping", "placement_source_ids",
              "实际图片placement的来源身份与模型figure不一致", figureId=fid, instanceId=placement.get("instanceId"))
        for key, hash_key in (("sourcePath", "sourceSha256"), ("rawPath", "rawSha256")):
            image_path_value = placement.get(key)
            exists = isinstance(image_path_value, str) and bool(image_path_value)
            image_path = resolve_path(image_path_value, paths["imageLedger"].parent) if exists else None
            exists = bool(image_path is not None and image_path.is_file())
            check(exists, "mapping", "image_file_exists", "图账本原图/使用图路径必须实际存在", instanceId=placement.get("instanceId"), field=key)
            if exists:
                check(sha256(image_path) == placement.get(hash_key), "mapping", "image_file_sha256",
                      "图账本原图/使用图SHA与实际文件不符", instanceId=placement.get("instanceId"), field=hash_key, path=str(image_path))
                if figure is not None:
                    model_value = figure.get("path") if key == "sourcePath" else figure.get("rawPath", figure.get("path"))
                    model_image = resolve_path(model_value, paths["model"].parent) if isinstance(model_value, str) and model_value else None
                    model_exists = model_image is not None and model_image.is_file()
                    check(model_exists and sha256(image_path) == sha256(model_image), "mapping", "image_model_file_binding",
                          "图账本原图/使用图与模型声明的实际文件内容不一致", instanceId=placement.get("instanceId"), field=key,
                          ledgerPath=str(image_path), modelPath=str(model_image) if model_image else None)
    for key in ("model", "docx"):
        declared = ledger.get(key)
        declared_path = resolve_path(declared, paths["imageLedger"].parent) if isinstance(declared, str) and declared else None
        exists = declared_path is not None and declared_path.is_file()
        check(exists, "mapping", "ledger_declared_artifact_exists", "图账本声明的model/docx必须真实存在", artifact=key, declared=declared)
        if exists:
            check(sha256(declared_path) == input_hashes[key], "mapping", "ledger_declared_artifact_sha256",
                  "图账本声明的模型/Word与本次实际输入不是相同内容", artifact=key, declared=str(declared_path), actual=str(paths[key]))
    for key, path in paths.items():
        check(sha256(path) == input_hashes[key], "mapping", "input_stable_during_audit", "核验期间输入文件发生变化，需重新执行", artifact=key, path=str(path))
    for source_path, actual in file_cache.items():
        check(sha256(source_path) == actual["sha256"], "source", "source_stable_during_audit",
              "核验期间来源文件发生变化，需重新执行", path=str(source_path))

    source_passed = not any(e["area"] == "source" for e in errors)
    word_passed = word_report["status"] == "passed"
    mapping_passed = not any(e["area"] == "mapping" for e in errors)
    return {"schemaVersion": "source-bindings-v1", "generatedAt": now(),
        "status": "passed" if source_passed and word_passed and mapping_passed else "failed",
        "sourceBindingPassed": source_passed, "wordBindingPassed": word_passed,
        "declaredMappingPassed": mapping_passed, "overallComplete": False,
        "completionStatus": "not_assessed_by_this_tool",
        "inputs": {key: {"path": str(path), "sha256": input_hashes[key]} for key, path in paths.items()},
        "summary": {"checks": sum(checks.values()), "errors": len(errors), "entities": len(all_entities),
                    "sourceFacts": len(facts), "mappedSourceFacts": len(used_facts),
                    "unmappedSourceFacts": len([fid for fid in fact_map if fid not in used_facts]),
                    "sourceFiles": len(file_cache), "actualWordAnchors": len(actual_anchors),
                    "actualImageInstances": len(word_report.get("actualImagePlacements", []))},
        "checksByType": dict(checks), "errors": errors, "entitySourceBindings": entity_results,
        "sourceFactChecks": fact_results,
        "mappedSourceFacts": [{"id": fid, "entities": bindings} for fid, bindings in used_facts.items()],
        "unmappedSourceFacts": [fact for fact in facts if isinstance(fact, dict) and fact.get("id") not in used_facts],
        "unmappedPolicy": "独立源事实允许作为存证保留，不为消除未映射数而强写正文。",
        "sourceFiles": [{"path": str(path), "sha256": cached["sha256"], "lineCount": len(cached["lines"])} for path, cached in file_cache.items()],
        "wordStructureAudit": word_report,
        "notVerified": ["来源片段是否在语义上支持每条正文条件、动作、结果及范围", "控件/状态是否独立枚举完整及本轮真实运行缺口",
                        "截图画面是否表达所需状态、互斥关系及隐藏内容过滤", "图中裁剪重点、可读性和页面渲染排版", "用户验收及overallComplete"],
        "requiredIndependentEvidence": ["本轮独立控件状态清单及缺口/运行限制", "逐条来源语义复核", "实际截图与Word渲染review",
                                        "另行运行visible_scope_audit；图片语义、产品口径与钉钉导入单独核验"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--source-facts", type=Path, required=True)
    parser.add_argument("--docx", type=Path, required=True)
    parser.add_argument("--image-ledger", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = run(args.model, args.source_facts, args.docx, args.image_ledger)
    except Exception as error:
        # Invalid models/Word packages are failed evidence, never a silent pass.
        report = {"schemaVersion": "source-bindings-v1", "generatedAt": now(), "status": "error",
                  "sourceBindingPassed": False, "wordBindingPassed": False, "declaredMappingPassed": False,
                  "overallComplete": False, "completionStatus": "not_assessed_by_this_tool",
                  "errors": [{"area": "input", "code": type(error).__name__, "detail": str(error)}]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    basename = re.sub(r"_\d{6}_\d{4}$", "", args.out.stem)
    out = output_path(args.out.parent, basename, args.out.suffix or ".json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(out),
        "sourceBindingPassed": report["sourceBindingPassed"], "wordBindingPassed": report["wordBindingPassed"],
        "declaredMappingPassed": report["declaredMappingPassed"], "overallComplete": False,
        **report.get("summary", {})}, ensure_ascii=False))
    return 0 if report["status"] == "passed" else 2 if report["status"] == "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
