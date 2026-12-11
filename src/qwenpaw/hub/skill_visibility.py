# -*- coding: utf-8 -*-
"""Organization skill visibility helpers.

Canonical values: ``personal`` / ``org`` / ``platform``.
Legacy ``public`` is accepted as an alias of ``platform`` and migrated on write.
"""

from __future__ import annotations

VIS_PERSONAL = "personal"
VIS_ORG = "org"
VIS_PLATFORM = "platform"
LEGACY_PUBLIC = "public"

CANONICAL_VISIBILITIES = frozenset({VIS_PERSONAL, VIS_ORG, VIS_PLATFORM})
# Values accepted on input (including legacy).
ACCEPTED_VISIBILITIES = frozenset(
    {VIS_PERSONAL, VIS_ORG, VIS_PLATFORM, LEGACY_PUBLIC},
)


def normalize_visibility(
    raw: str | None,
    *,
    default: str = VIS_PERSONAL,
) -> str:
    """Return canonical visibility; map ``public`` → ``platform``."""
    value = (raw if raw is not None else default) or default
    value = str(value).strip().lower()
    if value == LEGACY_PUBLIC:
        return VIS_PLATFORM
    if value in CANONICAL_VISIBILITIES:
        return value
    raise ValueError("visibility 只能是 personal、org 或 platform")


def coerce_visibility_for_writer(
    raw: str | None,
    *,
    is_hub_admin: bool,
    default: str = VIS_ORG,
) -> str:
    """Normalize and force non-admin ``platform`` down to ``org``."""
    value = normalize_visibility(raw, default=default)
    if value == VIS_PLATFORM and not is_hub_admin:
        return VIS_ORG
    return value


def is_platform_visibility(raw: str | None) -> bool:
    value = str(raw or "").strip().lower()
    return value in {VIS_PLATFORM, LEGACY_PUBLIC}


def sql_platform_visibility_clause(column: str = "visibility") -> str:
    """SQL fragment matching both canonical and legacy platform values."""
    return f"({column} = 'platform' OR {column} = 'public')"
