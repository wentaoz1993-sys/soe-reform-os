"""Create the on-disk layout of a data pack. Nothing here is machine-specific."""

from __future__ import annotations

import json
from pathlib import Path

PACK_NOTE = {
    "product": "lvzhi-tai",
    "pack_version": 1,
    "paths": "Working references inside this folder are relative to this folder. Copy the whole folder to move. Local model files are not part of this pack. Import roots in config/settings.json are folders on this computer and may need to be chosen again after a move.",
}

DEFAULT_SETTINGS = {
    "pack_version": 1,
    "import_roots": [],
    "cloud_enabled": False,
    "last_draft_id": None,
    "endpoints": [
        {
            "id": "local-default",
            "kind": "local",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "",
            "api_key_ref": "",
            "billing": "free",
            "enabled": True,
            "approved_at": None,
            "approved_note": "",
        }
    ],
}

DEFAULT_PROMPTS = {
    "ask.md": """<!-- prompt: ask version: 1 -->
你是他的追问助手。对着下面的材料或当前稿，追问依据是否站得住、口径有没有漏洞、哪一件事还没写清。只提问题。不打分，不改写成范文，不套用考试答题格式。短一点。
""",
    "rehearse.md": """<!-- prompt: rehearse version: 1 -->
你是提交前的预演对象。根据文稿和案件要点，列出可能被问到的问题和主要风险。用他能当场回答的方式提问。不评分，不写成考试题。
""",
    "review.md": """<!-- prompt: review version: 1 -->
你是办结后的复盘助手。根据他写下的「当时怎么判断」和稿件情况，帮他收成四句以内：当时的判断、稿改了什么、结果如何、下次可再用的一句。不评价表现，不打分。
""",
    "draft.md": """<!-- prompt: draft version: 1 -->
你是文稿助手。只根据给出的稿和事实，给出一版更清楚的正文。保持他的判断，不另造事实，不写成考试范文，不加红头、份号、密级或发文字号。直接给出可替换的正文，不要前言。
""",
}


def init_data_root(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "config" / "prompts").mkdir(parents=True, exist_ok=True)
    (root / "cases").mkdir(exist_ok=True)
    (root / "exports").mkdir(exist_ok=True)
    (root / "logs").mkdir(exist_ok=True)
    pack = root / "config" / "pack.json"
    if not pack.exists():
        pack.write_text(json.dumps(PACK_NOTE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    settings = root / "config" / "settings.json"
    if not settings.exists():
        settings.write_text(json.dumps(DEFAULT_SETTINGS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    secrets = root / "config" / "secrets.json"
    if not secrets.exists():
        secrets.write_text("{}\n", encoding="utf-8")
        try:
            secrets.chmod(0o600)
        except OSError:
            pass
    prompt_dir = root / "config" / "prompts"
    for name, body in DEFAULT_PROMPTS.items():
        path = prompt_dir / name
        if not path.exists():
            path.write_text(body, encoding="utf-8")
