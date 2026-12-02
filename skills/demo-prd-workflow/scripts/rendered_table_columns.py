"""Read fixed Word table column boundaries in PDF points."""
from zipfile import ZipFile

from lxml import etree as ET

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W = "{" + NS["w"] + "}"


def table_columns(docx_path):
    with ZipFile(docx_path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    section = root.find("./w:body/w:sectPr", NS)
    grid = root.findall("./w:body/w:tbl/w:tblGrid", NS)
    if section is None or not grid:
        return None
    margin = section.find("w:pgMar", NS)
    if margin is None:
        return None
    widths = {tuple(int(col.get(W + "w")) / 20 for col in row) for row in grid}
    if len(widths) != 1:
        return None
    widths = next(iter(widths))
    if len(widths) != 3:
        return None
    left = int(margin.get(W + "left")) / 20
    cuts = [left]
    for width in widths:
        cuts.append(cuts[-1] + width)
    return tuple(zip(cuts, cuts[1:]))
