# -*- coding: utf-8 -*-
"""Unified Hub authorization decisions.

BeeAgent uses a layered model:

1. **Capability (RBAC role)** — what class of actions the principal may attempt
   (e.g. ``org_skill:publish``, ``org_skill:manage``).
2. **Org scope** — organization membership / org-admin role bound manage and
   governance to specific ``org_id`` values (not Hub-global).
3. **Ownership / resource relation** — whether the principal owns *this*
   listing (``owner_user_id``).
4. **Personal install state** — install / upgrade / uninstall / pin apply to
   the caller's own install row.

Hub admin (``is_admin`` / ``*``) is break-glass and may do everything, with
actions still attributed to the admin principal in audit logs.

``share`` for org skills: owner (with publish) or org-scoped manage may produce
an in-org share payload. Only Hub admin may promote visibility to ``platform``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

from ..feature_flags import org_scoped_admin_enabled
from ..listing_kind import (
    LISTING_ORG_OFFICIAL,
    LISTING_PLATFORM_OFFICIAL,
    resolve_write_listing_kind,
)
from ..skill_visibility import (
    VIS_PLATFORM,
    coerce_visibility_for_writer,
    is_platform_visibility,
    normalize_visibility,
)
from ..rbac.catalog import (
    PERM_ORG_KB_MANAGE,
    PERM_ORG_KB_USE,
    PERM_ORG_KB_WRITE,
    PERM_ORG_SKILL_MANAGE,
    PERM_ORG_SKILL_PUBLISH,
    matches_permission,
)


@dataclass(frozen=True)
class AuthzContext:
    """Resolved caller for a single request."""

    user_id: str
    is_admin: bool
    permissions: frozenset[str]
    org_ids: frozenset[str] = field(default_factory=frozenset)
    admin_org_ids: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def from_entitlements(
        cls,
        *,
        user_id: str,
        is_admin: bool,
        entitlements: Mapping[str, Any] | None,
        org_ids: list[str] | None = None,
        admin_org_ids: list[str] | None = None,
    ) -> "AuthzContext":
        ent = entitlements or {}
        perms = set(ent.get("permissions") or [])
        if is_admin:
            perms.add("*")
        resolved_orgs = org_ids
        if resolved_orgs is None:
            resolved_orgs = list(ent.get("org_ids") or [])
        resolved_admin = admin_org_ids
        if resolved_admin is None:
            resolved_admin = list(ent.get("admin_org_ids") or [])
        return cls(
            user_id=str(user_id or ""),
            is_admin=bool(is_admin),
            permissions=frozenset(perms),
            org_ids=frozenset(
                str(oid).strip()
                for oid in resolved_orgs
                if str(oid or "").strip()
            ),
            admin_org_ids=frozenset(
                str(oid).strip()
                for oid in resolved_admin
                if str(oid or "").strip()
            ),
        )

    def has(self, permission: str) -> bool:
        if self.is_admin or "*" in self.permissions:
            return True
        return matches_permission(set(self.permissions), permission)

    def is_org_admin_for(self, org_id: str | None) -> bool:
        if self.is_admin:
            return True
        oid = str(org_id or "").strip()
        return bool(oid) and oid in self.admin_org_ids

    def is_org_member_of(self, org_id: str | None) -> bool:
        if self.is_admin:
            return True
        oid = str(org_id or "").strip()
        return bool(oid) and oid in self.org_ids

    def can_manage_org_skill(self, skill_org_id: str | None) -> bool:
        """Org-scoped manage: Hub admin, org admin, or manage+membership."""
        if self.is_admin or "*" in self.permissions:
            return True
        if not org_scoped_admin_enabled():
            # Rollback: global manage without org intersection.
            return self.has(PERM_ORG_SKILL_MANAGE)
        oid = str(skill_org_id or "").strip()
        if not oid:
            # Unscoped legacy listings: only Hub admin (handled above).
            return False
        if oid in self.admin_org_ids:
            return True
        if self.has(PERM_ORG_SKILL_MANAGE) and oid in self.org_ids:
            return True
        return False

    def can_manage_any_org_skill(self) -> bool:
        """Whether caller has manage power in at least one org (UI mode)."""
        if self.is_admin or "*" in self.permissions:
            return True
        if not org_scoped_admin_enabled():
            return self.has(PERM_ORG_SKILL_MANAGE)
        if self.admin_org_ids:
            return True
        return self.has(PERM_ORG_SKILL_MANAGE) and bool(self.org_ids)

    def can_mark_org_official(self, skill_org_id: str | None = None) -> bool:
        """Org admin (or Hub admin) may mark org_official listings."""
        if self.is_admin or "*" in self.permissions:
            return True
        oid = str(skill_org_id or "").strip()
        if oid:
            return oid in self.admin_org_ids
        return bool(self.admin_org_ids)

    def can_manage_org_rbac(self, org_id: str | None) -> bool:
        """Org admin (or Hub admin) may manage RBAC for members of that org."""
        if self.is_admin or "*" in self.permissions:
            return True
        oid = str(org_id or "").strip()
        if not oid or oid not in self.admin_org_ids:
            return False
        # Org admin implies scoped rbac:manage for that org.
        return True

    def can_set_platform_visibility(self) -> bool:
        return bool(self.is_admin or "*" in self.permissions)


class OrgSkillAction(str, Enum):
    """Object actions on organization skill listings / installs."""

    LIST = "list"
    VIEW = "view"
    PUBLISH_NEW = "publish_new"
    UPDATE_VERSION = "update_version"
    DELIST = "delist"
    RELIST = "relist"
    FEATURE = "feature"
    RETAG = "retag"
    DELETE_LISTING = "delete_listing"
    INSTALL = "install"
    UPGRADE = "upgrade"
    UNINSTALL = "uninstall"
    PIN = "pin"
    SHARE = "share"


def _is_owner(ctx: AuthzContext, owner_user_id: str | None) -> bool:
    return bool(owner_user_id) and ctx.user_id == str(owner_user_id)


def org_skill_allowed(
    ctx: AuthzContext,
    action: OrgSkillAction,
    *,
    owner_user_id: str | None = None,
    installed: bool = False,
    skill_org_id: str | None = None,
) -> bool:
    """Return whether ``ctx`` may perform ``action`` on an org skill.

    Ownership is required for listing mutations when the caller lacks
    org-scoped manage. Install-scoped actions only need a logged-in member.
    """
    if not ctx.user_id and not ctx.is_admin:
        return False
    if ctx.is_admin or "*" in ctx.permissions:
        return True

    can_publish = ctx.has(PERM_ORG_SKILL_PUBLISH)
    can_manage = ctx.can_manage_org_skill(skill_org_id)
    owner = _is_owner(ctx, owner_user_id)

    if action in {OrgSkillAction.LIST, OrgSkillAction.VIEW}:
        return True

    if action is OrgSkillAction.PUBLISH_NEW:
        return can_publish

    if action is OrgSkillAction.UPDATE_VERSION:
        return owner and can_publish

    if action in {OrgSkillAction.DELIST, OrgSkillAction.RELIST}:
        return (owner and can_publish) or can_manage

    if action in {OrgSkillAction.FEATURE, OrgSkillAction.RETAG}:
        return can_manage

    if action is OrgSkillAction.DELETE_LISTING:
        return (owner and can_publish) or can_manage

    if action in {
        OrgSkillAction.INSTALL,
        OrgSkillAction.UPGRADE,
        OrgSkillAction.UNINSTALL,
        OrgSkillAction.PIN,
    }:
        _ = installed
        return True

    if action is OrgSkillAction.SHARE:
        return (owner and can_publish) or can_manage

    return False


def org_skill_ops_allowed(
    ctx: AuthzContext,
    *,
    owner_user_id: str | None,
    category: str | None = None,
    featured: bool | None = None,
    status: str | None = None,
    visibility: str | None = None,
    listing_kind: str | None = None,
    skill_org_id: str | None = None,
) -> tuple[bool, str]:
    """Authorize a PATCH ops payload. Owners may delist/relist/visibility only."""
    touching_manage = (
        featured is not None
        or category is not None
        or listing_kind is not None
    )
    touching_owner_ops = status is not None or visibility is not None
    if not touching_manage and not touching_owner_ops:
        return False, "无有效运营字段"

    if featured is not None or category is not None or listing_kind is not None:
        if not org_skill_allowed(
            ctx,
            OrgSkillAction.FEATURE,
            skill_org_id=skill_org_id,
        ) and not org_skill_allowed(
            ctx,
            OrgSkillAction.RETAG,
            skill_org_id=skill_org_id,
        ):
            return False, "缺少本组织管理权限（精选/分类/官方标记）"

    if listing_kind is not None:
        try:
            kind = resolve_write_listing_kind(
                listing_kind,
                visibility=visibility or "org",
                can_mark_org_official=ctx.can_mark_org_official(skill_org_id),
                can_mark_platform_official=ctx.can_set_platform_visibility(),
            )
        except ValueError as exc:
            return False, str(exc)
        if kind == LISTING_ORG_OFFICIAL and not ctx.can_mark_org_official(
            skill_org_id,
        ):
            return False, "仅组织管理员可将技能标为组织官方"
        if kind == LISTING_PLATFORM_OFFICIAL and not ctx.can_set_platform_visibility():
            return False, "仅平台超管可将技能标为平台官方"

    if status is not None:
        action = (
            OrgSkillAction.RELIST
            if str(status).strip().lower() == "active"
            else OrgSkillAction.DELIST
        )
        if not org_skill_allowed(
            ctx,
            action,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ):
            return False, "无权下架/重新上架该技能"

    if visibility is not None:
        try:
            wanted = normalize_visibility(visibility, default=VIS_PLATFORM)
        except ValueError as exc:
            return False, str(exc)
        if wanted == VIS_PLATFORM and not ctx.can_set_platform_visibility():
            return False, "仅平台超管可将技能设为全平台可见（platform）"
        if not org_skill_allowed(
            ctx,
            OrgSkillAction.DELIST,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ) and not org_skill_allowed(
            ctx,
            OrgSkillAction.RETAG,
            skill_org_id=skill_org_id,
        ):
            return False, "无权修改可见性"
    return True, ""


def resolve_write_visibility(
    raw: str | None,
    *,
    ctx: AuthzContext,
    default: str = "org",
) -> str:
    """Normalize visibility for publish/ops; non-admin platform → org."""
    return coerce_visibility_for_writer(
        raw,
        is_hub_admin=ctx.can_set_platform_visibility(),
        default=default,
    )


def resolve_write_listing(
    raw: str | None,
    *,
    ctx: AuthzContext,
    visibility: str,
    skill_org_id: str | None = None,
) -> str:
    """Normalize listing_kind for publish/ops with org-admin gates."""
    return resolve_write_listing_kind(
        raw,
        visibility=visibility,
        can_mark_org_official=ctx.can_mark_org_official(skill_org_id),
        can_mark_platform_official=ctx.can_set_platform_visibility(),
    )


def org_skill_capabilities(
    ctx: AuthzContext,
    *,
    owner_user_id: str | None,
    installed: bool = False,
    update_available: bool = False,
    skill_org_id: str | None = None,
    visibility: str | None = None,
) -> dict[str, bool]:
    """UI-facing capability flags for one catalog row."""
    owner = _is_owner(ctx, owner_user_id)
    vis = str(visibility or "")
    return {
        "is_owner": owner,
        "is_admin": ctx.is_admin,
        "is_org_admin": bool(
            skill_org_id and skill_org_id in ctx.admin_org_ids,
        ),
        "can_publish_new": org_skill_allowed(ctx, OrgSkillAction.PUBLISH_NEW),
        "can_update_version": org_skill_allowed(
            ctx,
            OrgSkillAction.UPDATE_VERSION,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ),
        "can_delist": org_skill_allowed(
            ctx,
            OrgSkillAction.DELIST,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ),
        "can_relist": org_skill_allowed(
            ctx,
            OrgSkillAction.RELIST,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ),
        "can_feature": org_skill_allowed(
            ctx,
            OrgSkillAction.FEATURE,
            skill_org_id=skill_org_id,
        ),
        "can_retag": org_skill_allowed(
            ctx,
            OrgSkillAction.RETAG,
            skill_org_id=skill_org_id,
        ),
        "can_delete_listing": org_skill_allowed(
            ctx,
            OrgSkillAction.DELETE_LISTING,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ),
        "can_install": org_skill_allowed(ctx, OrgSkillAction.INSTALL)
        and not installed,
        "can_upgrade": org_skill_allowed(ctx, OrgSkillAction.UPGRADE)
        and installed
        and update_available,
        "can_uninstall": org_skill_allowed(
            ctx,
            OrgSkillAction.UNINSTALL,
            installed=installed,
        )
        and installed,
        "can_pin": org_skill_allowed(ctx, OrgSkillAction.PIN, installed=installed)
        and installed,
        "can_share": org_skill_allowed(
            ctx,
            OrgSkillAction.SHARE,
            owner_user_id=owner_user_id,
            skill_org_id=skill_org_id,
        ),
        "can_set_platform_visibility": ctx.can_set_platform_visibility(),
        "can_mark_org_official": ctx.can_mark_org_official(skill_org_id),
        "is_platform_visibility": is_platform_visibility(vis),
    }


class OrgKbAction(str, Enum):
    """Object actions on organization knowledge bases."""

    LIST = "list"
    SEARCH = "search"
    CREATE = "create"
    WRITE_DOC = "write_doc"
    DELETE_DOC = "delete_doc"
    MANAGE = "manage"
    EXPORT = "export"
    EXPORT_ALL = "export_all"


def org_kb_allowed(
    ctx: AuthzContext,
    action: OrgKbAction,
    *,
    kb_org_id: str | None = None,
    kb_visibility: str | None = None,
    kb_created_by: str | None = None,
) -> bool:
    """Capability + resource-scope checks for org KB.

    Customer ACL (customer_key) is applied separately in the service layer.
    When ``kb_org_id`` / visibility are provided, enforce tenant boundaries.
    """
    if not ctx.user_id and not ctx.is_admin:
        return False
    if ctx.is_admin or "*" in ctx.permissions:
        return True

    vis = str(kb_visibility or "").strip().lower()
    if vis == "public":
        vis = "platform"
    oid = str(kb_org_id or "").strip()

    # Personal libraries: creator only (non-admin).
    if vis == "personal":
        if str(kb_created_by or "") != ctx.user_id:
            return False
    # Org-scoped libraries require membership (empty org_id = platform/hub share).
    elif oid and not ctx.is_org_member_of(oid) and not ctx.is_org_admin_for(oid):
        return False

    if action in {OrgKbAction.LIST, OrgKbAction.SEARCH, OrgKbAction.EXPORT}:
        return ctx.has(PERM_ORG_KB_USE)
    if action in {OrgKbAction.CREATE, OrgKbAction.WRITE_DOC, OrgKbAction.DELETE_DOC}:
        return ctx.has(PERM_ORG_KB_WRITE) or ctx.has(PERM_ORG_KB_MANAGE)
    if action in {OrgKbAction.MANAGE, OrgKbAction.EXPORT_ALL}:
        if oid:
            return ctx.is_org_admin_for(oid) or ctx.has(PERM_ORG_KB_MANAGE)
        # Platform/shared seeds: only hub-level manage (or personal owner above).
        if vis == "personal":
            return ctx.has(PERM_ORG_KB_MANAGE) or ctx.has(PERM_ORG_KB_WRITE)
        return ctx.has(PERM_ORG_KB_MANAGE)
    return False


def org_kb_bypass_customer_acl(ctx: AuthzContext) -> bool:
    return ctx.is_admin or ctx.has(PERM_ORG_KB_MANAGE)


__all__ = [
    "AuthzContext",
    "OrgKbAction",
    "OrgSkillAction",
    "org_kb_allowed",
    "org_kb_bypass_customer_acl",
    "org_skill_allowed",
    "org_skill_capabilities",
    "org_skill_ops_allowed",
    "resolve_write_listing",
    "resolve_write_visibility",
]
