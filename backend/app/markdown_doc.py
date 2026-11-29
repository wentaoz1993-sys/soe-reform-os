"""Turn a draft into the blocks an ordinary formal document needs."""

from __future__ import annotations

import re
from dataclasses import dataclass

_DATE_ISO = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_DATE_CN = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
_LIST = re.compile(r"^(?:[-*]|(\d+)[.、])\s+")


@dataclass
class OrdinaryDoc:
    title: str
    recipient: str
    signer: str
    sign_date: str
    blocks: list[tuple[str, str]]


def format_sign_date(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    match = _DATE_ISO.fullmatch(text) or _DATE_CN.fullmatch(text)
    if not match:
        return text
    year, month, day = (int(part) for part in match.groups())
    return f"{year}年{month}月{day}日"


def _label(line: str, name: str) -> str | None:
    for sep in ("：", ":"):
        prefix = name + sep
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return None


def _is_cjk(char: str) -> bool:
    code = ord(char)
    return (
        0x3400 <= code <= 0x9FFF
        or 0xF900 <= code <= 0xFAFF
        or 0x20000 <= code <= 0x2FFFF
    )


def _join(parts: list[str]) -> str:
    if not parts:
        return ""
    text = parts[0]
    for nxt in parts[1:]:
        if text and nxt and _is_cjk(text[-1]) and _is_cjk(nxt[0]):
            text += nxt
        else:
            text += " " + nxt
    return text.strip()


def parse_body(body: str) -> tuple[str, str, str, str, list[tuple[str, str]]]:
    title = recipient = signer = sign_date = ""
    lines = (body or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[tuple[str, str]] = []
    buffer: list[str] = []

    def flush() -> None:
        text = _join(buffer)
        buffer.clear()
        if text:
            blocks.append(("p", text))

    for raw in lines:
        line = raw.strip()
        if not line:
            flush()
            continue
        found = _label(line, "主送")
        if found is not None:
            flush()
            recipient = recipient or found
            continue
        found = _label(line, "落款")
        if found is not None:
            flush()
            signer = signer or found
            continue
        found = _label(line, "日期")
        if found is not None:
            flush()
            sign_date = sign_date or found
            continue
        if line.startswith("#"):
            flush()
            marks = len(line) - len(line.lstrip("#"))
            text = line[marks:].strip()
            if marks == 1:
                title = title or text
            elif marks == 2:
                blocks.append(("h1", text))
            elif marks == 3:
                blocks.append(("h2", text))
            elif marks == 4:
                blocks.append(("h3", text))
            elif marks == 5:
                blocks.append(("h4", text))
            elif text:
                blocks.append(("p", text))
            continue
        if _LIST.match(line):
            flush()
            blocks.append(("p", line))
            continue
        buffer.append(line)
    flush()
    return title, recipient, signer, sign_date, blocks


def prepare_document(*, title: str, recipient: str, signer: str, sign_date: str, body: str) -> OrdinaryDoc:
    parsed_title, parsed_recipient, parsed_signer, parsed_date, blocks = parse_body(body)
    final_title = (title or parsed_title or "未命名文稿").strip()
    final_recipient = (recipient or parsed_recipient or "").strip()
    final_signer = (signer or parsed_signer or "").strip()
    final_date = format_sign_date(sign_date or parsed_date or "")
    return OrdinaryDoc(final_title, final_recipient, final_signer, final_date, blocks)


def markdown_export(doc: OrdinaryDoc) -> str:
    lines = [f"# {doc.title}", ""]
    if doc.recipient:
        lines.extend([f"主送：{doc.recipient}", ""])
    for kind, text in doc.blocks:
        prefix = {"h1": "## ", "h2": "### ", "h3": "#### ", "h4": "##### "}.get(kind, "")
        lines.extend([prefix + text, ""])
    if doc.signer:
        lines.append(f"落款：{doc.signer}")
    if doc.sign_date:
        lines.append(f"日期：{doc.sign_date}")
    return "\n".join(lines).rstrip() + "\n"
