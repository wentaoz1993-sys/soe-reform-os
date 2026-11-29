import re
from pathlib import Path

_VERSION = re.compile(r"<!--\s*prompt:\s*\w+\s+version:\s*(\d+)\s*-->")
_FILES = {"ask": "ask.md", "rehearse": "rehearse.md", "review": "review.md", "draft": "draft.md"}


def load_prompt(root: Path, purpose: str) -> tuple[str, str]:
    name = _FILES[purpose]
    path = root / "config" / "prompts" / name
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    match = _VERSION.search(text)
    version = match.group(1) if match else "0"
    return f"config/prompts/{name}@{version}", text
