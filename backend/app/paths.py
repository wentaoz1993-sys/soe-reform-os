"""Paths inside a data pack are relative to that pack.

The pointer file and LVZHI_DATA_ROOT tell *this machine* where the pack sits.
They are not stored as required references inside the pack.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
_DRIVE = re.compile(r"^[A-Za-z]:")


def pointer_file() -> Path:
    override = os.environ.get("LVZHI_POINTER_FILE")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "lvzhi" / "data-root"


def read_pointer() -> str | None:
    path = pointer_file()
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8").strip()
    return text or None


def write_pointer(data_root: Path) -> None:
    path = pointer_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(data_root.resolve()) + "\n", encoding="utf-8")


def is_portable_relative(value: str) -> bool:
    if not value or value.startswith(("/", "\\")):
        return False
    if _DRIVE.match(value):
        return False
    if ".." in Path(value).parts:
        return False
    return True


def is_within(parent: Path, child: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def inside_repo(path: Path) -> bool:
    return is_within(REPO_ROOT, path)


def pack_relative(root: Path, target: Path) -> str:
    rel = target.resolve().relative_to(root.resolve()).as_posix()
    if not is_portable_relative(rel):
        raise ValueError("数据根内的路径必须是相对路径")
    return rel


def resolve_in_pack(root: Path, relative: str) -> Path:
    if not is_portable_relative(relative):
        raise ValueError("路径必须是数据根内的相对路径")
    full = (root / relative).resolve()
    if not is_within(root, full):
        raise ValueError("路径越出数据根")
    return full


def display_path(path: Path) -> str:
    """Absolute path for the person at this computer. Not written into case rows."""
    return str(path)
