"""Check that every raster picture in a Word file keeps its embedded aspect ratio.

The check uses the image bytes actually embedded in the DOCX and Word's placed
extent. A Word crop changes the visible source rectangle, so it is included in
the expected ratio. This is a geometry check; it does not prove that the source
capture itself was made at the intended browser viewport.
"""

import argparse
import json
from io import BytesIO
from pathlib import Path
from posixpath import dirname, normpath
from zipfile import ZipFile

from lxml import etree
from PIL import Image


NS = {
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _rels_path(part):
    return f"{dirname(part)}/_rels/{part.rsplit('/', 1)[-1]}.rels"


def audit(path, tolerance=0.005):
    problems = []
    checked = 0
    with ZipFile(path) as archive:
        parts = [name for name in archive.namelist()
                 if name == "word/document.xml"
                 or name.startswith(("word/header", "word/footer")) and name.endswith(".xml")]
        for part in parts:
            root = etree.fromstring(archive.read(part))
            rel_name = _rels_path(part)
            rels = {}
            if rel_name in archive.namelist():
                rel_root = etree.fromstring(archive.read(rel_name))
                rels = {node.get("Id"): node.get("Target")
                        for node in rel_root.findall(f"{{{REL_NS}}}Relationship")}
            for number, placement in enumerate(root.xpath("//wp:inline | //wp:anchor", namespaces=NS), 1):
                extents = placement.xpath("./wp:extent", namespaces=NS)
                blips = placement.xpath(".//a:blip", namespaces=NS)
                if not extents or not blips:
                    continue
                rid = blips[0].get(f"{{{NS['r']}}}embed")
                target = rels.get(rid)
                if not target:
                    problems.append({"part": part, "placement": number, "code": "image_relationship_missing"})
                    continue
                image_part = normpath(f"{dirname(part)}/{target.lstrip('/')}") if not target.startswith("/") else target.lstrip("/")
                try:
                    with Image.open(BytesIO(archive.read(image_part))) as image:
                        width, height = image.size
                except (KeyError, OSError, ValueError):
                    problems.append({"part": part, "placement": number, "image": image_part,
                                     "code": "embedded_image_unreadable"})
                    continue
                crop = placement.xpath(".//a:srcRect", namespaces=NS)
                if crop:
                    source = crop[0]
                    width *= 1 - (int(source.get("l", 0)) + int(source.get("r", 0))) / 100000
                    height *= 1 - (int(source.get("t", 0)) + int(source.get("b", 0))) / 100000
                extent = extents[0]
                placed_width, placed_height = int(extent.get("cx")), int(extent.get("cy"))
                if min(width, height, placed_width, placed_height) <= 0:
                    problems.append({"part": part, "placement": number, "image": image_part,
                                     "code": "invalid_image_or_crop_dimensions"})
                    continue
                expected = width / height
                actual = placed_width / placed_height
                checked += 1
                relative_error = abs(actual / expected - 1)
                if relative_error > tolerance:
                    problems.append({"part": part, "placement": number, "image": image_part,
                                     "code": "image_aspect_ratio_distorted", "sourceRatio": round(expected, 6),
                                     "placedRatio": round(actual, 6), "relativeErrorPct": round(relative_error * 100, 3)})
    return {"docx": str(Path(path).resolve()), "checked": checked,
            "tolerancePct": tolerance * 100, "passed": checked > 0 and not problems,
            "problems": problems if checked else problems + [{"code": "no_raster_images_checked"}]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check image proportions in an actual DOCX")
    parser.add_argument("docx", type=Path)
    parser.add_argument("--tolerance", type=float, default=0.005)
    args = parser.parse_args()
    result = audit(args.docx, args.tolerance)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
