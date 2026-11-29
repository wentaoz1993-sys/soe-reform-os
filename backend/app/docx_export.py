"""Ordinary formal DOCX.

Self-implemented. Not a GB/T 9704 issuance, and not a red-header document.
Page size, margins, sizes and line spacing follow the v1 ordinary baseline:

- A4: 210mm x 297mm = 11906 x 16838 twips (1 mm = 1440/25.4 twips, rounded)
- margins top 37mm = 2098, bottom 35mm = 1984, left 28mm = 1587, right 26mm = 1474
- left 1587 is the 28mm rounding (one twip under a 1588 rounding of the same millimetre)
- title 22pt centered, not bold; body 16pt; exact line spacing 28pt = 560 twips
- first-line indent of two 16pt characters = 32pt = 640 twips
- signature right indent of four characters = 1280 twips

Font names are written into the package. Font files are not embedded or downloaded.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from .fonts import font_report, installed_families
from .markdown_doc import OrdinaryDoc

PAGE_W = 11906
PAGE_H = 16838
MARGIN_TOP = 2098
MARGIN_BOTTOM = 1984
MARGIN_LEFT = 1587
MARGIN_RIGHT = 1474
LINE_EXACT = 560
FIRST_LINE = 640
RIGHT_FOUR = 1280

FONT_TITLE = "方正小标宋简体"
FONT_BODY = "仿宋"
FONT_HEI = "黑体"
FONT_KAI = "楷体"
FONT_SONG = "宋体"
FONT_ASCII = "Times New Roman"

_HEADING_FONT = {"h1": FONT_HEI, "h2": FONT_KAI, "h3": FONT_BODY, "h4": FONT_BODY}


def _child(parent, tag: str):
    node = parent.find(qn(tag))
    if node is None:
        node = OxmlElement(tag)
        parent.append(node)
    return node


def _set_run_font(run, east_asia: str, half_points: int) -> None:
    run.bold = None
    run.italic = None
    props = run._element.get_or_add_rPr()
    for tag in ("w:b", "w:bCs", "w:i", "w:iCs"):
        node = props.find(qn(tag))
        if node is not None:
            props.remove(node)
    fonts = _child(props, "w:rFonts")
    fonts.set(qn("w:ascii"), FONT_ASCII)
    fonts.set(qn("w:hAnsi"), FONT_ASCII)
    fonts.set(qn("w:cs"), FONT_ASCII)
    fonts.set(qn("w:eastAsia"), east_asia)
    for tag in ("w:sz", "w:szCs"):
        node = _child(props, tag)
        node.set(qn("w:val"), str(half_points))


def _layout(paragraph, *, align: str, first_line: int = 0, right: int = 0, exact: int | None = LINE_EXACT) -> None:
    props = paragraph._p.get_or_add_pPr()
    align_node = _child(props, "w:jc")
    align_node.set(qn("w:val"), align)
    if exact is None:
        spacing = props.find(qn("w:spacing"))
        if spacing is not None:
            props.remove(spacing)
    else:
        spacing = _child(props, "w:spacing")
        spacing.set(qn("w:before"), "0")
        spacing.set(qn("w:after"), "0")
        spacing.set(qn("w:line"), str(exact))
        spacing.set(qn("w:lineRule"), "exact")
    indent = _child(props, "w:ind")
    if first_line:
        indent.set(qn("w:firstLine"), str(first_line))
    elif qn("w:firstLine") in indent.attrib:
        del indent.attrib[qn("w:firstLine")]
    if right:
        indent.set(qn("w:right"), str(right))
    elif qn("w:right") in indent.attrib:
        del indent.attrib[qn("w:right")]


def _fill(paragraph, text: str, east_asia: str, half_points: int, **layout) -> None:
    _layout(paragraph, **layout)
    run = paragraph.add_run(text)
    _set_run_font(run, east_asia, half_points)


def _add(document, text: str, east_asia: str, half_points: int, **layout):
    paragraph = document.add_paragraph()
    _fill(paragraph, text, east_asia, half_points, **layout)
    return paragraph


def _configure_section(section) -> None:
    sect = section._sectPr
    page = _child(sect, "w:pgSz")
    page.set(qn("w:w"), str(PAGE_W))
    page.set(qn("w:h"), str(PAGE_H))
    margins = _child(sect, "w:pgMar")
    margins.set(qn("w:top"), str(MARGIN_TOP))
    margins.set(qn("w:right"), str(MARGIN_RIGHT))
    margins.set(qn("w:bottom"), str(MARGIN_BOTTOM))
    margins.set(qn("w:left"), str(MARGIN_LEFT))
    margins.set(qn("w:header"), "851")
    margins.set(qn("w:footer"), "851")
    margins.set(qn("w:gutter"), "0")


def _configure_footer(section) -> None:
    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    _layout(paragraph, align="center", exact=None)
    prefix = paragraph.add_run("— ")
    _set_run_font(prefix, FONT_SONG, 28)
    field = paragraph.add_run()
    _set_run_font(field, FONT_SONG, 28)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    field._r.append(begin)
    field._r.append(instruction)
    field._r.append(end)
    suffix = paragraph.add_run(" —")
    _set_run_font(suffix, FONT_SONG, 28)


def _set_normal(document: Document) -> None:
    style = document.styles["Normal"]
    style.font.size = Pt(16)
    style.font.bold = False
    style.font.name = FONT_ASCII
    props = style.element.get_or_add_rPr()
    fonts = _child(props, "w:rFonts")
    fonts.set(qn("w:ascii"), FONT_ASCII)
    fonts.set(qn("w:hAnsi"), FONT_ASCII)
    fonts.set(qn("w:cs"), FONT_ASCII)
    fonts.set(qn("w:eastAsia"), FONT_BODY)


def _recipient(value: str) -> str:
    text = value.strip()
    if text.endswith(("：", ":")):
        text = text[:-1].strip()
    return text + "："


def build_docx(path: Path, doc: OrdinaryDoc, families: set[str] | None | object = ...) -> tuple[str, list[str]]:
    document = Document()
    _set_normal(document)
    section = document.sections[0]
    _configure_section(section)
    _configure_footer(section)
    title = document.add_paragraph()
    _fill(
        title,
        doc.title,
        FONT_TITLE,
        44,
        align="center",
        first_line=0,
        exact=LINE_EXACT,
    )
    _add(document, "", FONT_BODY, 32, align="both", first_line=0)
    if doc.recipient:
        _add(document, _recipient(doc.recipient), FONT_BODY, 32, align="left", first_line=0)
    for kind, text in doc.blocks:
        if kind == "p":
            _add(document, text, FONT_BODY, 32, align="both", first_line=FIRST_LINE)
        else:
            _add(
                document,
                text,
                _HEADING_FONT[kind],
                32,
                align="left",
                first_line=FIRST_LINE,
            )
    if doc.signer or doc.sign_date:
        for _ in range(3):
            _add(document, "", FONT_BODY, 32, align="right", first_line=0)
        if doc.signer:
            _add(document, doc.signer, FONT_BODY, 32, align="right", right=RIGHT_FOUR)
        if doc.sign_date:
            _add(document, doc.sign_date, FONT_BODY, 32, align="right", right=RIGHT_FOUR)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
    looked_up = installed_families() if families is ... else families
    return font_report(looked_up)
