# -*- coding: utf-8 -*-
"""Console navigation / feature profile derived from Hub entitlements."""

from __future__ import annotations

from typing import Any, Mapping

from .catalog import (
    PERM_ORG_KB_USE,
    PERM_ORG_SKILL_MANAGE,
    PERM_ORG_SKILL_PUBLISH,
    PERM_TOOL_USE,
    PERM_TOOL_USE_ALL,
    matches_permission,
)

# Menu ids from console builtinMenu.ts — members only see the product surface.
_MEMBER_NAV_ALLOW: frozenset[str] = frozenset(
    {
        "core.inbox",
        "core.marketplace",
        "core.knowledge-base",
        "core.workspace-group",
        "core.files",
        "core.settings-group",
        "core.models",
        "core.token-usage",
        "core.changelog",
    },
)

_OPERATOR_EXTRA: frozenset[str] = frozenset(
    {
        "core.agents",
        "core.skill-pool",
        "core.security",
    },
)


def build_console_profile(
    entitlements: Mapping[str, Any],
    *,
    username: str = "",
) -> dict[str, Any]:
    """Attach nav + feature flags for Console rendering (not a gate for writes)."""
    perms = set(entitlements.get("permissions") or [])
    is_admin = bool(entitlements.get("is_hub_admin"))
    admin_org_ids = [
        str(oid).strip()
        for oid in (entitlements.get("admin_org_ids") or [])
        if str(oid or "").strip()
    ]
    org_ids = [
        str(oid).strip()
        for oid in (entitlements.get("org_ids") or [])
        if str(oid or "").strip()
    ]
    is_org_admin = bool(admin_org_ids)
    can_publish = is_admin or matches_permission(perms, PERM_ORG_SKILL_PUBLISH)
    can_manage = (
        is_admin
        or is_org_admin
        or (
            matches_permission(perms, PERM_ORG_SKILL_MANAGE) and bool(org_ids)
        )
    )
    can_rbac = is_admin or "*" in perms or "rbac:manage" in perms
    can_org_rbac = is_admin or is_org_admin
    can_kb_use = is_admin or matches_permission(perms, PERM_ORG_KB_USE)
    can_kb_write = (
        is_admin or "org_kb:write" in perms or "org_kb:manage" in perms
    )
    can_kb_manage = is_admin or "org_kb:manage" in perms or "*" in perms
    has_tool_wildcard = is_admin or matches_permission(
        perms,
        PERM_TOOL_USE_ALL,
    ) or matches_permission(perms, PERM_TOOL_USE)
    # Customer-like: no KB + no tool wildcard (e.g. bank_taizhou).
    is_restricted_customer = (
        not is_admin
        and not can_kb_use
        and not has_tool_wildcard
        and not is_org_admin
    )

    nav_hide: list[str] = []
    if not can_kb_use:
        nav_hide.append("core.knowledge-base")
    if is_restricted_customer:
        # Customer experience: chat + marketplace + settings; hide workspace ops.
        nav_hide.extend(
            [
                "core.workspace-group",
                "core.files",
                "core.agents",
                "core.skill-pool",
                "core.security",
            ],
        )

    if is_admin or can_rbac:
        nav_mode = "admin"
        nav_show: list[str] | None = None  # None = show all builtin items
    elif can_manage or is_org_admin:
        nav_mode = "operator"
        nav_show = sorted(
            (_MEMBER_NAV_ALLOW | _OPERATOR_EXTRA) - set(nav_hide),
        )
    else:
        nav_mode = "member"
        nav_show = sorted(_MEMBER_NAV_ALLOW - set(nav_hide))

    from ..authz.policy import skill_source_org_ids

    skill_source_access = bool(
        is_admin or (set(org_ids) & set(skill_source_org_ids())),
    )

    features = {
        "org_skill_publish": can_publish,
        "org_skill_manage": can_manage,
        "org_kb_use": can_kb_use,
        "org_kb_write": can_kb_write,
        "org_kb_manage": can_kb_manage,
        "hub_governance": can_rbac or is_admin,
        "org_governance": can_org_rbac,
        "advanced_workspace": is_admin or can_manage,
        "platform_visibility": is_admin,
        "restricted_customer": is_restricted_customer,
        # Download / inspect skill package internals (huiyin ∪ Hub admin).
        "skill_source_access": skill_source_access,
    }

    return {
        **dict(entitlements),
        "username": username or entitlements.get("username") or "",
        "nav": {
            "mode": nav_mode,
            "show": nav_show,
            "hide": sorted(set(nav_hide)),
            "advanced_collapsed": nav_mode == "member",
        },
        "features": features,
    }
