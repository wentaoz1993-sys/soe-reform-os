"""Detect installed font families. Never download or embed font files."""

from __future__ import annotations

import subprocess

REQUESTED = (
    ("标题", "方正小标宋简体"),
    ("正文", "仿宋"),
    ("一级标题", "黑体"),
    ("二级标题", "楷体"),
    ("页码", "宋体"),
    ("西文和数字", "Times New Roman"),
)


def installed_families() -> set[str] | None:
    try:
        result = subprocess.run(
            ["fc-list", ":family"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if result.returncode != 0 and not result.stdout:
        return None
    families: set[str] = set()
    for line in result.stdout.splitlines():
        for part in line.split(":", 1)[0].split(","):
            name = part.strip()
            if name:
                families.add(name)
    return families


def font_report(families: set[str] | None) -> tuple[str, list[str]]:
    if families is None:
        return (
            "unavailable",
            [
                "这台电脑上无法列出已安装字体。文档已写入字体名，请在 Word / WPS 里确认小标宋、仿宋、黑体、楷体、宋体是否安装。导出没有被阻断，也没有内嵌或下载字体。"
            ],
        )
    warnings = []
    for role, name in REQUESTED:
        if name not in families:
            warnings.append(
                f"未检测到字体「{name}」（用于{role}）。文档仍写入这个字体名，没有改用其他字体冒充，也没有内嵌或下载字体。Word / WPS 会按本机情况自行替代。"
            )
    if warnings:
        return "missing", warnings
    return "ok", []
