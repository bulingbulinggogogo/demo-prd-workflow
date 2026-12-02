"""Add an isolated native two-level heading sequence to a new DOCX copy.

Only planned direct-body paragraphs and numbering.xml may change. Existing
numbering bytes, styles, all other package parts and source files are retained.
This tool does not render documents, invoke an authoring marker or test imports.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from xml.parsers import expat
from zipfile import BadZipFile, ZipFile

from lxml import etree as ET

WNS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{" + WNS + "}"
NS = {"w": WNS}
PPR_ORDER = "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange".split()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse(data):
    return ET.fromstring(data, ET.XMLParser(resolve_entities=False, no_network=True))


def value(parent, tag):
    child = parent.find(W + tag) if parent is not None else None
    return child.get(W + "val") if child is not None else None


def text_of(p):
    return "".join(p.xpath(".//w:t/text()", namespaces=NS))


def set_prop(ppr, name, val):
    found = ppr.findall(W + name)
    require(len(found) <= 1, "duplicate paragraph property: " + name)
    node = found[0] if found else ET.Element(W + name)
    if not found:
        rank = PPR_ORDER.index(name)
        at = next((i for i, child in enumerate(ppr)
                   if ET.QName(child).localname in PPR_ORDER
                   and PPR_ORDER.index(ET.QName(child).localname) > rank), len(ppr))
        ppr.insert(at, node)
    node.set(W + "val", str(val))
    return node


def direct_body_spans(data):
    """Locate exact direct-body paragraph byte spans without rewriting siblings."""
    parser = expat.ParserCreate(namespace_separator="|")
    stack, starts, spans = [], [], []
    body, para = WNS + "|body", WNS + "|p"

    def start(name, attrs):
        if name == para and stack and stack[-1] == body:
            starts.append(parser.CurrentByteIndex)
        stack.append(name)

    def end(name):
        if name == para and len(stack) >= 2 and stack[-2] == body:
            pos = parser.CurrentByteIndex
            stop = data.index(b">", pos) + 1 if data[pos:pos + 2] == b"</" else pos
            spans.append((starts.pop(), stop))
        stack.pop()

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.ExternalEntityRefHandler = lambda *args: 0
    parser.Parse(data, True)
    return spans


def paragraph_fragment(p, nsmap):
    # Serialize inside an inherited namespace context, avoiding added root-level
    # namespace declarations and leaving every other paragraph's bytes intact.
    wrapper = ET.Element(W + "headingRepairWrapper", nsmap=nsmap)
    p.tail = None
    wrapper.append(p)
    data = ET.tostring(wrapper, encoding="UTF-8", with_tail=False)
    return data[data.index(b">") + 1:data.rindex(b"</")]


def style_level(style):
    name = (value(style, "name") or "").lower()
    name = re.sub(r"[\s_-]+", "", name)
    return {"heading1": 0, "heading2": 1, "标题1": 0, "标题2": 1}.get(name)


def child(parent, name, **attrs):
    el = ET.SubElement(parent, W + name)
    for key, val in attrs.items():
        el.set(W + key, str(val))
    return el


def canonical_run_properties(rpr):
    return ET.tostring(rpr, method="c14n", exclusive=True, with_comments=False)


def source_label_run_properties(p):
    """Read explicit formatting from the first surviving literal title run."""
    run = next((r for r in p.findall(W + "r")
                if any((t.text or "").strip() for t in r.findall(W + "t"))), None)
    require(run is not None, "heading has no effective title text run")
    rpr = run.find(W + "rPr")
    require(rpr is not None, "title text run has no direct run properties")
    fonts = rpr.find(W + "rFonts")
    require(fonts is not None and all(fonts.get(W + key) for key in ("ascii", "hAnsi", "eastAsia")),
            "title text run requires explicit ascii, hAnsi and eastAsia fonts")
    require(not any(fonts.get(W + key) is not None for key in
                    ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme", "csTheme")),
            "title text run has unresolved theme font properties")
    color = rpr.find(W + "color")
    require(color is not None and re.fullmatch(r"[0-9a-fA-F]{6}", color.get(W + "val", ""))
            and not any(color.get(W + key) is not None for key in ("themeColor", "themeTint", "themeShade")),
            "title text run requires an explicit RGB color without theme properties")
    for prop_name in ("sz", "szCs"):
        size = value(rpr, prop_name)
        require((prop_name == "szCs" and size is None)
                or (isinstance(size, str) and size.isdigit() and int(size) > 0),
                "title text run requires a positive explicit font size: " + prop_name)
    return copy.deepcopy(rpr)


def numbering_fragments(abstract_id, num_id, style_ids, level_run_properties):
    abstract = ET.Element(W + "abstractNum", nsmap={"w": WNS})
    abstract.set(W + "abstractNumId", str(abstract_id))
    child(abstract, "multiLevelType", val="multilevel")
    for level in (0, 1):
        lvl = child(abstract, "lvl", ilvl=level)
        child(lvl, "start", val=1)
        child(lvl, "numFmt", val="decimal")
        if level:
            child(lvl, "lvlRestart", val=1)
        child(lvl, "pStyle", val=style_ids[level])
        child(lvl, "suff", val="space")
        child(lvl, "lvlText", val="%1" if level == 0 else "%1.%2")
        child(lvl, "lvlJc", val="left")
        child(child(lvl, "pPr"), "ind", left=0, hanging=0)
        lvl.append(copy.deepcopy(level_run_properties[level]))
    num = ET.Element(W + "num", nsmap={"w": WNS})
    num.set(W + "numId", str(num_id))
    child(num, "abstractNumId", val=abstract_id)
    return ET.tostring(abstract), ET.tostring(num)


def extend_numbering(original, root, abstract_fragment, num_fragment):
    # Two byte insertions preserve all original bytes in their original order.
    # abstractNum must precede num; num must precede numIdMacAtCleanup, if any.
    require(root.tag == W + "numbering", "numbering root is invalid")
    require(not original.startswith((b"\xff\xfe", b"\xfe\xff")), "UTF-16 numbering XML is unsupported for byte-preserving insertions")
    parser = expat.ParserCreate(namespace_separator="|")
    stack, positions = [], {}

    def start(name, attrs):
        if len(stack) == 1 and name in (WNS + "|num", WNS + "|numIdMacAtCleanup"):
            positions.setdefault(name.rsplit("|", 1)[1], parser.CurrentByteIndex)
        stack.append(name)

    def end(name):
        if len(stack) == 1:
            positions["closing"] = parser.CurrentByteIndex
        stack.pop()

    def reject_doctype(*args):
        raise ValueError("DTD numbering XML is unsupported")

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.ExternalEntityRefHandler = lambda *args: 0
    parser.Parse(original, True)
    closing_at = positions.get("closing")
    require(closing_at is not None and original[closing_at:closing_at + 2] == b"</",
            "cannot locate a real nonempty numbering closing tag")
    num_at = positions.get("numIdMacAtCleanup", closing_at)
    abstract_at = positions.get("num", num_at)
    output = original[:num_at] + num_fragment + original[num_at:]
    output = output[:abstract_at] + abstract_fragment + output[abstract_at:]
    restored = output.replace(abstract_fragment, b"", 1).replace(num_fragment, b"", 1)
    require(restored == original, "original numbering byte stream was changed")
    return output


def repair(input_path, plan_path, output_path, report_path):
    input_path, plan_path = input_path.resolve(), plan_path.resolve()
    output_path, report_path = output_path.absolute(), report_path.absolute()
    paths = [input_path, plan_path, output_path.resolve(), report_path.resolve()]
    require(len(set(paths)) == 4, "input, plan, output and report paths must be distinct")
    for path in (output_path, report_path):
        require(not path.exists() and not path.is_symlink(), "refusing to overwrite: " + str(path))
        require(path.parent.is_dir(), "output parent must already exist: " + str(path.parent))
    original_package, plan_bytes = input_path.read_bytes(), plan_path.read_bytes()
    plan = json.loads(plan_bytes)
    require(isinstance(plan, dict), "plan must be an object")
    headings = plan.get("headings")
    count = plan.get("expectedHeadingCount")
    require(type(count) is int and count > 0, "expectedHeadingCount must be a positive integer")
    require(isinstance(headings, list) and len(headings) == count, "heading plan count differs")
    with ZipFile(io.BytesIO(original_package)) as archive:
        infos = archive.infolist()
        require(len({i.filename for i in infos}) == len(infos), "duplicate ZIP part names")
        parts = {i.filename: archive.read(i.filename) for i in infos}
        require(archive.testzip() is None, "input ZIP CRC failure")
        archive_comment = archive.comment
    for name in ("word/document.xml", "word/numbering.xml", "word/styles.xml"):
        require(name in parts, "required part absent: " + name)
    document, numbering, styles = [parse(parts[n]) for n in
                                    ("word/document.xml", "word/numbering.xml", "word/styles.xml")]
    body = document.find(W + "body")
    require(body is not None, "document body absent")
    paragraphs = body.findall(W + "p")
    spans = direct_body_spans(parts["word/document.xml"])
    require(len(spans) == len(paragraphs), "paragraph byte-span inventory differs")
    style_map = {s.get(W + "styleId"): s for s in styles.findall(W + "style")}
    default_style = next((sid for sid, s in style_map.items()
                          if s.get(W + "type") == "paragraph" and s.get(W + "default") == "1"), None)

    def effective_outline(p):
        ppr = p.find(W + "pPr")
        direct = value(ppr, "outlineLvl")
        if direct is not None:
            return direct
        sid = value(ppr, "pStyle") or default_style
        seen = set()
        while sid:
            require(sid not in seen, "cycle in paragraph style inheritance")
            seen.add(sid)
            style = style_map.get(sid)
            require(style is not None, "missing inherited paragraph style: " + sid)
            outline = value(style.find(W + "pPr"), "outlineLvl")
            if outline is not None:
                return outline
            sid = value(style, "basedOn")
        return None

    actual_scope = [i for i, p in enumerate(paragraphs) if effective_outline(p) in ("0", "1")]
    selected, records, replacements, style_ids = [], [], [], {}
    chapter = page = 0
    seen_sources = set()
    for item in headings:
        require(isinstance(item, dict), "heading entry must be an object")
        level = item.get("level")
        require(type(level) is int and level in (0, 1), "heading level must be integer 0 or 1")
        for key in ("sourceText", "title", "expectedNumber"):
            require(isinstance(item.get(key), str) and item[key].strip(), "missing heading " + key)
        source_text, title = item["sourceText"], item["title"]
        require(source_text not in seen_sources, "duplicate sourceText in plan: " + source_text)
        seen_sources.add(source_text)
        matches = [i for i, p in enumerate(paragraphs) if text_of(p) == source_text]
        require(len(matches) == 1, "sourceText must match exactly one direct-body paragraph: " + source_text)
        index = matches[0]
        require(not selected or index > selected[-1], "heading plan order differs from document order")
        selected.append(index)
        p = paragraphs[index]
        ppr = p.find(W + "pPr")
        require(value(ppr, "outlineLvl") == str(level), "explicit outline differs for " + source_text)
        require(ppr.find(W + "numPr") is None, "heading already has native numbering: " + source_text)
        if level == 0:
            chapter, page = chapter + 1, 0
            expected = str(chapter)
        else:
            require(chapter > 0, "page heading appears before first chapter")
            page += 1
            expected = str(chapter) + "." + str(page)
        require(item["expectedNumber"] == expected, "expectedNumber disagrees with independent level sequence: " + source_text)
        require(source_text == title or source_text == expected + " " + title,
                "only the exact expected numeric prefix may be removed: " + source_text)
        require(not re.match(r"^\d+(?:\.\d+)*\s+", title),
                "clean title has an ambiguous numeric prefix: " + title)
        sid = item.get("styleId")
        if sid is None:
            found = [key for key, st in style_map.items()
                     if st.get(W + "type") == "paragraph" and style_level(st) == level]
            require(len(found) == 1, "existing heading style is missing or ambiguous for level " + str(level))
            sid = found[0]
        require(isinstance(sid, str) and sid in style_map, "styleId is not an existing string ID")
        require(style_map[sid].get(W + "type") == "paragraph" and style_level(style_map[sid]) == level,
                "styleId does not identify the matching existing heading paragraph style")
        require(level not in style_ids or style_ids[level] == sid, "one level uses inconsistent heading styles")
        style_ids[level] = sid
        require(all(c.tag in (W + "pPr", W + "r") for c in p), "complex heading children are unsupported")
        require(all(c.tag in (W + "rPr", W + "t") for r in p.findall(W + "r") for c in r),
                "heading contains fields, breaks or other nonliteral content")
        records.append({"paragraphIndex": index, "sourceText": source_text, "title": title,
                        "level": level, "expectedNumber": expected, "styleId": sid})
    require(selected == actual_scope, "plan does not exactly cover all direct-body level-0/1 headings")
    require(set(style_ids) == {0, 1}, "both chapter and page heading levels are required")
    abstract_ids = [int(x.get(W + "abstractNumId")) for x in numbering.findall(W + "abstractNum")]
    num_ids = [int(x.get(W + "numId")) for x in numbering.findall(W + "num")]
    require(len(set(abstract_ids)) == len(abstract_ids) and len(set(num_ids)) == len(num_ids),
            "source numbering IDs are duplicated")
    abstract_id, num_id = max(abstract_ids, default=-1) + 1, max(num_ids, default=0) + 1
    level_run_properties, level_format_sources = {}, {}
    for record in records:
        p = copy.deepcopy(paragraphs[record["paragraphIndex"]])
        remaining = len(record["sourceText"]) - len(record["title"])
        for text_node in p.findall(".//" + W + "t"):
            current = text_node.text or ""
            take = min(remaining, len(current))
            text_node.text = current[take:]
            remaining -= take
        require(remaining == 0 and text_of(p) == record["title"], "heading prefix removal differs")
        label_rpr = source_label_run_properties(p)
        label_bytes = canonical_run_properties(label_rpr)
        level = record["level"]
        if level in level_run_properties:
            require(label_bytes == canonical_run_properties(level_run_properties[level]),
                    "same-level direct title formatting is inconsistent: " + record["sourceText"])
        else:
            level_run_properties[level] = label_rpr
            level_format_sources[level] = record["sourceText"]
        record["labelSourceRunPropertiesSha256"] = sha(label_bytes)
        ppr = p.find(W + "pPr")
        set_prop(ppr, "pStyle", record["styleId"])
        np = set_prop(ppr, "numPr", "unused")
        np.attrib.clear()
        child(np, "ilvl", val=record["level"])
        child(np, "numId", val=num_id)
        set_prop(ppr, "outlineLvl", record["level"])
        begin, end = spans[record["paragraphIndex"]]
        replacements.append((begin, end, paragraph_fragment(p, document.nsmap)))
    new_document = parts["word/document.xml"]
    for begin, end, fragment in reversed(replacements):
        new_document = new_document[:begin] + fragment + new_document[end:]
    # Prove that every byte outside the selected paragraph spans is unchanged.
    cursor, new_cursor = 0, 0
    for begin, end, fragment in replacements:
        length = begin - cursor
        require(new_document[new_cursor:new_cursor + length] == parts["word/document.xml"][cursor:begin],
                "unselected document bytes changed")
        new_cursor += length + len(fragment)
        cursor = end
    require(new_document[new_cursor:] == parts["word/document.xml"][cursor:], "document trailing bytes changed")
    abstract_fragment, num_fragment = numbering_fragments(abstract_id, num_id, style_ids, level_run_properties)
    new_numbering = extend_numbering(parts["word/numbering.xml"], numbering, abstract_fragment, num_fragment)
    final_doc, final_num = parse(new_document), parse(new_numbering)
    new_abstract = [x for x in final_num.findall(W + "abstractNum")
                    if x.get(W + "abstractNumId") == str(abstract_id)]
    new_num = [x for x in final_num.findall(W + "num") if x.get(W + "numId") == str(num_id)]
    require(len(final_num.findall(W + "abstractNum")) == len(abstract_ids) + 1
            and len(final_num.findall(W + "num")) == len(num_ids) + 1
            and len(new_abstract) == len(new_num) == 1
            and value(new_num[0], "abstractNumId") == str(abstract_id),
            "new numbering definitions or their reference are not real unique children")
    levels = new_abstract[0].findall(W + "lvl")
    require(len(levels) == 2 and [x.get(W + "ilvl") for x in levels] == ["0", "1"],
            "new heading numbering must contain exactly levels 0 and 1")
    for level, definition in enumerate(levels):
        require(value(definition, "start") == "1" and value(definition, "numFmt") == "decimal"
                and value(definition, "lvlText") == ("%1" if level == 0 else "%1.%2")
                and value(definition, "suff") == "space"
                and value(definition, "pStyle") == style_ids[level]
                and (level == 0 or value(definition, "lvlRestart") == "1"),
                "new heading level format, style or restart differs")
        label_rpr = definition.find(W + "rPr")
        require(label_rpr is not None and canonical_run_properties(label_rpr)
                == canonical_run_properties(level_run_properties[level]),
                "new heading label run properties differ from source title text")
    for old in numbering:
        if old.tag not in (W + "abstractNum", W + "num"):
            continue
        idattr = W + ("abstractNumId" if old.tag == W + "abstractNum" else "numId")
        match = [x for x in final_num if x.tag == old.tag and x.get(idattr) == old.get(idattr)]
        require(len(match) == 1 and ET.tostring(old, method="c14n") == ET.tostring(match[0], method="c14n"),
                "old numbering definition changed")
    final_ps = final_doc.find(W + "body").findall(W + "p")
    for record in records:
        p = final_ps[record["paragraphIndex"]]
        pp = p.find(W + "pPr")
        require(text_of(p) == record["title"] and value(pp, "outlineLvl") == str(record["level"])
                and value(pp, "pStyle") == record["styleId"]
                and value(pp.find(W + "numPr"), "numId") == str(num_id)
                and value(pp.find(W + "numPr"), "ilvl") == str(record["level"]), "final heading verification failed")
        original_p = paragraphs[record["paragraphIndex"]]
        def run_snapshots(paragraph):
            return [canonical_run_properties(r.find(W + "rPr"))
                    if r.find(W + "rPr") is not None else None for r in paragraph.findall(W + "r")]
        require(run_snapshots(original_p) == run_snapshots(p), "source heading run properties changed")
        old_mark = original_p.find("w:pPr/w:rPr", NS)
        new_mark = p.find("w:pPr/w:rPr", NS)
        require((canonical_run_properties(old_mark) if old_mark is not None else None)
                == (canonical_run_properties(new_mark) if new_mark is not None else None),
                "source heading paragraph-mark run properties changed")
    output_parts = dict(parts)
    output_parts["word/document.xml"], output_parts["word/numbering.xml"] = new_document, new_numbering
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.comment = archive_comment
        for info in infos:
            archive.writestr(copy.copy(info), output_parts[info.filename])
    output_bytes = stream.getvalue()
    with ZipFile(io.BytesIO(output_bytes)) as check:
        require(check.testzip() is None, "output ZIP CRC failure")
        require(check.namelist() == [i.filename for i in infos], "package member inventory changed")
        for name, data in parts.items():
            if name not in ("word/document.xml", "word/numbering.xml"):
                require(check.read(name) == data, "unrelated package part changed: " + name)
    require(input_path.read_bytes() == original_package and plan_path.read_bytes() == plan_bytes,
            "source or plan changed while processing")
    report = {"passed": True, "input": str(input_path), "plan": str(plan_path), "output": str(output_path),
              "inputSha256": sha(original_package), "planSha256": sha(plan_bytes), "outputSha256": sha(output_bytes),
              "headingCount": len(records), "headings": records, "newAbstractNumId": abstract_id, "newNumId": num_id,
              "headingStyleIds": style_ids, "originalNumberingByteStreamRetainedExactly": True,
              "headingLabelFormatCopiedFromSource": True,
              "sourceHeadingRunPropertiesUnchanged": True,
              "labelDirectRunPropertiesByLevel": {
                  level: {"sourceText": level_format_sources[level],
                          "sha256": sha(canonical_run_properties(rpr)),
                          "xml": canonical_run_properties(rpr).decode("utf-8")}
                  for level, rpr in level_run_properties.items()},
              "oldNumberingDefinitionsUnchanged": True, "unselectedDocumentBytesUnchanged": True,
              "newDefinitionsAndReferencesVerified": True,
              "stylesPartByteExact": True, "otherPackagePartsByteExact": True, "inputAndPlanUnchanged": True,
              "changedParts": ["word/document.xml", "word/numbering.xml"],
              "oldDefinitionIds": {"abstractNumIds": abstract_ids, "numIds": num_ids},
              "oldBodyNumberingRetained": True,
              "limitations": ["Validates explicit direct-body level-0/1 headings and literal text only; complex headings are rejected.",
                              "Requires explicit source run fonts, color and size; inconsistent same-level direct formatting is rejected rather than guessed.",
                              "Checks native numbering structure and independent expected-number plan, not rendered labels or editor/import behavior.",
                              "No renderer, browser, LibreOffice, authoring marker or installation is invoked."]}
    report_bytes = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    created, handles = [], []
    try:
        for path in (output_path, report_path):
            handles.append(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
            created.append(path)
        for fd, data in zip(handles, (output_bytes, report_bytes)):
            with os.fdopen(fd, "wb") as target:
                target.write(data)
                target.flush()
                os.fsync(target.fileno())
        handles.clear()
    except Exception:
        for fd in handles:
            try:
                os.close(fd)
            except OSError:
                pass
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "plan", "output", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        result = repair(args.input, args.plan, args.output, args.report)
    except (ValueError, OSError, KeyError, TypeError, BadZipFile, ET.XMLSyntaxError, expat.ExpatError) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps({"passed": True, "headingCount": result["headingCount"],
                      "newNumId": result["newNumId"], "output": result["output"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
