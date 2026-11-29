import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from backend.app.docx_export import (
    FIRST_LINE,
    LINE_EXACT,
    MARGIN_BOTTOM,
    MARGIN_LEFT,
    MARGIN_RIGHT,
    MARGIN_TOP,
    PAGE_H,
    PAGE_W,
    RIGHT_FOUR,
    build_docx,
)
from backend.app.fonts import font_report
from backend.app.markdown_doc import format_sign_date, prepare_document

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _xml(path: Path, name: str) -> ET.Element:
    with zipfile.ZipFile(path) as package:
        return ET.fromstring(package.read(name))


def test_sign_date_does_not_pad_month_or_day():
    assert format_sign_date("2026-09-09") == "2026年9月9日"
    assert format_sign_date("2026年09月09日") == "2026年9月9日"


def test_ordinary_docx_baseline(tmp_path: Path):
    document = prepare_document(
        title="关于虚构事项的请示",
        recipient="虚构办公室",
        signer="虚构处",
        sign_date="2026-09-09",
        body="这是正文需要缩进。\n\n## 一、情况\n\n第二段仍是虚构。",
    )
    target = tmp_path / "虚构.docx"
    present = {"方正小标宋简体", "仿宋", "黑体", "楷体", "宋体", "Times New Roman"}
    status, warnings = build_docx(target, document, families=present)
    assert status == "ok"
    assert warnings == []
    missing_status, missing = build_docx(target, document, families=set())
    assert missing_status == "missing"
    assert any("方正小标宋简体" in line for line in missing)
    assert target.is_file()

    with zipfile.ZipFile(target) as package:
        names = set(package.namelist())
        document_xml = package.read("word/document.xml")
        footer_name = next(name for name in names if name.startswith("word/footer"))
        footer_xml = package.read(footer_name)
        header_blobs = [package.read(name) for name in names if name.startswith("word/header")]
    assert b"FF0000" not in document_xml
    assert b"FF0000" not in footer_xml
    for blob in header_blobs:
        assert b"FF0000" not in blob

    root = ET.fromstring(document_xml)
    page = root.find(f".//{W}pgSz")
    margins = root.find(f".//{W}pgMar")
    assert page.get(f"{W}w") == str(PAGE_W)
    assert page.get(f"{W}h") == str(PAGE_H)
    assert margins.get(f"{W}top") == str(MARGIN_TOP)
    assert margins.get(f"{W}bottom") == str(MARGIN_BOTTOM)
    assert margins.get(f"{W}left") == str(MARGIN_LEFT)
    assert margins.get(f"{W}right") == str(MARGIN_RIGHT)

    paragraphs = root.findall(f".//{W}p")

    def text_of(paragraph: ET.Element) -> str:
        return "".join(node.text or "" for node in paragraph.findall(f".//{W}t"))

    def fonts(paragraph: ET.Element) -> list[ET.Element]:
        return paragraph.findall(f".//{W}rFonts")

    title = next(p for p in paragraphs if text_of(p) == "关于虚构事项的请示")
    assert title.find(f"{W}pPr/{W}jc").get(f"{W}val") == "center"
    title_font = fonts(title)[0]
    assert title_font.get(f"{W}eastAsia") == "方正小标宋简体"
    assert title.find(f".//{W}sz").get(f"{W}val") == "44"
    assert title.find(f".//{W}b") is None

    body = next(p for p in paragraphs if text_of(p) == "这是正文需要缩进。")
    body_pr = body.find(f"{W}pPr")
    assert body_pr.find(f"{W}spacing").get(f"{W}line") == str(LINE_EXACT)
    assert body_pr.find(f"{W}spacing").get(f"{W}lineRule") == "exact"
    assert body_pr.find(f"{W}ind").get(f"{W}firstLine") == str(FIRST_LINE)
    assert fonts(body)[0].get(f"{W}eastAsia") == "仿宋"
    assert body.find(f".//{W}sz").get(f"{W}val") == "32"

    heading = next(p for p in paragraphs if text_of(p) == "一、情况")
    assert fonts(heading)[0].get(f"{W}eastAsia") == "黑体"
    assert heading.find(f".//{W}b") is None
    assert heading.find(f"{W}pPr/{W}ind").get(f"{W}firstLine") == str(FIRST_LINE)

    recipient = next(p for p in paragraphs if text_of(p).startswith("虚构办公室"))
    assert text_of(recipient).endswith("：")
    assert recipient.find(f"{W}pPr/{W}ind").get(f"{W}firstLine") is None

    dated = next(p for p in paragraphs if text_of(p) == "2026年9月9日")
    assert dated.find(f"{W}pPr/{W}jc").get(f"{W}val") == "right"
    assert dated.find(f"{W}pPr/{W}ind").get(f"{W}right") == str(RIGHT_FOUR)

    footer = ET.fromstring(footer_xml)
    footer_p = footer.find(f".//{W}p")
    assert footer_p.find(f"{W}pPr/{W}jc").get(f"{W}val") == "center"
    assert footer_p.find(f".//{W}rFonts").get(f"{W}eastAsia") == "宋体"
    assert footer_p.find(f".//{W}sz").get(f"{W}val") == "28"
    assert "PAGE" in "".join(footer_xml.decode("utf-8"))


def test_font_report_when_listing_is_unavailable():
    status, warnings = font_report(None)
    assert status == "unavailable"
    assert warnings
