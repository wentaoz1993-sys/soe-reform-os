"""One model router. Sensitive or unmarked material never leaves for a cloud endpoint.

The HTTP call is the last step. A blocked decision returns before http_post / http_get.
A local failure is returned as a local failure. This module does not try another endpoint.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import httpx

from .models import Case, Material
from .netguard import is_local_base_url, validate_base_url
from .prompts import load_prompt
from .sensitivity import effective_sensitivity
from .settings_store import load_settings, secret_value

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".json", ".xml", ".html", ".htm", ".log"}


class AiConnectionError(Exception):
    pass


@dataclass
class AiResult:
    ok: bool
    blocked: bool
    reason: str
    message: str
    text: str = ""
    endpoint_id: str = ""
    kind: str = ""
    model: str = ""
    base_url: str = ""
    effective: str = ""
    prompt_ref: str = ""
    prompt_snapshot: str = ""
    called: bool = False
    material_ids: list[str] = field(default_factory=list)


def http_post(url: str, payload: dict, headers: dict, timeout: float = 90) -> dict:
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError as exc:
        raise AiConnectionError("connection failed") from exc


def http_get(url: str, headers: dict, timeout: float = 10) -> dict:
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError as exc:
        raise AiConnectionError("connection failed") from exc


def _join(base: str, suffix: str) -> str:
    return base.rstrip("/") + "/" + suffix.lstrip("/")


def _headers(root: Path, endpoint: dict) -> dict:
    headers = {"Content-Type": "application/json"}
    key = secret_value(root, endpoint)
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _pick(settings: dict, kind: str, endpoint_id: str | None) -> tuple[dict | None, str]:
    endpoints = settings.get("endpoints") or []
    if endpoint_id:
        chosen = next((item for item in endpoints if item["id"] == endpoint_id), None)
        if chosen is None:
            return None, "no_endpoint"
        if chosen["kind"] != kind:
            return None, "kind_mismatch"
        if not chosen["enabled"]:
            return None, "disabled"
        return chosen, ""
    enabled = [item for item in endpoints if item["kind"] == kind and item["enabled"]]
    if not enabled:
        return None, "none"
    return enabled[0], ""


def _billing_block(endpoint: dict) -> str | None:
    billing = endpoint.get("billing")
    if billing == "free":
        return None
    if billing == "approved_paid" and endpoint.get("approved_at"):
        return None
    return "billing_unknown"


def _message(reason: str, endpoint: dict | None = None) -> str:
    if reason == "cloud_off":
        return "云端未开启。当前只会使用本机模型。"
    if reason == "cloud_unconfirmed":
        return "走云端需要你这次单独确认。没有调用。"
    if reason == "sensitive":
        return "这份案件或附件已标为敏感（或尚未标明是否敏感），已拦截，没有发到云端。"
    if reason == "billing_unknown":
        return "这个接口可能产生费用，还没有你的批准，没有调用。"
    if reason == "no_local":
        return "没有已启用的本机接口。没有改走云端。"
    if reason == "no_model":
        return "本机模型还没有填写模型名。没有改走云端。"
    if reason == "local_url":
        return "本机接口地址不是本机或局域网地址。没有把内容送出去，也没有改走云端。"
    if reason == "no_cloud":
        return "没有已启用的云端接口。没有调用。"
    if reason == "kind_mismatch":
        return "所选接口和这次要走的路径不一致。没有调用。"
    if reason == "disabled":
        return "这个接口没有启用。没有调用。"
    if reason == "local_down":
        base = (endpoint or {}).get("base_url") or "本机地址"
        model = (endpoint or {}).get("model") or "未填模型名"
        return f"本机模型没连上（{base} / {model}）。没有改走云端。"
    if reason == "cloud_down":
        return "云端接口没有连上。没有改走其他接口。"
    if reason == "empty":
        return "模型没有返回文字。"
    return "没有调用。"


def decide(
    *,
    settings: dict,
    case_sensitivity: str,
    material_overrides: list[str | None],
    use_cloud: bool,
    cloud_confirmed: bool,
    endpoint_id: str | None,
) -> tuple[dict | None, str, str]:
    """Return (endpoint, reason, effective). reason is empty when the call may proceed."""
    effective = effective_sensitivity(case_sensitivity, material_overrides)
    if use_cloud:
        if not settings.get("cloud_enabled"):
            return None, "cloud_off", effective
        if not cloud_confirmed:
            return None, "cloud_unconfirmed", effective
        if effective != "non_sensitive":
            return None, "sensitive", effective
        endpoint, why = _pick(settings, "cloud", endpoint_id)
        if endpoint is None:
            return None, {"none": "no_cloud", "no_endpoint": "no_cloud"}.get(why, why), effective
        billing = _billing_block(endpoint)
        if billing:
            return endpoint, billing, effective
        try:
            validate_base_url(endpoint.get("base_url") or "")
        except ValueError:
            return endpoint, "cloud_down", effective
        return endpoint, "", effective

    endpoint, why = _pick(settings, "local", endpoint_id)
    if endpoint is None:
        reason = "no_local" if why in {"none", "no_endpoint"} else why
        return None, reason, effective
    if not (endpoint.get("model") or "").strip():
        return endpoint, "no_model", effective
    if not is_local_base_url(endpoint.get("base_url") or ""):
        return endpoint, "local_url", effective
    billing = _billing_block(endpoint)
    if billing:
        return endpoint, billing, effective
    return endpoint, "", effective


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n（已截断）"


def build_context(
    *,
    case: Case,
    materials: list[tuple[Material, Path | None]],
    draft_text: str,
    user_input: str,
    purpose: str,
) -> str:
    labels = {"ask": "他的追问", "rehearse": "预演情景", "review": "当时怎么判断", "draft": "改稿要求"}
    parts = [f"案件：{case.title}"]
    if case.facts:
        parts.append("事实：\n" + _clip(case.facts, 8000))
    if case.judgment:
        parts.append("判断笔记：\n" + _clip(case.judgment, 4000))
    if draft_text.strip():
        parts.append("当前稿：\n" + _clip(draft_text, 20000))
    for material, path in materials:
        if path is not None and path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            content = path.read_text(encoding="utf-8", errors="replace")
            parts.append(f"材料《{material.filename}》：\n" + _clip(content, 12000))
        else:
            parts.append(f"材料《{material.filename}》不是纯文本，未读取正文。")
    parts.append(f"{labels.get(purpose, '说明')}：\n{(user_input or '').strip() or '请直接看上面的内容。'}")
    message = "\n\n".join(parts)
    return _clip(message, 50000)


def _extract_text(payload: dict) -> str:
    choices = payload.get("choices") or []
    if not choices:
        return ""
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        bits = []
        for item in content:
            if isinstance(item, str):
                bits.append(item)
            elif isinstance(item, dict):
                bits.append(str(item.get("text") or ""))
        return "\n".join(bit for bit in bits if bit).strip()
    return ""


def run_completion(
    *,
    root: Path,
    case: Case,
    materials: list[tuple[Material, Path | None]],
    draft_text: str,
    user_input: str,
    purpose: str,
    use_cloud: bool,
    cloud_confirmed: bool,
    endpoint_id: str | None,
) -> AiResult:
    settings = load_settings(root)
    overrides = [item.sensitivity_override for item, _path in materials]
    endpoint, reason, effective = decide(
        settings=settings,
        case_sensitivity=case.sensitivity,
        material_overrides=overrides,
        use_cloud=use_cloud,
        cloud_confirmed=cloud_confirmed,
        endpoint_id=endpoint_id,
    )
    material_ids = [item.id for item, _path in materials]
    prompt_ref, prompt_snapshot = load_prompt(root, purpose)
    base = {
        "effective": effective,
        "material_ids": material_ids,
        "prompt_ref": prompt_ref,
        "prompt_snapshot": prompt_snapshot,
        "endpoint_id": (endpoint or {}).get("id", ""),
        "kind": (endpoint or {}).get("kind", ""),
        "model": (endpoint or {}).get("model", ""),
        "base_url": (endpoint or {}).get("base_url", ""),
    }
    if reason:
        return AiResult(ok=False, blocked=True, reason=reason, message=_message(reason, endpoint), called=False, **base)
    assert endpoint is not None
    context = build_context(
        case=case,
        materials=materials,
        draft_text=draft_text,
        user_input=user_input,
        purpose=purpose,
    )
    url = _join(endpoint["base_url"], "chat/completions")
    payload = {
        "model": endpoint["model"],
        "messages": [
            {"role": "system", "content": prompt_snapshot},
            {"role": "user", "content": context},
        ],
        "temperature": 0.3,
    }
    try:
        data = http_post(url, payload, _headers(root, endpoint))
    except AiConnectionError:
        down = "local_down" if endpoint["kind"] == "local" else "cloud_down"
        return AiResult(ok=False, blocked=False, reason=down, message=_message(down, endpoint), called=True, **base)
    text = _extract_text(data if isinstance(data, dict) else {})
    if not text:
        return AiResult(ok=False, blocked=False, reason="empty", message=_message("empty", endpoint), called=True, **base)
    return AiResult(
        ok=True,
        blocked=False,
        reason="",
        message="",
        text=text,
        called=True,
        **base,
    )


def probe_endpoint(root: Path, endpoint_id: str | None) -> AiResult:
    settings = load_settings(root)
    endpoint, why = _pick(settings, "local", endpoint_id)
    use_cloud = False
    if endpoint is None and endpoint_id:
        chosen = next((item for item in settings["endpoints"] if item["id"] == endpoint_id), None)
        if chosen and chosen["kind"] == "cloud":
            use_cloud = True
            endpoint = chosen
            why = ""
    if use_cloud:
        if not settings.get("cloud_enabled"):
            return AiResult(False, True, "cloud_off", _message("cloud_off"), effective="non_sensitive")
        if endpoint is None or not endpoint.get("enabled"):
            return AiResult(False, True, "no_cloud", _message("no_cloud"), effective="non_sensitive")
    elif endpoint is None:
        reason = "no_local" if why in {"none", "no_endpoint"} else why
        return AiResult(False, True, reason, _message(reason), effective="")
    assert endpoint is not None
    if _billing_block(endpoint):
        return AiResult(
            False,
            True,
            "billing_unknown",
            _message("billing_unknown"),
            endpoint_id=endpoint["id"],
            kind=endpoint["kind"],
            model=endpoint.get("model") or "",
            base_url=endpoint.get("base_url") or "",
        )
    if endpoint["kind"] == "local" and not is_local_base_url(endpoint.get("base_url") or ""):
        return AiResult(False, True, "local_url", _message("local_url"), endpoint_id=endpoint["id"], kind="local")
    if endpoint["kind"] == "cloud":
        try:
            validate_base_url(endpoint.get("base_url") or "")
        except ValueError:
            return AiResult(False, True, "cloud_down", _message("cloud_down"), endpoint_id=endpoint["id"], kind="cloud")
    url = _join(endpoint["base_url"], "models")
    try:
        http_get(url, _headers(root, endpoint))
    except AiConnectionError:
        down = "local_down" if endpoint["kind"] == "local" else "cloud_down"
        return AiResult(
            False,
            False,
            down,
            _message(down, endpoint),
            endpoint_id=endpoint["id"],
            kind=endpoint["kind"],
            model=endpoint.get("model") or "",
            base_url=endpoint.get("base_url") or "",
            called=True,
        )
    return AiResult(
        True,
        False,
        "",
        f"已连上 {endpoint['base_url']}。",
        endpoint_id=endpoint["id"],
        kind=endpoint["kind"],
        model=endpoint.get("model") or "",
        base_url=endpoint.get("base_url") or "",
        called=True,
    )
