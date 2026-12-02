#!/usr/bin/env python3
"""Build a reusable three-column PRD Word file, then audit the actual DOCX.

Usage: build_prd_docx.py --model model.json --reference-docx approved.docx
                         --output-dir output [--basename PRD]
No paths, product rules, screenshot IDs or module exceptions are hard-coded.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor
from lxml import etree as ET
from PIL import Image

from docx_structure_contract_audit import (
    validate_window_capture,
    NS, W, audit, bookmark_name, composition_text, figure_map, load_model, validate_model,
    now, output_path, resolve_path, safe_output, stamp, title,
    owners, walk_modules, direct_children, has_composition, composition_label, composition_sections, composition_anchor, shared_definition_text, coverage_text, coverage_identity, owner_label_text,
    product_overview, chapter_for, heading_text, pending_heading, pending_question_text, pending_module_text, PENDING_INTRO, crop_geometry,
)

WIDTHS = (5.366, 20.099, 12.735)
FONT = "Microsoft YaHei"
MAX_KEPT_ROW_HEIGHT_CM = 24.5


def element(name: str, attrs=None):
    result = OxmlElement(name)
    for key, value in (attrs or {}).items():
        result.set(qn(key) if ":" in key else key, str(value))
    return result


def format_paragraph(p, size=10, bold=False):
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.18
    p.paragraph_format.widow_control = True
    for run in p.runs:
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = RGBColor(0, 0, 0)
        fonts = run._r.get_or_add_rPr()
        for prior in fonts.findall(qn("w:rFonts")):
            fonts.remove(prior)
        fonts.insert(0, element("w:rFonts", {"w:ascii": FONT, "w:hAnsi": FONT,
                                                "w:eastAsia": FONT, "w:cs": FONT}))


def set_number(p, num_id: int, level: int):
    ppr = p._p.get_or_add_pPr()
    for previous in ppr.findall(qn("w:numPr")):
        ppr.remove(previous)
    number = element("w:numPr")
    number.append(element("w:ilvl", {"w:val": level}))
    number.append(element("w:numId", {"w:val": num_id}))
    ppr.append(number)


def image_dimensions(figure: dict, base: Path, overview: bool, total=1, columns=1):
    source = resolve_path(figure["path"], base)
    if not source.is_file():
        raise ValueError(f"图片不存在：{source}")
    with Image.open(source) as im:
        pixel_width, pixel_height = im.size
    viewport_width, viewport_height, _ = crop_geometry(figure, pixel_width, pixel_height)
    max_width = float(figure.get("overviewMaxWidthCm", figure.get("maxWidthCm", 9.1)) if overview else figure.get("maxWidthCm", 9.1))
    max_height = float(figure.get("overviewMaxHeightCm", min(8.5, figure.get("maxHeightCm", 8.5))) if overview else figure.get("maxHeightCm", 10.5))
    max_width = min(max_width, WIDTHS[1] - .7)
    min_raster_dpi = float(figure.get("minRasterDpi", 96))
    if max_width <= 0 or max_height <= 0 or min_raster_dpi <= 0:
        raise ValueError(f"图片尺寸限制必须正数：{figure['figureId']}")
    # A tiny crop must not grow into a blurred full-width picture. This caps
    # physical display size without resampling or inventing screenshot pixels.
    max_width = min(max_width, viewport_width * 2.54 / min_raster_dpi)
    max_height = min(max_height, viewport_height * 2.54 / min_raster_dpi)
    width = min(max_width, max_height * viewport_width / viewport_height)
    height = width * viewport_height / viewport_width
    return source, width, height, pixel_width, pixel_height


def import_numbering(doc, reference: Path, max_level: int, heading_levels=2):
    with ZipFile(reference) as archive:
        original_xml = archive.read("word/numbering.xml")
    original = ET.fromstring(original_xml)
    root = doc.part.numbering_part.element
    for child in list(root):
        root.remove(child)
    for child in original:
        root.append(deepcopy(child))
    abstracts = {e.get(qn("w:abstractNumId")): e for e in root.findall(qn("w:abstractNum"))}
    candidates = []
    for num in root.findall(qn("w:num")):
        abstract_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        abstract = abstracts[abstract_id]
        levels = {int(l.get(qn("w:ilvl"))): l.find(qn("w:numFmt")).get(qn("w:val")) for l in abstract.findall(qn("w:lvl"))}
        if all(levels.get(level) == "bullet" for level in range(max_level + 1)):
            candidates.append((int(num.get(qn("w:numId"))), abstract_id))
    if not candidates:
        raise ValueError(f"认可参考Word无可原样使用的0–{max_level}级原生bullet；应精炼语义或另行确认参考样式，不能扁平化")
    bullet_id, bullet_abstract = min(candidates)
    abstract_id = max([-1] + [int(k) for k in abstracts]) + 1
    num_id = max([0] + [int(e.get(qn("w:numId"))) for e in root.findall(qn("w:num"))]) + 1
    heading = element("w:abstractNum", {"w:abstractNumId": abstract_id})
    heading.append(element("w:multiLevelType", {"w:val": "multilevel"}))
    for level in range(heading_levels):
        size = 28 if level == 0 else 24
        lvl = element("w:lvl", {"w:ilvl": level})
        lvl.append(element("w:start", {"w:val": 1}))
        lvl.append(element("w:numFmt", {"w:val": "decimal"}))
        if level:
            lvl.append(element("w:lvlRestart", {"w:val": level}))
        lvl.append(element("w:lvlText", {"w:val": ".".join("%"+str(n+1) for n in range(level+1))}))
        lvl.append(element("w:lvlJc", {"w:val": "left"}))
        ppr = element("w:pPr")
        ppr.append(element("w:ind", {"w:left": 0, "w:hanging": 0}))
        lvl.append(ppr)
        rpr = element("w:rPr")
        rpr.append(element("w:rFonts", {"w:ascii": FONT, "w:hAnsi": FONT, "w:eastAsia": FONT}))
        rpr.append(element("w:sz", {"w:val": size}))
        rpr.append(element("w:b"))
        lvl.append(rpr)
        heading.append(lvl)
    # Abstract definitions precede concrete nums in the OOXML numbering sequence.
    first_num = next((i for i, e in enumerate(root) if e.tag == qn("w:num")), len(root))
    root.insert(first_num, heading)
    concrete = element("w:num", {"w:numId": num_id})
    concrete.append(element("w:abstractNumId", {"w:val": abstract_id}))
    root.append(concrete)
    return bullet_id, num_id, {"referenceDocx": str(reference),
        "referenceNumberingXmlSha256": hashlib.sha256(original_xml).hexdigest(),
        "bulletNumId": bullet_id, "bulletAbstractNumId": bullet_abstract,
        "headingNumId": num_id, "headingAbstractNumId": abstract_id,
        "preservedOriginalDefinitions": len(original)}


class Builder:
    def __init__(self, model, model_path: Path, reference: Path):
        self.model = model
        # All Builder output is an unaccepted candidate. Full product authoring
        # must also satisfy the same preflight as the CLI, even via direct import.
        if model.get("deliveryScope", {}).get("artifactType") in ("full_prd", "scoped_prd"):
            validate_model(model)
            if not model.get("freshRun"):
                raise ValueError("完整稿缺freshRun，直接Builder不能绕过调用前核对")
            from requirements_contract import audit as requirements_audit
            run = json.loads(resolve_path(model["freshRun"], model_path.resolve().parent).read_text())
            issues = requirements_audit(run, model_path.resolve().parent, "start")
            if run.get("requirements", {}).get("start", {}).get("taskPhase") not in ("prd_authoring", "prd_revision"):
                issues.append({"code": "current_phase_does_not_authorize_prd_build"})
            if issues: raise ValueError("调用前要求核对失败：" + json.dumps(issues, ensure_ascii=False))
        if model.get("layout", {}).get("finiteLogicalRows"):
            raise ValueError("finiteLogicalRows已停用：一个模块必须保留一个真实表格行，图片与规则各在同一单元格")
        self.outline_levels = 2
        if model.get("schemaVersion") in ("0.3.11", "0.3.12"):
            from outline_structure import index
            self.outline_levels = max(len(numbers) for numbers, _ in index(model)[0].values())
            if self.outline_levels > 9:
                raise ValueError("独立章节超过 Word 的九级大纲上限")
        self.base = model_path.resolve().parent
        self.doc = Document(reference)
        self.doc.core_properties.content_status = "PRD_INTERNAL_REVIEW"
        # Rewrite only the main content slot, retaining the approved package's
        # numbering, style identities, theme and section authority.
        for child in list(self.doc._element.body):
            if child.tag != qn("w:sectPr"):
                self.doc._element.body.remove(child)
        # Removed body pictures must not survive as unused embedded payloads.
        # Header/footer relationships and other package parts remain untouched.
        for rid, rel in list(self.doc.part.rels.items()):
            if rel.reltype == RT.IMAGE:
                self.doc.part.drop_rel(rid)
        self.figures = figure_map(model)
        for figure in self.figures.values():
            validate_window_capture(figure, self.base)
        self.placements = []
        self.anchors = []
        self.row_layout = []
        self.bookmark_id = 0
        self.long_module_policy = model.get("layout", {}).get("longModuleNewPage", False)
        max_level = max([1] + [item["level"] for owner in owners(model) for group in owner.get("groups", []) for item in group["items"]])
        self.bullet_id, self.heading_id, self.numbering_info = import_numbering(self.doc, reference, max_level, self.outline_levels)
        self.configure()
        # Validate layout before a Word artifact is written. Actual pagination still needs rendering.
        for owner in owners(model):
            overview = "pages" in owner or "_productChildren" in owner or any(owner is p for c in model["chapters"] for p in c["pages"])
            estimated = self.estimate_row_height(owner, overview)
            if owner.get("keepTogether") and estimated > MAX_KEPT_ROW_HEIGHT_CM:
                raise ValueError(f"{owner['id']}整行预估高{estimated:.1f}cm，超出单页可用范围；请先精炼重复说明、安排有限图组或允许同一模块续页；不要为排版把字段改造成独立模块")
        if model.get("confirmationLink"):
            target = resolve_path(model["confirmationLink"]["path"], self.base)
            if not target.is_file():
                raise ValueError(f"确认页不存在：{target}")

    def configure(self):
        section = self.doc.sections[0]
        section.page_width = Cm(42)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(1.27)
        section.bottom_margin = Cm(1.27)
        section.left_margin = Cm(1.9)
        section.right_margin = Cm(1.9)
        section.header_distance = Cm(1.27)
        section.footer_distance = Cm(1.27)
        headings = [f"Heading {level+1}" for level in range(self.outline_levels)]
        for name in ("Normal", "Title", *headings, "Caption"):
            style = self.doc.styles[name]
            style.font.name = FONT
            style.font.size = Pt(10)
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.element.get_or_add_rPr().append(element("w:rFonts", {"w:ascii": FONT, "w:hAnsi": FONT, "w:eastAsia": FONT, "w:cs": FONT}))
            style.paragraph_format.line_spacing = 1.18
            style.paragraph_format.space_after = Pt(4)
            for border in list(style.element.xpath("./w:pPr/w:pBdr")):
                border.getparent().remove(border)
        self.doc.styles["Title"].font.size = Pt(22)
        self.doc.styles["Title"].font.bold = True
        for index, name in enumerate(headings):
            size = 14 if index == 0 else 12
            style = self.doc.styles[name]
            style.font.size = Pt(size)
            style.font.bold = True
            style.paragraph_format.space_before = Pt(9)
        for name, parent, level in (("PRD Appendix Heading", "Heading 1", 0), ("PRD Appendix Subheading", "Heading 2", 1)):
            if name not in self.doc.styles:
                self.doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            style = self.doc.styles[name]
            style.base_style = self.doc.styles["Normal"]
            style.font.size = Pt(14 if level == 0 else 12)
            style.font.bold = True
            ppr = style.element.get_or_add_pPr()
            for number in list(ppr.findall(qn("w:numPr"))):
                ppr.remove(number)
            ppr.append(element("w:outlineLvl", {"w:val": level}))
        self.doc.core_properties.title = self.model["title"]
        self.doc.core_properties.author = ""
        self.doc.core_properties.subject = self.model.get("subject", "功能需求与交互规则")

    def mark(self, p, kind, identifier, node=None, **metadata):
        self.bookmark_id += 1
        name = bookmark_name(kind, identifier)
        start = element("w:bookmarkStart", {"w:id": self.bookmark_id, "w:name": name})
        end = element("w:bookmarkEnd", {"w:id": self.bookmark_id})
        # pPr must stay the first child of the paragraph.
        ppr = p._p.find(qn("w:pPr"))
        p._p.insert(1 if ppr is not None else 0, start)
        p._p.append(end)
        node = node or {}
        self.anchors.append({"bookmark": name, "kind": kind, "id": identifier,
            "scopeIds": list(node.get("scopeIds", [])), "sourceIds": list(node.get("sourceIds", [])),
            "text": p.text, **metadata})

    def mark_run(self, p, run, kind, identifier, node, **metadata):
        self.bookmark_id += 1
        name = bookmark_name(kind, identifier)
        start = element("w:bookmarkStart", {"w:id": self.bookmark_id, "w:name": name})
        end = element("w:bookmarkEnd", {"w:id": self.bookmark_id})
        index = list(p._p).index(run._r)
        p._p.insert(index, start)
        p._p.insert(index + 2, end)
        self.anchors.append({"bookmark": name, "kind": kind, "id": identifier,
            "scopeIds": list(node.get("scopeIds", [])), "sourceIds": list(node.get("sourceIds", [])),
            "text": run.text, **metadata})

    def paragraph(self, cell, text, bold=False, level=None, keep=False):
        p = cell.add_paragraph(text)
        format_paragraph(p, bold=bold)
        p.paragraph_format.keep_with_next = keep
        if level is not None:
            set_number(p, self.bullet_id, level)
        return p

    def rule_paragraph(self, cell, item, keep=False):
        """Render existing semantic list levels within one cell, with optional label emphasis."""
        if "label" not in item:
            p = self.paragraph(cell, item["text"], level=item["level"], keep=keep)
            p.paragraph_format.keep_together = True
            return p
        p = self.paragraph(cell, "", level=item["level"], keep=keep)
        label = item["label"]
        prefix = p.add_run(label)
        p.add_run(item["text"][len(label):])
        format_paragraph(p)
        prefix.bold = True
        p.paragraph_format.keep_together = True
        return p

    def heading(self, node, level):
        chapter = chapter_for(self.model, node)
        shared = chapter is not None and chapter.get("chapterType") == "shared"
        style = ("PRD Appendix Heading" if level == 0 else "PRD Appendix Subheading") if shared else f"Heading {level + 1}"
        p = self.doc.add_paragraph(heading_text(self.model, node), style=style)
        if not shared:
            set_number(p, self.heading_id, level)
        if self.model.get("schemaVersion") in ("0.3.11","0.3.12"):
            ppr=p._p.get_or_add_pPr()
            ppr.append(element("w:outlineLvl", {"w:val": level}))
        format_paragraph(p, 14 if level == 0 else 12, True)
        p.paragraph_format.space_before = Pt(9)
        p.paragraph_format.page_break_before = bool(node.get("breakBefore", False))
        p.paragraph_format.keep_with_next = True
        self.mark(p, "heading", node["id"], node, level=level)

    def table(self):
        table = self.doc.add_table(rows=1, cols=3)
        table.autofit = False
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for column, width in zip(table.columns, WIDTHS):
            column.width = Cm(width)
        properties = table._tbl.tblPr
        properties.append(element("w:tblLayout", {"w:type": "fixed"}))
        width = properties.find(qn("w:tblW"))
        width.set(qn("w:w"), str(round(sum(WIDTHS) / 2.54 * 1440)))
        width.set(qn("w:type"), "dxa")
        borders = element("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            borders.append(element("w:" + side, {"w:val": "single", "w:sz": 4, "w:color": "909090"}))
        properties.append(borders)
        for cell, width, label in zip(table.rows[0].cells, WIDTHS, ("模块", "示意图", "需求详情")):
            cell.width = Cm(width)
            cell._tc.get_or_add_tcPr().append(element("w:shd", {"w:fill": "D9D9D9"}))
            p = cell.paragraphs[0]
            p.text = label
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            format_paragraph(p, 12, True)
            # Continue the heading/header chain into the first content row.
            # This does not lock any long content row.
            p.paragraph_format.keep_with_next = True
        table.rows[0]._tr.get_or_add_trPr().append(element("w:tblHeader"))
        return table

    def image_gap_reserve_cm(self):
        # imageGapCm is a conservative width reserve, not a physical spacer.
        # The gallery uses two 8.5pt spaces; positive reserves cannot undercut
        # 0.3cm. A zero reserve means no spacer is emitted at all.
        gap = float(self.model.get("layout", {}).get("imageGapCm", .3))
        if gap < 0:
            raise ValueError("imageGapCm不能为负数")
        return max(.3, gap) if gap else 0.0

    def figure_groups(self, owner, overview):
        groups, current, width = [], [], 0.0
        gap = self.image_gap_reserve_cm()
        if "figureGroups" in owner:
            for ids in owner["figureGroups"]:
                group = [(fid, image_dimensions(self.figures[fid], self.base, overview)) for fid in ids]
                group_width = sum(d[1] for _, d in group) + gap * max(0, len(group) - 1)
                if group_width > WIDTHS[1] - .7:
                    raise ValueError(f"{owner['id']}的图组{ids}总宽{group_width:.2f}cm超出图片栏")
                groups.append(group)
            return groups
        for fid in owner.get("figures", []):
            dimensions = image_dimensions(self.figures[fid], self.base, overview)
            if current and width + gap + dimensions[1] > WIDTHS[1] - .7:
                groups.append(current); current, width = [], 0.0
            if current:
                width += gap
            current.append((fid, dimensions)); width += dimensions[1]
        if current:
            groups.append(current)
        return groups

    def estimate_row_height(self, node, overview=False):
        image_height = 0
        for group in self.figure_groups(node, overview):
            captions = sum(len(self.figures[fid]["caption"]) + len(fid) + 5 for fid, _ in group)
            group_ids = {fid for fid, _ in group}
            locator_lines = sum(max(1, math.ceil(len(coverage_text(self.model, node, entry)) / 62))
                                for entry in node.get("overviewCoverage", []) if entry["figureId"] in group_ids)
            image_height += max(d[2] for _, d in group) + (max(1, math.ceil(captions / 90)) + locator_lines) * .4 + .3
        text_lines = max(1, math.ceil(len(node["summary"]) / 31))
        if "sharedDefinition" in node:
            text_lines += max(1, math.ceil(len(shared_definition_text(self.model, node)) / 31))
        if has_composition(self.model, node):
            text_lines += 2 + sum(max(1, math.ceil(len(composition_text(c, self.model, node.get("compositionMode"))) / 27)) for c in direct_children(node))
        for group in node.get("groups", []):
            text_lines += 1 + math.ceil(len(group["title"]) / 27)
            for item in group["items"]:
                text_lines += max(1, math.ceil(len(item["text"]) / max(12, 29 - item["level"] * 3)))
        spacing = node.get("figureSpacingBeforeCm", {})
        if not isinstance(spacing, dict) or any(type(v) not in (int, float) or not 0 <= v <= 3 for v in spacing.values()):
            raise ValueError("图组段前留白必须为 0—3 cm 的有界映射")
        starts = {group[0][0] for group in self.figure_groups(node, overview)}
        if set(spacing) - starts:
            raise ValueError("图组段前留白必须绑定当前拥有者的图组首图")
        image_height += sum(spacing.values())
        return max(image_height, text_lines * .47 + .4, 1.5)

    def gallery(self, cell, owner, overview):
        gap_reserve = self.image_gap_reserve_cm()
        for group in self.figure_groups(owner, overview):
            p = cell.add_paragraph()
            spacing = owner.get("figureSpacingBeforeCm", {}).get(group[0][0], 0)
            if not isinstance(spacing, (int, float)) or not 0 <= spacing <= 3:
                raise ValueError("局部图组段前留白须为 0—3 cm，且须经实际渲染验证")
            p.paragraph_format.space_before = Cm(spacing)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = False
            p.paragraph_format.keep_together = True
            p.paragraph_format.space_after = Pt(6)
            group_placements = []
            for index, (fid, dimensions) in enumerate(group):
                figure = self.figures[fid]
                source, width, height, pw, ph = dimensions
                raw = resolve_path(figure.get("rawPath", figure["path"]), self.base)
                if not raw.is_file():
                    raise ValueError(f"原始图片不存在：{raw}")
                if index and gap_reserve:
                    p.add_run("  ")
                image_run = p.add_run()
                picture = image_run.add_picture(str(source), width=Cm(width), height=Cm(height))
                # Missing inline distances acquire renderer-specific padding;
                # keep image geometry explicit instead of silently wrapping a group.
                for side in ("distT", "distB", "distL", "distR"):
                    picture._inline.set(side, "0")
                _, _, crop_attrs = crop_geometry(figure, pw, ph)
                if crop_attrs is not None:
                    if hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(raw.read_bytes()).digest():
                        raise ValueError("原生裁剪须使用完整原始图片：" + fid)
                    fill = picture._inline.graphic.graphicData.pic.blipFill
                    for prior in fill.findall(qn("a:srcRect")):
                        fill.remove(prior)
                    fill.insert(1, element("a:srcRect", crop_attrs))
                rid = picture._inline.graphic.graphicData.pic.blipFill.blip.embed
                image_part = self.doc.part.related_parts[rid]
                instance_id = f"{owner['id']}__{fid}"
                self.mark_run(p, image_run, "img", instance_id, figure, ownerId=owner["id"], figureId=fid)
                caption = f"图 {fid} {figure['caption']}"
                group_placements.append((fid, figure, instance_id, caption))
                self.placements.append({"instanceId": instance_id, "figureId": fid,
                    "ownerId": owner["id"], "kind": "overview" if overview else "module",
                    "captureId": figure.get("captureId"), "scopeIds": figure["scopeIds"],
                    "sourceIds": figure.get("sourceIds", []), "sourcePath": str(source), "rawPath": str(raw),
                    "sourceSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                    "rawSha256": hashlib.sha256(raw.read_bytes()).hexdigest(), "rect": figure.get("rect"), "cropPx": figure.get("cropPx"),
                    "sourcePixels": {"width": pw, "height": ph}, "captionText": caption,
                    "relationshipId": rid, "mediaPart": str(image_part.partname).lstrip("/"),
                    "mediaSha256": hashlib.sha256(image_part.blob).hexdigest(),
                    "widthEmu": int(Cm(width)), "heightEmu": int(Cm(height)),
                    "imageBookmark": bookmark_name("img", instance_id),
                    "captionBookmark": bookmark_name("fig", instance_id)})
            p.add_run("\n")
            for index, (fid, figure, instance_id, caption) in enumerate(group_placements):
                if index:
                    p.add_run("  ｜  ")
                caption_run = p.add_run(caption)
                self.mark_run(p, caption_run, "fig", instance_id, figure, ownerId=owner["id"], figureId=fid)
            group_ids = {fid for fid, _ in group}
            for index, entry in enumerate(owner.get("overviewCoverage", [])):
                if entry["figureId"] not in group_ids:
                    continue
                p.add_run("\n")
                locator_run = p.add_run(coverage_text(self.model, owner, entry))
                self.mark_run(p, locator_run, "map", coverage_identity(owner, index), owner,
                              ownerId=owner["id"], figureId=entry["figureId"])
            format_paragraph(p, 8.5)
            p.paragraph_format.space_before = Cm(spacing)
            p.paragraph_format.keep_together = True
            p.paragraph_format.keep_with_next = False
            # One ordinary paragraph is the finite local image group. Paragraph
            # breaks between pictures/captions/locators split in real long tables.

    def composition(self, right, owner):
        if not has_composition(self.model, owner):
            return
        for index, group in enumerate(composition_sections(self.model, owner)):
            p = self.paragraph(right, group["text"], True, 0, True)
            kind, identity = composition_anchor(owner, group, index)
            self.mark(p, kind, identity, owner, level=0)
            for child in group["children"]:
                p = self.paragraph(right, composition_text(child, self.model, owner.get("compositionMode")), level=1)
                self.mark(p, "child", f"{owner['id']}__{child['id']}", child, parentId=owner["id"], level=1)

    def row(self, table, node, overview=False):
        row = table.add_row()
        estimated = self.estimate_row_height(node, overview)
        # Default long rows remain splittable. Explicit finite rows may stay together
        # after the preflight height check, followed by rendered pagination review.
        if node.get("keepTogether"):
            row._tr.get_or_add_trPr().append(element("w:cantSplit"))
        for cell, width in zip(row.cells, WIDTHS):
            cell.width = Cm(width)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            margins = element("w:tcMar")
            for side in ("top", "left", "bottom", "right"):
                margins.append(element("w:" + side, {"w:w": 100, "w:type": "dxa"}))
            cell._tc.get_or_add_tcPr().append(margins)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            cell.paragraphs[0].paragraph_format.line_spacing = Pt(1)
        left, images, right = row.cells
        label = ("章节总览" if "pages" in node else "页面总览") if overview else title(node)
        p = self.paragraph(left, owner_label_text(self.model, node, overview), True)
        self.mark(p, "ov" if overview else "module", node["id"], node)
        if node.get("bodyMode") != "rules_only":
            p = self.paragraph(right, node["summary"].strip(), keep=True)
            self.mark(p, "summary", node["id"], node)
        if "sharedDefinition" in node:
            p = self.paragraph(right, shared_definition_text(self.model, node), keep=True)
            self.mark(p, "shareddef", node["id"], node)
        self.composition(right, node)
        for group in node.get("groups", []):
            if node.get("bodyMode") != "rules_only":
                p = self.paragraph(right, group["title"], True, 0, True)
                self.mark(p, "rule", group["id"], group, parentId=node["id"], level=0)
            for index, item in enumerate(group["items"]):
                keep = index + 1 < len(group["items"]) and group["items"][index + 1]["level"] > item["level"]
                p = self.rule_paragraph(right, item, keep=keep)
                self.mark(p, "rule", item["itemId"], item, parentId=item["parentId"], level=item["level"])
        if (not has_composition(self.model, node) or node.get("compositionScope") == "interface_only") and node.get("sharedRefs"):
            p = self.paragraph(right, "共用规则引用", True, 0, True)
            self.mark(p, "sharedrefsintro", node["id"], node, level=0)
            for reference in node["sharedRefs"]:
                p = self.paragraph(right, composition_text(reference, self.model, node.get("compositionMode")), level=1)
                self.mark(p, "child", f"{node['id']}__{reference['id']}", reference, parentId=node["id"], level=1)
        self.gallery(images, node, overview)
        for cell in row.cells:
            first = cell.paragraphs[0]
            if not first.text and len(cell.paragraphs) > 1:
                first._p.getparent().remove(first._p)
        self.row_layout.append({"id": node["id"], "kind": "overview" if overview else "module",
            "estimatedHeightCm": round(estimated, 2), "parentRowCantSplit": bool(node.get("keepTogether", False))})

    def module_rows(self, table, module, descend=True):
        # Only genuine module owners become rows. Inline regions/fields belong
        # in groups.items with native level/parentId, not this module tree.
        # Explicit presentation escape hatch, enabled only after real render QA.
        # Keep the default flow and old height-policy behavior unchanged.
        if self.model.get("schemaVersion") in ("0.3.11","0.3.12") and module.get("outlineSection"):
            from outline_structure import section_level
            self.heading(module, section_level(self.model,module))
            table=self.table()
        explicit_break = module.get("breakBefore") is True
        start_new_table = explicit_break or (self.estimate_row_height(module) > 23.5 and self.long_module_policy)
        if start_new_table and not module.get("outlineSection"):
            p = self.doc.add_paragraph()
            p.paragraph_format.page_break_before = True
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = Pt(1)
            p.paragraph_format.keep_with_next = True
            table = self.table()
        self.row(table, module)
        self.row_layout[-1]["explicitPageBreakBefore"] = explicit_break
        self.row_layout[-1]["newTableBefore"] = bool(start_new_table)
        if descend:
            for child in module.get("modules", []):
                table = self.module_rows(table, child)
        return table

    def section_rows(self, table, owner):
        from outline_structure import rendered_children
        modules, sections = rendered_children(owner)
        for module, _ in modules:
            table = self.module_rows(table,module,descend=False)
        for section, _ in sections:
            table = self.module_rows(table,section,descend=False)
            table = self.section_rows(table,section)
        return table

    def pending_questions(self):
        questions = self.model.get("pendingQuestions", [])
        if not questions:
            return
        lines = 5 + sum(2 + math.ceil(len(pending_question_text(q)) / 85) +
                        math.ceil(len(pending_module_text(self.model, q)) / 85) for q in questions)
        if lines * .5 > MAX_KEPT_ROW_HEIGHT_CM:
            raise ValueError("待确认问题超出一页可读范围，请缩短同页问题描述并将证据留在对应模块")
        p = self.doc.add_paragraph(pending_heading(self.model), style="PRD Appendix Heading")
        format_paragraph(p, 14, True)
        p.paragraph_format.page_break_before = True
        p.paragraph_format.keep_with_next = True
        self.mark(p, "appendix", "pendingQuestions", self.model)
        p = self.doc.add_paragraph(PENDING_INTRO)
        format_paragraph(p)
        p.paragraph_format.keep_with_next = True
        self.mark(p, "pendingintro", "pendingQuestions", self.model)
        for question in questions:
            p = self.doc.add_paragraph(pending_question_text(question))
            format_paragraph(p, bold=True)
            p.paragraph_format.keep_with_next = True
            self.mark(p, "question", question["id"], self.model)
            p = self.doc.add_paragraph(pending_module_text(self.model, question))
            format_paragraph(p)
            p.paragraph_format.keep_with_next = True
            self.mark(p, "questionmodules", question["id"], self.model)
        if self.model.get("confirmationLink"):
            link = self.model["confirmationLink"]
            p = self.doc.add_paragraph()
            target = resolve_path(link["path"], self.base).as_uri()
            rid = self.doc.part.relate_to(target, RT.HYPERLINK, is_external=True)
            hyperlink = element("w:hyperlink", {"r:id": rid})
            run = element("w:r")
            run.append(element("w:rPr"))
            run.find(qn("w:rPr")).append(element("w:color", {"w:val": "0563C1"}))
            run.find(qn("w:rPr")).append(element("w:u", {"w:val": "single"}))
            text = element("w:t"); text.text = link["label"]; run.append(text)
            hyperlink.append(run); p._p.append(hyperlink)
            format_paragraph(p)
            self.mark(p, "confirmation", "confirmationLink", self.model)
        p.paragraph_format.keep_with_next = False

    def build(self):
        p = self.doc.add_paragraph(self.model["title"], style="Title")
        p.paragraph_format.keep_with_next = True
        self.mark(p, "doc", "document", self.model)
        overview = product_overview(self.model)
        interface = self.model.get("interfaceOverview")
        if overview is not None:
            table = self.table()
            if interface is not None:
                self.row(table, interface, True)
            self.row(table, overview, True)
        for chapter in self.model["chapters"]:
            self.heading(chapter, 0)
            table = self.table()
            self.row(table, chapter, True)
            for page in chapter["pages"]:
                self.heading(page, 1)
                table = self.table()
                self.row(table, page, True)
                if self.model.get("schemaVersion") in ("0.3.11","0.3.12"):
                    self.section_rows(table,page)
                else:
                    for module in page.get("modules", []):
                        table = self.module_rows(table, module)
        self.pending_questions()
        from docx_logical_rows import canonicalize
        canonicalize(self.doc._element)
        return self.doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--reference-docx", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--basename", default="PRD正文")
    args = parser.parse_args(argv)
    try:
        model = load_model(args.model)
        navigation_report = None
        if model.get("schemaVersion") in ("0.3.1", "0.3.2", "0.3.3", "0.3.4", "0.3.5", "0.3.6", "0.3.7", "0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from navigation_structure_audit import run as navigation_audit
            inventory = resolve_path(model["coverageInventory"], args.model.resolve().parent)
            navigation_report = navigation_audit(inventory, args.model)
            if navigation_report.get("errors"):
                raise ValueError("导航结构审核未通过：" + json.dumps(navigation_report["errors"], ensure_ascii=False))
        editorial_report = None
        if model.get("schemaVersion") in ("0.3.2", "0.3.3", "0.3.4", "0.3.5", "0.3.6", "0.3.7", "0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from presentation_editorial_audit import run as editorial_audit
            editorial_report = editorial_audit(inventory, args.model)
            if editorial_report.get("errors"):
                raise ValueError("呈现层级与正文写作审核未通过：" + json.dumps(editorial_report["errors"], ensure_ascii=False))
        from fresh_authoring_audit import audit as audit_fresh
        if model.get("coverageInventory"):
            inventory_file = resolve_path(model["coverageInventory"], args.model.resolve().parent)
            independent_input = json.loads(inventory_file.read_text())
            fresh_errors = audit_fresh(independent_input, model)
            if fresh_errors:
                raise ValueError("从头重写结构审核未通过：" + json.dumps(fresh_errors, ensure_ascii=False))
        else:
            independent_input = {}
        fresh_run = None
        if independent_input.get("authoringMode") == "fresh":
            from fresh_run_audit import audit as audit_fresh_run
            if not model.get("freshRun"):
                raise ValueError("从头重写缺少本轮 freshRun 清单，不能只重排已有正文")
            fresh_run_path = resolve_path(model["freshRun"], args.model.resolve().parent)
            fresh_run = json.loads(fresh_run_path.read_text())
            run_errors = audit_fresh_run(fresh_run, model)
            if run_errors:
                raise ValueError("本轮作者输入及后续动作未闭环：" + json.dumps(run_errors, ensure_ascii=False))
        reference = args.reference_docx or (resolve_path(model["referenceDocx"], args.model.resolve().parent) if model.get("referenceDocx") else None)
        if reference is None or not reference.is_file():
            raise ValueError("必须提供存在的 --reference-docx 或 model.referenceDocx；不得凭空重建认可列表样式")
        safe_output(args.output_dir / f"{args.basename}.docx")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        builder = Builder(model, args.model, reference.resolve())
        doc = builder.build()
        # Reserve paths only after content construction, using actual completion time.
        timestamp = stamp()
        out = output_path(args.output_dir, args.basename, ".docx", timestamp)
        doc.save(out)
        # A large save can cross a minute; make the final name reflect completion.
        if stamp() != timestamp:
            timestamp = stamp()
            final = output_path(args.output_dir, args.basename, ".docx", timestamp)
            out.rename(final)
            out = final
        version_match = re.search(r"(?:^|_)(v[0-9]+(?:\.[0-9]+)*)(?:_|$)", args.basename)
        report_version = version_match.group(1) if version_match else "v1"
        ledger_path = output_path(args.output_dir, "图文实际索引_" + report_version, ".json", timestamp)
        ledger = {"schemaVersion": model.get("schemaVersion", "0.2.8"), "generatedAt": now(), "docx": str(out),
            "model": str(args.model.resolve()), "placements": builder.placements,
            "wordAnchors": builder.anchors}
        ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
        report = audit(model, out, args.model.resolve().parent, ledger_path, reference.resolve(), model_path=args.model)
        fresh_errors = audit_fresh(independent_input, model, out)
        if fresh_errors:
            raise ValueError("从头重写实物审核未通过：" + json.dumps(fresh_errors, ensure_ascii=False))
        if fresh_run is not None:
            run_errors = audit_fresh_run(fresh_run, model, out, phase="output")
            if run_errors:
                raise ValueError("最终 Word 后续动作及本轮证据未闭环：" + json.dumps(run_errors, ensure_ascii=False))
        report_path = output_path(args.output_dir, "Word实物结构审核_" + report_version, ".json", timestamp)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        coverage_report = None
        coverage_path = None
        if model.get("schemaVersion") in ("0.2.9", "0.3.1", "0.3.2", "0.3.3", "0.3.4", "0.3.5", "0.3.6", "0.3.7", "0.3.8", "0.3.9", "0.3.10", "0.3.11", "0.3.12"):
            from independent_coverage_audit import run as independent_audit
            inventory = resolve_path(model["coverageInventory"], args.model.resolve().parent)
            coverage_report = independent_audit(inventory, args.model, out, ledger_path)
            coverage_path = output_path(args.output_dir, "独立清单与实际Word覆盖核验_" + report_version, ".json", timestamp)
            coverage_path.write_text(json.dumps(coverage_report, ensure_ascii=False, indent=2), encoding="utf-8")
        build_status = report["status"]
        if build_status != "failed" and navigation_report is not None and navigation_report.get("status") != "passed":
            build_status = "needs_verification"
        if build_status != "failed" and editorial_report is not None and editorial_report.get("status") != "passed":
            build_status = "needs_verification"
        if build_status != "failed" and coverage_report is not None and not coverage_report["coverageComplete"]:
            build_status = "failed" if coverage_report["errors"] else "needs_verification"
        manifest = {"schemaVersion": model.get("schemaVersion", "0.2.8"), "generatedAt": now(), "docx": str(out),
            "model": str(args.model.resolve()), "modelSha256": hashlib.sha256(args.model.read_bytes()).hexdigest(),
            "docxSha256": hashlib.sha256(out.read_bytes()).hexdigest(), "imageLedger": str(ledger_path),
            "structureReport": str(report_path), "structureStatus": report["status"],
            "status": build_status, "navigationStructureStatus": (report.get("navigationReport") or navigation_report or {}).get("status", "not_required"), "navigationReport": report.get("navigationReport") or navigation_report, "independentCoverageReport": str(coverage_path) if coverage_path else None,
            "presentationEditorialReport": report.get("presentationEditorialReport") or editorial_report,
            "independentCoverageStatus": coverage_report["status"] if coverage_report else "not_required_by_older_model",
            "numbering": builder.numbering_info, "layout": {"paper": "A3 landscape", "columnWidthsCm": WIDTHS,
                "bodyFont": "微软雅黑", "bodySizePt": 10, "lineSpacing": 1.18,
                "longModuleNewPage": builder.long_module_policy, "rows": builder.row_layout},
            "deliveryStatus": "internal_review", "formalDeliveryEntry": "release_prd.py",
                "notVerified": report["notVerified"]}
        manifest_path = output_path(args.output_dir, "Word构建实录_" + report_version, ".json", timestamp)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": build_status, "docx": str(out), "imageLedger": str(ledger_path),
            "independentCoverageReport": str(coverage_path) if coverage_path else None,
            "structureReport": str(report_path), "manifest": str(manifest_path), **report["summary"]}, ensure_ascii=False))
        return 0 if build_status == "passed" else 1
    except (ValueError, OSError, KeyError, TypeError, AttributeError, ET.XMLSyntaxError) as error:
        print(json.dumps({"status": "error", "error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
