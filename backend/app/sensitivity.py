"""Effective sensitivity for one model call.

Cloud may run only when the case and every attached material are explicitly
non_sensitive. Unset is treated as sensitive on any cloud path.
"""

from __future__ import annotations


def material_level(case_sensitivity: str, override: str | None) -> str:
    if override in ("sensitive", "non_sensitive"):
        return override
    return case_sensitivity


def effective_sensitivity(case_sensitivity: str, overrides: list[str | None]) -> str:
    levels = [case_sensitivity, *[material_level(case_sensitivity, item) for item in overrides]]
    if levels and all(level == "non_sensitive" for level in levels):
        return "non_sensitive"
    return "sensitive"
