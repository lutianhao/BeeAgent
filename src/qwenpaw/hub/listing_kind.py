# -*- coding: utf-8 -*-
"""Shelf listing_kind for org skills (personal / org / org_official / platform)."""

from __future__ import annotations

from .skill_visibility import (
    VIS_ORG,
    VIS_PERSONAL,
    VIS_PLATFORM,
    is_platform_visibility,
    normalize_visibility,
)

LISTING_PERSONAL = "personal"
LISTING_ORG = "org"
LISTING_ORG_OFFICIAL = "org_official"
LISTING_PLATFORM_OFFICIAL = "platform_official"

ACCEPTED_LISTING_KINDS = frozenset(
    {
        LISTING_PERSONAL,
        LISTING_ORG,
        LISTING_ORG_OFFICIAL,
        LISTING_PLATFORM_OFFICIAL,
        # Legacy alias accepted on read/write normalize.
        "platform",
    },
)


def normalize_listing_kind(raw: str | None, *, default: str = LISTING_ORG) -> str:
    value = (raw or "").strip().lower()
    if not value:
        return default
    if value == "platform":
        return LISTING_PLATFORM_OFFICIAL
    if value not in ACCEPTED_LISTING_KINDS:
        raise ValueError(
            "listing_kind 只能是 personal、org、org_official 或 platform_official",
        )
    return value


def default_listing_kind(visibility: str | None) -> str:
    """Derive listing_kind from visibility when caller does not set one."""
    try:
        vis = normalize_visibility(visibility, default=VIS_ORG)
    except ValueError:
        vis = VIS_ORG
    if vis == VIS_PERSONAL:
        return LISTING_PERSONAL
    if is_platform_visibility(vis) or vis == VIS_PLATFORM:
        return LISTING_PLATFORM_OFFICIAL
    return LISTING_ORG


def resolve_write_listing_kind(
    raw: str | None,
    *,
    visibility: str,
    can_mark_org_official: bool,
    can_mark_platform_official: bool,
) -> str:
    """Normalize listing_kind for publish/ops with role gates."""
    if raw is None or str(raw).strip() == "":
        kind = default_listing_kind(visibility)
    else:
        kind = normalize_listing_kind(raw)
    # Keep kind coherent with visibility.
    try:
        vis = normalize_visibility(visibility, default=VIS_ORG)
    except ValueError:
        vis = VIS_ORG
    if vis == VIS_PERSONAL:
        return LISTING_PERSONAL
    if is_platform_visibility(vis) or vis == VIS_PLATFORM:
        if not can_mark_platform_official:
            # Non-admin writers should not reach platform visibility; coerce.
            return LISTING_ORG
        return LISTING_PLATFORM_OFFICIAL
    # visibility=org
    if kind == LISTING_PLATFORM_OFFICIAL:
        kind = LISTING_ORG_OFFICIAL if can_mark_org_official else LISTING_ORG
    if kind == LISTING_ORG_OFFICIAL and not can_mark_org_official:
        return LISTING_ORG
    if kind == LISTING_PERSONAL:
        return LISTING_ORG
    return kind
