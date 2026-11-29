"""settings.json holds preferences. API keys live only in secrets.json."""

from __future__ import annotations

import json
from pathlib import Path

from .pack import DEFAULT_SETTINGS
from .paths import is_within, inside_repo

BILLING = {"unknown", "free", "approved_paid"}
KINDS = {"local", "cloud"}


class SettingsError(ValueError):
    pass


def _settings_path(root: Path) -> Path:
    return root / "config" / "settings.json"


def _secrets_path(root: Path) -> Path:
    return root / "config" / "secrets.json"


def load_settings(root: Path) -> dict:
    path = _settings_path(root)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SettingsError("配置文件读不了。") from exc
    if not isinstance(raw, dict):
        raise SettingsError("配置文件格式不对。")
    endpoints = []
    for item in raw.get("endpoints") or []:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind") if item.get("kind") in KINDS else "local"
        billing = item.get("billing") if item.get("billing") in BILLING else "unknown"
        endpoints.append(
            {
                "id": str(item.get("id") or "").strip(),
                "kind": kind,
                "base_url": str(item.get("base_url") or "").strip(),
                "model": str(item.get("model") or "").strip(),
                "api_key_ref": str(item.get("api_key_ref") or "").strip(),
                "billing": billing,
                "enabled": bool(item.get("enabled")),
                "approved_at": item.get("approved_at") or None,
                "approved_note": str(item.get("approved_note") or ""),
            }
        )
    roots = []
    for entry in raw.get("import_roots") or []:
        text = str(entry).strip()
        if text:
            roots.append(text)
    last = raw.get("last_draft_id")
    return {
        "pack_version": 1,
        "import_roots": roots,
        "cloud_enabled": bool(raw.get("cloud_enabled")),
        "last_draft_id": str(last) if last else None,
        "endpoints": [ep for ep in endpoints if ep["id"]],
    }


def save_settings(root: Path, settings: dict) -> dict:
    normalized = {
        "pack_version": 1,
        "import_roots": list(settings.get("import_roots") or []),
        "cloud_enabled": bool(settings.get("cloud_enabled")),
        "last_draft_id": settings.get("last_draft_id"),
        "endpoints": settings.get("endpoints") or [],
    }
    _settings_path(root).write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return load_settings(root)


def load_secrets(root: Path) -> dict:
    path = _secrets_path(root)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(key): str(value) for key, value in raw.items() if value}


