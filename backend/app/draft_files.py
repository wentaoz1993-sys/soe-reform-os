"""Markdown files are the draft source of truth. Metadata is repeated in front matter."""

from __future__ import annotations

from pathlib import Path

META_KEYS = ("title", "doc_kind", "recipient", "signer", "sign_date")


def _scalar(value: str) -> str:
    text = (value or "").replace("\r", " ").replace("\n", " ").strip()
    if text == "" or any(char in text for char in ":#{}[]&*!|>%@`'\"\\"):
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        inner = value[1:-1]
        return inner.replace('\\"', '"').replace("\\\\", "\\")
    return value


def split_front_matter(text: str) -> tuple[dict, str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.startswith("---\n"):
        return {}, normalized
    end = normalized.find("\n---\n", 4)
    if end == -1:
        return {}, normalized
    meta: dict[str, str] = {}
    for line in normalized[4:end].split("\n"):
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        key = key.strip()
        if key in META_KEYS:
            meta[key] = _unquote(raw.strip())
    body = normalized[end + 5 :]
    if body.startswith("\n"):
        body = body[1:]
    return meta, body


def compose_markdown(meta: dict, body: str) -> str:
    lines = ["---"]
    for key in META_KEYS:
        lines.append(f"{key}: {_scalar(str(meta.get(key) or ''))}")
    lines.append("---")
    lines.append("")
    text = body or ""
    if text and not text.endswith("\n"):
        text += "\n"
    return "\n".join(lines) + "\n" + text


def write_markdown(path: Path, meta: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(compose_markdown(meta, body), encoding="utf-8")


def read_markdown(path: Path) -> tuple[dict, str]:
    if not path.is_file():
        return {}, ""
    return split_front_matter(path.read_text(encoding="utf-8"))
