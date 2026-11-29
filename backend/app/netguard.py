"""Address checks for model endpoints. No HTTP happens here."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

_RFC1918 = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)
_ULA = ipaddress.ip_network("fc00::/7")


def _local_ip(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if address.is_loopback:
        return True
    if address.is_link_local or address.is_multicast or address.is_reserved or address.is_unspecified:
        return False
    if isinstance(address, ipaddress.IPv4Address):
        return any(address in network for network in _RFC1918)
    if isinstance(address, ipaddress.IPv6Address):
        return address in _ULA
    return False


def validate_base_url(url: str) -> None:
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("接口地址只接受 http 或 https。")
    if parsed.username or parsed.password:
        raise ValueError("不要把密钥写在地址里。")
    if not parsed.hostname:
        raise ValueError("接口地址不完整。")


def is_local_base_url(url: str) -> bool:
    try:
        validate_base_url(url)
    except ValueError:
        return False
    host = urlparse(url.strip()).hostname or ""
    return _local_ip(host)


def validate_endpoint_shape(endpoint: dict) -> None:
    if endpoint.get("kind") not in ("local", "cloud"):
        raise ValueError("接口类型只能是本机或云端。")
    if endpoint.get("billing") not in ("unknown", "free", "approved_paid"):
        raise ValueError("计费标记不正确。")
    base_url = (endpoint.get("base_url") or "").strip()
    if endpoint.get("enabled") and not base_url:
        raise ValueError("启用的接口要有地址。")
    if base_url:
        validate_base_url(base_url)
    if endpoint.get("kind") == "local" and base_url and not is_local_base_url(base_url):
        raise ValueError("本机接口必须填写本机或局域网地址，不能填写公网地址。")
    if endpoint.get("enabled") and endpoint.get("billing") == "unknown":
        raise ValueError("还没确认是否收费的接口不能启用。")
    if endpoint.get("billing") == "approved_paid" and not endpoint.get("approved_at"):
        raise ValueError("付费接口还没有批准。")
    if endpoint.get("enabled") and endpoint.get("billing") == "approved_paid" and not endpoint.get("approved_at"):
        raise ValueError("付费接口还没有批准，不能启用。")
