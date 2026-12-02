#!/usr/bin/env python3
"""Synthetic ownership regressions, including preserved-content wrong hierarchies.

Temporary models and Word files are deterministic test fixtures. They are never
product evidence or visual acceptance. Only the timestamped JSON report remains.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
from zoneinfo import ZoneInfo

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from navigation_structure_audit import run, bookmark_name


def fixture(count=2, mode="navigation", with_shared=True):
    roots, surfaces, chapters, bindings = [], [], [], []
    for index in range(1, count + 1):
        rid, sid, cid, pid = f"N{index}", f"S{index}", f"C{index}", f"P{index}"
        title = f"入口{index}" if mode == "navigation" else f"阶段{index}"
        roots.append({"id": rid, "title": title, "entrySurfaceId": sid, "sourceIds": ["SRC"]})
        surfaces.append({"id": sid, "title": title, "kind": "page", "disposition": "included",
                         "sourceIds": ["SRC"], "navigationOwnerIds": [rid], "parentSurfaceIds": []})
        bindings.append({"surfaceId": sid, "entityId": cid})
        parent_id, child_id, peer_id = f"PARENT{index}", f"CHILD{index}", f"PEER{index}"
        parent = {"id": parent_id, "title": "容器", "modules": [
            {"id": child_id, "title": "子功能", "groups": [{"id": f"G{index}"}]}]}
        page = {"id": pid, "title": "入口内容", "modules": [parent, {"id": peer_id, "title": "并列容器"}]}
        chapters.append({"id": cid, "title": title, "chapterType": "product",
                         "navigationRootId": rid, "pages": [page]})
        for surface_id, entity, ps in ((f"S_PARENT{index}", parent_id, sid),
                                      (f"S_CHILD{index}", child_id, f"S_PARENT{index}")):
            surfaces.append({"id": surface_id, "title": entity, "kind": "region", "disposition": "included",
                             "sourceIds": ["SRC"], "requiresOwnIdentity": True,
                             "navigationOwnerIds": [rid], "parentSurfaceIds": [ps]})
            bindings.append({"surfaceId": surface_id, "entityId": entity})
    if with_shared:
        applies = [f"P{i}" for i in range(1, count + 1)]
        common = {"id": "P_SHARED", "title": "共用办理页", "sharedDefinition": {"appliesTo": applies},
                  "modules": [{"id": "M_SHARED", "title": "共用子功能", "groups": [{"id": "G_SHARED"}]}]}
        chapters.append({"id": "C_SHARED", "title": "共用办理", "chapterType": "shared", "pages": [common]})
        surfaces.append({"id": "S_SHARED", "title": "独立共用界面", "kind": "page", "disposition": "included",
                         "sourceIds": ["SRC"], "requiresOwnIdentity": True,
                         "navigationOwnerIds": [r["id"] for r in roots], "parentSurfaceIds": []})
        bindings.append({"surfaceId": "S_SHARED", "entityId": "M_SHARED"})
        for index in range(1, count + 1):
            chapters[index - 1]["pages"][0]["sharedRefs"] = [
                {"id": f"REF{index}", "targetId": "P_SHARED", "applicability": "从本入口进入并返回当前页面",
                 "sourceIds": ["SRC"]}]
    inventory = {
        "schemaVersion": "independent-coverage-v1",
        "structureBasis": {"mode": mode, "description": "SYNTHETIC 测试归属合同，无产品事实声明", "sourceIds": ["SRC"]},
        "structureReview": {"status": "verified", "reviewer": "synthetic-regression",
                            "method": "确定性测试数据，验证程序分支，不代表真实来源审查"},
        "navigationRoots": roots, "surfaces": surfaces,
    }
    model = {"schemaVersion": "0.3.1", "chapters": chapters, "coverageBindings": {"surfaces": bindings}}
    return inventory, model


def write_word(model, path, wrong_chapter=False, wrong_outline=False, extra_root=False):
    """A minimal native Word fixture for the standalone actual-placement gate."""
    from docx_structure_contract_audit import heading_text, pending_heading
    doc = Document()
    counter = 0

    def paragraph(kind, node, text, style=None, numbered=False):
        nonlocal counter
        p = doc.add_paragraph(style=style)
        start = OxmlElement("w:bookmarkStart")
        start.set(qn("w:id"), str(counter))
        start.set(qn("w:name"), bookmark_name(kind, node["id"]))
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), str(counter))
        counter += 1
        p._p.append(start)
        p.add_run(text)
        p._p.append(end)
        if numbered:
            numbering = OxmlElement("w:numPr")
            level = OxmlElement("w:ilvl")
            level.set(qn("w:val"), "0")
            number = OxmlElement("w:numId")
            number.set(qn("w:val"), "1")
            numbering.extend([level, number])
            p._p.get_or_add_pPr().append(numbering)
        return p

    saved = None
    for chapter in model["chapters"]:
        product = chapter.get("chapterType") == "product"
        heading = paragraph("heading", chapter, heading_text(model, chapter), "Heading 1", product)
        if wrong_outline and chapter["id"] == "C1":
            outline = OxmlElement("w:outlineLvl")
            outline.set(qn("w:val"), "1")
            heading._p.get_or_add_pPr().append(outline)
        for page in chapter.get("pages", []):
            paragraph("heading", page, page["title"], "Heading 2")
            def modules(items):
                nonlocal saved
                for module in items:
                    p = paragraph("module", module, module["title"])
                    if module["id"] == "CHILD1":
                        saved = p
                    modules(module.get("modules", []))
            modules(page.get("modules", []))
    if model.get("pendingQuestions"):
        paragraph("appendix", {"id": "pendingQuestions"}, pending_heading(model), "Heading 1")
    if wrong_chapter and saved is not None:
        doc._element.body.append(saved._p)
    if extra_root:
        doc.add_heading("未绑定的业务大章", level=1)
    doc.save(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    results = []

    with tempfile.TemporaryDirectory(prefix="navigation-fixture-", dir=args.out_dir) as directory:
        directory = Path(directory)
        inventory_path, model_path = directory / "inventory.json", directory / "model.json"

        def trial(name, change=None, expected=None, mode="navigation", roots=2, word_options=None):
            inventory, model = fixture(count=roots, mode=mode)
            if change:
                change(inventory, model)
            inventory_path.write_text(json.dumps(inventory, ensure_ascii=False), encoding="utf-8")
            model["coverageInventory"] = str(inventory_path)
            model["coverageBindings"]["inventorySha256"] = hashlib.sha256(inventory_path.read_bytes()).hexdigest()
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
            docx = None
            if word_options is not None:
                docx = directory / "synthetic.docx"
                write_word(model, docx, **word_options)
            result = run(inventory_path, model_path, docx)
            codes = {entry["code"] for entry in result["errors"]}
            if expected == "needs_verification":
                passed = result["status"] == expected and result["validationPassed"] and not result["structureComplete"]
            elif expected:
                passed = result["status"] == "failed" and expected in codes
            else:
                passed = result["status"] == "passed" and result["validationPassed"]
            results.append({"name": name, "passed": passed, "expectedCode": expected,
                            "actualStatus": result["status"], "actualErrorCodes": sorted(codes)})

        for count in (1, 2, 4):
            trial(f"真实根数由证据决定 {count} 根", roots=count)
        trial("线性流程使用已冻结阶段根", mode="linear", roots=3)
        trial("用户明确专题结构使用已冻结专题根", mode="user_defined", roots=2)
        trial("共用祖先页面覆盖其子模块且每个入口有引用")
        trial("未经结构复核只允许待验证",
              lambda i, m: i["structureReview"].update(status="pending"), expected="needs_verification")
        trial("删除一个根仍保留其他内容时失败",
              lambda i, m: m["chapters"].pop(1), "product_root_order_exact")
        trial("额外大章不能通过已冻结根核验",
              lambda i, m: m["chapters"].insert(0, {"id": "C_EXTRA", "title": "额外流程",
                  "chapterType": "product", "navigationRootId": "EXTRA", "pages": []}), "product_root_order_exact")
        trial("一级根错序失败",
              lambda i, m: m["chapters"].__setitem__(slice(0, 2), list(reversed(m["chapters"][:2]))),
              "product_root_order_exact")
        trial("根改成业务流程名称失败",
              lambda i, m: m["chapters"][0].update(title="全部处理流程"), "chapter_root_title")

        def change_root(inventory, model):
            child = model["chapters"][0]["pages"][0]["modules"].pop(0)
            model["chapters"][1]["pages"][0]["modules"].append(child)
        trial("内容完整但独有模块换到另一入口失败", change_root, "surface_navigation_owner_exact")

        def wrong_parent(inventory, model):
            modules = model["chapters"][0]["pages"][0]["modules"]
            child = modules[0]["modules"].pop()
            modules[1]["modules"] = [child]
        trial("同一根内放到错误容器也失败", wrong_parent, "surface_container_parent_matches")

        def intermediate_container(inventory, model, mapped=False, repair_parent=False):
            parent = model["chapters"][0]["pages"][0]["modules"][0]
            child = parent["modules"].pop()
            parent["modules"] = [{"id": "INTERMEDIATE", "title": "中间容器", "modules": [child]}]
            if mapped:
                inventory["surfaces"].append({"id": "S_INTERMEDIATE", "title": "实际中间界面",
                    "kind": "region", "requiresOwnIdentity": True, "disposition": "included",
                    "sourceIds": ["SRC"], "navigationOwnerIds": ["N1"], "parentSurfaceIds": ["S_PARENT1"]})
                model["coverageBindings"]["surfaces"].append({"surfaceId": "S_INTERMEDIATE", "entityId": "INTERMEDIATE"})
            if repair_parent:
                next(s for s in inventory["surfaces"] if s["id"] == "S_CHILD1")["parentSurfaceIds"] = ["S_INTERMEDIATE"]
        trial("纯排版中间分组不改变实际直属父", intermediate_container)
        trial("仍在声明祖先内但被另一个真实界面隔开时失败",
              lambda i, m: intermediate_container(i, m, mapped=True), "surface_nearest_source_parent_matches")
        trial("有真实中间界面时声明最近父通过",
              lambda i, m: intermediate_container(i, m, mapped=True, repair_parent=True))
        trial("根界面绑定子页而非对应章失败",
              lambda i, m: m["coverageBindings"]["surfaces"][0].update(entityId="P1"),
              "root_surface_bound_to_chapter")
        trial("共用定义缺一个入口引用失败",
              lambda i, m: m["chapters"][1]["pages"][0].update(sharedRefs=[]),
              "shared_surface_reference_at_root")
        trial("引用缺作用范围声明失败",
              lambda i, m: m["chapters"][-1]["pages"][0]["sharedDefinition"].update(appliesTo=["P1"]),
              "shared_ref_applies_to")
        trial("共用规则无定义身份失败",
              lambda i, m: m["chapters"][-1]["pages"][0].pop("sharedDefinition"),
              "shared_rules_have_definition")

        def wrong_target(inventory, model):
            common = model["chapters"][-1]["pages"][0]
            common["modules"].append({"id": "M_UNRELATED", "title": "另一共用功能",
                                       "sharedDefinition": {"appliesTo": ["P2"]}})
            model["chapters"][1]["pages"][0]["sharedRefs"][0]["targetId"] = "M_UNRELATED"
        trial("有引用但目标不包含当前共用功能仍失败", wrong_target, "shared_surface_reference_at_root")

        def parent_in_shared(inventory, model):
            inventory["surfaces"][-1]["parentSurfaceIds"] = ["S1", "S2"]
        trial("共用迁移允许来源父容器处的有效祖先引用", parent_in_shared)

        def misplaced_ref(inventory, model):
            inventory["surfaces"][-1]["parentSurfaceIds"] = ["S_PARENT1"]
        trial("同根存在引用但不在实际父容器范围仍失败", misplaced_ref, "surface_container_parent_matches")

        def multi_host_definition(inventory, model, broad=False, wrong_ref_owner=False):
            shared_surface = next(s for s in inventory["surfaces"] if s["id"] == "S_SHARED")
            shared_surface["parentSurfaceIds"] = ["S_SHARED_HOST", "S_PARENT1"]
            inventory["surfaces"].append({"id": "S_SHARED_HOST", "title": "已证实共用宿主",
                "kind": "page", "requiresOwnIdentity": True, "disposition": "included",
                "sourceIds": ["SRC"], "navigationOwnerIds": ["N1", "N2"], "parentSurfaceIds": []})
            model["coverageBindings"]["surfaces"].append({"surfaceId": "S_SHARED_HOST", "entityId": "P_SHARED"})
            common = model["chapters"][-1]["pages"][0]
            target = common if broad else common["modules"][0]
            owner = model["chapters"][0]["pages"][0]["modules"][0]
            if wrong_ref_owner:
                owner = owner["modules"][0]
            target.setdefault("sharedDefinition", {"appliesTo": []})["appliesTo"].append(owner["id"])
            owner["sharedRefs"] = [{"id": "REF_REUSE", "targetId": target["id"],
                "applicability": "当前宿主打开并关闭同一弹层", "sourceIds": ["SRC"]}]
        trial("同一定义的多个真实宿主由精确引用保留", multi_host_definition)
        trial("引用整个真实宿主页不能冒充其内部弹层的直属父",
              lambda i, m: multi_host_definition(i, m, broad=True), "surface_container_parent_matches")
        trial("复用引用藏在另一个真实子界面内不能归给更远祖先",
              lambda i, m: multi_host_definition(i, m, wrong_ref_owner=True), "surface_container_parent_matches")

        def nested_common(inventory, model, break_link=False):
            common = model['chapters'][-1]['pages'][0]
            downstream = {'id': 'P_DEEP', 'title': '另一共用工作区', 'sharedDefinition': {'appliesTo': ['M_SHARED']},
                          'modules': [{'id': 'M_DEEP', 'title': '共用内容', 'groups': [{'id': 'G_DEEP'}]}]}
            common['modules'][0]['sharedRefs'] = [] if break_link else [{'id':'REF_DEEP','targetId':'P_DEEP','applicability':'从上一级共用界面打开，完成后返回该界面','sourceIds':['SRC']}]
            model['chapters'].append({'id':'C_DEEP','title':'共用资源','chapterType':'shared','pages':[downstream]})
            inventory['surfaces'].append({'id':'S_DEEP','title':'第二层共用页','kind':'page','disposition':'included','sourceIds':['SRC'],
                'requiresOwnIdentity': True, 'navigationOwnerIds':['N1','N2'],'parentSurfaceIds':[]})
            model['coverageBindings']['surfaces'].append({'surfaceId':'S_DEEP','entityId':'M_DEEP'})
        trial('经真实共用页面继续进入另一共用页保持根归属', nested_common)
        trial('断开的共用引用链不能冒充正常入口', lambda i,m: nested_common(i,m,True), 'shared_surface_reference_at_root')

        def same_region(inventory, model):
            inventory["surfaces"].append({"id": "S_LOCAL_REGION", "title": "同一容器内区域",
                "kind": "region", "requiresOwnIdentity": False, "disposition": "included",
                "sourceIds": ["SRC"], "navigationOwnerIds": ["N1"], "parentSurfaceIds": ["S_PARENT1"]})
            model["coverageBindings"]["surfaces"].append({"surfaceId": "S_LOCAL_REGION", "entityId": "PARENT1"})
        trial("无独立身份的region允许同entity", same_region)
        def separate_identity(inventory, model):
            same_region(inventory, model)
            inventory["surfaces"][-1]["requiresOwnIdentity"] = True
        trial("具名独立容器不能与父容器同entity", separate_identity, "surface_container_parent_matches")
        trial("未声明根依据不能默认为导航",
              lambda i, m: i.pop("structureBasis"), "structure_basis_mode")
        trial("实际Word与正确根及归属一致", word_options={})
        trial("声明的待确认附录不计为额外产品根",
              lambda i, m: m.update(pendingQuestions=[{"id": "R1", "question": "待确认样例"}]),
              word_options={})
        trial("模型正确但实际Word模块移到其他章失败",
              expected="word_entity_chapter_ownership", word_options={"wrong_chapter": True})
        trial("Word实际一级标题降级失败",
              expected="word_product_root_outline", word_options={"wrong_outline": True})
        trial("Word额外一级标题失败",
              expected="word_unbound_root_heading", word_options={"extra_root": True})

        inventory, model = fixture()
        model["schemaVersion"] = "0.2.9"
        model_path.write_text(json.dumps(model), encoding="utf-8")
        legacy = run(inventory_path, model_path)
        results.append({"name": "旧模型明确报告not_required", "passed":
            legacy["status"] == "not_required" and legacy["required"] is False and not legacy["structureComplete"]})

    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%y%m%d_%H%M")
    destination = args.out_dir / f"导航归属门槛回归_{stamp}.json"
    report = {"status": "passed" if all(case["passed"] for case in results) else "failed",
              "cases": len(results), "results": results,
              "limits": ["合成结构测试验证门槛，不表示实际网页取证、图像语义或Word分页验收。"]}
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(destination), "status": report["status"], "cases": len(results),
                      "failed": [case for case in results if not case["passed"]]}, ensure_ascii=False))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