def save_secrets(root: Path, secrets: dict) -> None:
    path = _secrets_path(root)
    path.write_text(json.dumps(secrets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def secret_value(root: Path, endpoint: dict) -> str:
    ref = endpoint.get("api_key_ref") or ""
    if not ref:
        return ""
    return load_secrets(root).get(ref, "")


def public_endpoint(root: Path, endpoint: dict) -> dict:
    ref = endpoint.get("api_key_ref") or ""
    has_key = bool(ref and load_secrets(root).get(ref))
    return {
        "id": endpoint["id"],
        "kind": endpoint["kind"],
        "base_url": endpoint["base_url"],
        "model": endpoint["model"],
        "billing": endpoint["billing"],
        "enabled": endpoint["enabled"],
        "approved_at": endpoint.get("approved_at"),
        "approved_note": endpoint.get("approved_note") or "",
        "has_api_key": has_key,
    }


def public_settings(root: Path) -> dict:
    settings = load_settings(root)
    return {
        "import_roots": settings["import_roots"],
        "cloud_enabled": settings["cloud_enabled"],
        "last_draft_id": settings["last_draft_id"],
        "endpoints": [public_endpoint(root, ep) for ep in settings["endpoints"]],
    }


def set_cloud_enabled(root: Path, enabled: bool) -> dict:
    settings = load_settings(root)
    settings["cloud_enabled"] = bool(enabled)
    save_settings(root, settings)
    return public_settings(root)


def set_last_draft(root: Path, draft_id: str | None) -> None:
    settings = load_settings(root)
    settings["last_draft_id"] = draft_id
    save_settings(root, settings)


def add_import_root(root: Path, raw: str) -> dict:
    path = Path(raw).expanduser()
    if not path.is_dir():
        raise SettingsError("导入目录不存在，或不是文件夹。")
    resolved = path.resolve()
    if resolved == root.resolve() or is_within(root, resolved):
        raise SettingsError("导入目录不能是数据根。")
    if inside_repo(resolved):
        raise SettingsError("导入目录不能放在代码仓库里。")
    settings = load_settings(root)
    text = str(resolved)
    if text not in settings["import_roots"]:
        settings["import_roots"].append(text)
    save_settings(root, settings)
    return public_settings(root)


def remove_import_root(root: Path, raw: str) -> dict:
    settings = load_settings(root)
    target = str(Path(raw).expanduser())
    try:
        resolved = str(Path(raw).expanduser().resolve())
    except OSError:
        resolved = target
    settings["import_roots"] = [item for item in settings["import_roots"] if item not in {raw, target, resolved}]
    save_settings(root, settings)
    return public_settings(root)


def upsert_endpoint(root: Path, payload: dict, endpoint_id: str | None = None) -> dict:
    from .ids import new_id
    from .netguard import validate_endpoint_shape

    settings = load_settings(root)
    if endpoint_id:
        current = next((ep for ep in settings["endpoints"] if ep["id"] == endpoint_id), None)
        if current is None:
            raise SettingsError("没有这个接口。")
    else:
        current = {
            "id": new_id("ep"),
            "kind": "local",
            "base_url": "",
            "model": "",
            "api_key_ref": "",
            "billing": "unknown",
            "enabled": False,
            "approved_at": None,
            "approved_note": "",
        }
    merged = dict(current)
    for key in ("kind", "base_url", "model", "enabled"):
        if key in payload and payload[key] is not None:
            merged[key] = payload[key]
    if "billing" in payload and payload["billing"] is not None:
        if payload["billing"] == "approved_paid" and not merged.get("approved_at"):
            raise SettingsError("付费接口要单独批准，不能直接改成已批准。")
        merged["billing"] = payload["billing"]
        if payload["billing"] != "approved_paid":
            merged["approved_at"] = None
            merged["approved_note"] = ""
    validate_endpoint_shape(merged)
    if endpoint_id:
        settings["endpoints"] = [merged if ep["id"] == endpoint_id else ep for ep in settings["endpoints"]]
    else:
        settings["endpoints"].append(merged)
    save_settings(root, settings)
    return public_endpoint(root, merged)


def approve_endpoint(root: Path, endpoint_id: str, note: str, approved_at: str) -> dict:
    settings = load_settings(root)
    current = next((ep for ep in settings["endpoints"] if ep["id"] == endpoint_id), None)
    if current is None:
        raise SettingsError("没有这个接口。")
    if current["kind"] != "cloud":
        raise SettingsError("本机接口不需要付费批准。")
    current["billing"] = "approved_paid"
    current["approved_at"] = approved_at
    current["approved_note"] = (note or "").strip()[:200]
    save_settings(root, settings)
    return public_endpoint(root, current)


def delete_endpoint(root: Path, endpoint_id: str) -> None:
    settings = load_settings(root)
    if not any(ep["id"] == endpoint_id for ep in settings["endpoints"]):
        raise SettingsError("没有这个接口。")
    settings["endpoints"] = [ep for ep in settings["endpoints"] if ep["id"] != endpoint_id]
    save_settings(root, settings)
    secrets = load_secrets(root)
    if endpoint_id in secrets:
        secrets.pop(endpoint_id, None)
        save_secrets(root, secrets)


def set_endpoint_secret(root: Path, endpoint_id: str, api_key: str) -> dict:
    settings = load_settings(root)
    current = next((ep for ep in settings["endpoints"] if ep["id"] == endpoint_id), None)
    if current is None:
        raise SettingsError("没有这个接口。")
    secrets = load_secrets(root)
    if api_key:
        secrets[endpoint_id] = api_key
        current["api_key_ref"] = endpoint_id
    else:
        secrets.pop(endpoint_id, None)
        secrets.pop(current.get("api_key_ref") or "", None)
        current["api_key_ref"] = ""
    save_secrets(root, secrets)
    save_settings(root, settings)
    return public_endpoint(root, current)


def fresh_settings() -> dict:
    return json.loads(json.dumps(DEFAULT_SETTINGS))
