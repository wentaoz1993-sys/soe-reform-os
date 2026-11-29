"""Copy files into the case. source_path is a historical note, not how the file is opened."""

from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from .ids import new_id
from .models import Case, Material
from .paths import is_portable_relative, is_within, pack_relative
from .settings_store import load_settings
from .timeutil import now_local
from .vocab import MATERIAL_KIND

MAX_BYTES = 40 * 1024 * 1024
MAX_FILES = 500
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "dist"}


def _registered_roots(root: Path) -> list[Path]:
    found = []
    for raw in load_settings(root)["import_roots"]:
        path = Path(raw).expanduser()
        if path.is_dir():
            found.append(path.resolve())
    return found


def _allowed(path: Path, roots: list[Path]) -> bool:
    resolved = path.resolve()
    return any(resolved == base or is_within(base, resolved) for base in roots)


def _safe_filename(name: str) -> str:
    cleaned = Path(name).name.replace("\x00", "").strip()
    cleaned = cleaned.replace("/", "_").replace("\\", "_")
    return cleaned or "file"


def _walk_files(directory: Path, base: Path) -> list[Path]:
    files: list[Path] = []
    for child in sorted(directory.iterdir(), key=lambda item: item.name):
        if child.name.startswith(".") or child.name in SKIP_DIRS:
            continue
        if child.is_symlink():
            try:
                resolved = child.resolve()
            except OSError:
                continue
            if not is_within(base, resolved):
                continue
            child = resolved
        if child.is_dir():
            files.extend(_walk_files(child, base))
        elif child.is_file():
            files.append(child)
    return files


def _copy_file(root: Path, db: Session, case: Case, source: Path, kind: str, display: str) -> Material | dict:
    try:
        size = source.stat().st_size
    except OSError:
        return {"path": display, "reason": "读不到这个文件"}
    if size > MAX_BYTES:
        return {"path": display, "reason": "超过 40MB，没有复制"}
    material_id = new_id("m")
    relative_dir = Path("cases") / case.id / "materials" / material_id
    target_dir = root / relative_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = _safe_filename(source.name)
    target = target_dir / filename
    shutil.copy2(source, target)
    stored = pack_relative(root, target)
    if not is_portable_relative(stored):
        target.unlink(missing_ok=True)
        return {"path": display, "reason": "保存路径不是相对路径"}
    row = Material(
        id=material_id,
        case_id=case.id,
        filename=filename,
        stored_path=stored,
        source_path=str(source),
        kind=kind,
        sensitivity_override=None,
        added_at=now_local(),
    )
    db.add(row)
    return row


def import_from_paths(root: Path, db: Session, case: Case, raw_paths: list[str], kind: str) -> dict:
    if kind not in MATERIAL_KIND:
        raise ValueError("材料类型不对")
    roots = _registered_roots(root)
    added: list[Material] = []
    skipped: list[dict] = []
    if not roots:
        return {"added": [], "skipped": [{"path": "", "reason": "还没有登记导入目录"}]}

    pending: list[tuple[Path, str]] = []
    for raw in raw_paths:
        path = Path(raw).expanduser()
        if not path.exists():
            skipped.append({"path": raw, "reason": "路径不存在"})
            continue
        try:
            resolved = path.resolve()
        except OSError:
            skipped.append({"path": raw, "reason": "路径打不开"})
            continue
        if not _allowed(resolved, roots):
            skipped.append({"path": raw, "reason": "不在已登记的导入目录里"})
            continue
        if resolved == root.resolve() or is_within(root, resolved):
            skipped.append({"path": raw, "reason": "不能把数据根本身再导入"})
            continue
        if resolved.is_dir():
            for file in _walk_files(resolved, resolved):
                pending.append((file, str(file)))
        elif resolved.is_file():
            pending.append((resolved, str(resolved)))
        else:
            skipped.append({"path": raw, "reason": "不是文件或文件夹"})

    for source, display in pending:
        if len(added) >= MAX_FILES:
            skipped.append({"path": display, "reason": "一次最多复制 500 个文件"})
            continue
        result = _copy_file(root, db, case, source, kind, display)
        if isinstance(result, Material):
            added.append(result)
        else:
            skipped.append(result)
    return {"added": added, "skipped": skipped}


def save_upload(root: Path, db: Session, case: Case, filename: str, content: bytes, kind: str) -> Material:
    if kind not in MATERIAL_KIND:
        raise ValueError("材料类型不对")
    if len(content) > MAX_BYTES:
        raise ValueError("单个文件超过 40MB，没有导入。")
    material_id = new_id("m")
    safe = _safe_filename(filename)
    target_dir = root / "cases" / case.id / "materials" / material_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / safe
    target.write_bytes(content)
    row = Material(
        id=material_id,
        case_id=case.id,
        filename=safe,
        stored_path=pack_relative(root, target),
        source_path=f"upload:{safe}",
        kind=kind,
        sensitivity_override=None,
        added_at=now_local(),
    )
    db.add(row)
    return row
