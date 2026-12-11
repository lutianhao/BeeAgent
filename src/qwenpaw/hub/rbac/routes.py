# -*- coding: utf-8 -*-
"""HTTP routes for BeeAgent Hub RBAC extension."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import store
from .catalog import (
    BUILTIN_ROLES,
    OFFICIAL_SKILLS,
    OFFICIAL_TOOLS,
    PERMISSION_LABELS_ZH,
    ROLE_LABELS_ZH,
)
from .console_profile import build_console_profile
from .service import RbacService


class RoleBody(BaseModel):
    role_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    permissions: list[str] = Field(default_factory=list)


class UserRolesBody(BaseModel):
    role_ids: list[str] = Field(default_factory=list)


class UserOverridesBody(BaseModel):
    overrides: list[dict[str, str]] = Field(default_factory=list)


class UserQuotaBody(BaseModel):
    daily_chat_limit: int | None = None
    daily_token_limit: int | None = None
    inherit_org_defaults: bool = True


class OrgDefaultsBody(BaseModel):
    daily_chat_limit: int | None = None
    daily_token_limit: int | None = None
    timezone: str | None = None


def rbac_router(
    rbac: RbacService,
    require_user: Callable,
    require_admin: Callable,
) -> APIRouter:
    router = APIRouter(tags=["beeagent-rbac"])

    def _require_rbac_manage(user) -> Any:
        ent = rbac.entitlements(user.user_id, is_hub_admin=user.is_admin)
        perms = set(ent.get("permissions") or [])
        if user.is_admin or "rbac:manage" in perms or "*" in perms:
            return user
        raise HTTPException(status_code=403, detail="缺少 rbac:manage 权限")

    @router.get("/api/hub/me/entitlements")
    def my_entitlements(user=Depends(require_user)) -> dict[str, Any]:
        return rbac.entitlements(user.user_id, is_hub_admin=user.is_admin)

    @router.get("/api/hub/me/console-profile")
    def my_console_profile(user=Depends(require_user)) -> dict[str, Any]:
        """Session profile for Console nav/feature rendering (not write authz)."""
        ent = rbac.entitlements(user.user_id, is_hub_admin=user.is_admin)
        return build_console_profile(
            ent,
            username=str(getattr(user, "username", "") or ""),
        )

    @router.get("/api/hub/rbac/catalog")
    def permission_catalog(user=Depends(require_user)) -> dict[str, Any]:
        _ = user
        return {
            "official_skills": list(OFFICIAL_SKILLS),
            "official_tools": list(OFFICIAL_TOOLS),
            "permission_examples": [
                "chat:use",
                "skill:use",
                "skill:use:*",
                "skill:use:koujing-xiezhuan",
                "tool:use",
                "tool:use:*",
                "tool:use:web_search",
                "tool:use:kb_search",
                "org_kb:use",
                "org_kb:write",
                "org_kb:manage",
                "org_skill:publish",
                "org_skill:manage",
                "rbac:manage",
                "quota:bypass",
            ],
            "permission_labels_zh": dict(PERMISSION_LABELS_ZH),
            "role_labels_zh": dict(ROLE_LABELS_ZH),
            "builtin_roles": BUILTIN_ROLES,
        }

    @router.get("/api/hub/admin/rbac/roles")
    def list_roles(user=Depends(require_admin)) -> dict[str, Any]:
        _require_rbac_manage(user)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            roles = store.list_roles(connection)
            connection.commit()
        return {"roles": roles}

    @router.post("/api/hub/admin/rbac/roles", status_code=201)
    def create_or_update_role(
        body: RoleBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _require_rbac_manage(user)
        if body.role_id in BUILTIN_ROLES:
            raise HTTPException(
                status_code=400,
                detail="系统角色由 BeeAgent 目录维护，请新建自定义角色",
            )
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            try:
                role = store.upsert_role(
                    connection,
                    role_id=body.role_id,
                    name=body.name,
                    description=body.description,
                    permissions=body.permissions,
                    is_system=False,
                )
            except Exception as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return role

    @router.delete("/api/hub/admin/rbac/roles/{role_id}", status_code=204)
    def remove_role(role_id: str, user=Depends(require_admin)) -> None:
        _require_rbac_manage(user)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            try:
                ok = store.delete_role(connection, role_id)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        if not ok:
            raise HTTPException(status_code=404, detail="role not found")

    @router.put("/api/hub/admin/rbac/users/{user_id}/roles")
    def put_user_roles(
        user_id: str,
        body: UserRolesBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _require_rbac_manage(user)
        # bee.operator is deprecated; block new assignments even for hub admin.
        forbidden = {"bee.operator"}
        bad = [rid for rid in (body.role_ids or []) if rid in forbidden]
        if bad:
            raise HTTPException(
                status_code=403,
                detail=(
                    "角色已弃用，不可再分配: "
                    f"{', '.join(bad)}；请用组织 member_role=admin"
                ),
            )
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            try:
                role_ids = store.set_user_roles(
                    connection,
                    user_id,
                    body.role_ids,
                    assigned_by=user.user_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return {"user_id": user_id, "role_ids": role_ids}

    @router.put("/api/hub/admin/rbac/users/{user_id}/overrides")
    def put_user_overrides(
        user_id: str,
        body: UserOverridesBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _require_rbac_manage(user)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            try:
                overrides = store.set_user_overrides(
                    connection,
                    user_id,
                    body.overrides,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return {"user_id": user_id, "overrides": overrides}

    @router.get("/api/hub/admin/rbac/users/{user_id}/entitlements")
    def admin_user_entitlements(
        user_id: str,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _require_rbac_manage(user)
        return rbac.entitlements(
            user_id,
            is_hub_admin=rbac.lookup_is_hub_admin(user_id),
        )

    @router.get("/api/hub/admin/rbac/users/{user_id}/quota")
    def get_quota(user_id: str, user=Depends(require_admin)) -> dict[str, Any]:
        _require_rbac_manage(user)
        ent = rbac.entitlements(user_id, is_hub_admin=False)
        return {
            "user_id": user_id,
            "quota": ent["quota"],
            "usage_today": ent["usage_today"],
            "usage_date": ent["usage_date"],
        }

    @router.put("/api/hub/admin/rbac/users/{user_id}/quota")
    def put_quota(
        user_id: str,
        body: UserQuotaBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _require_rbac_manage(user)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            row = store.set_user_quota(
                connection,
                user_id,
                daily_chat_limit=body.daily_chat_limit,
                daily_token_limit=body.daily_token_limit,
                inherit_org_defaults=body.inherit_org_defaults,
            )
            connection.commit()
        return row

    @router.get("/api/hub/admin/rbac/org-defaults")
    def get_org_defaults(user=Depends(require_admin)) -> dict[str, Any]:
        _require_rbac_manage(user)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            data = store.get_org_defaults(connection)
            connection.commit()
        return data

    @router.put("/api/hub/admin/rbac/org-defaults")
    def put_org_defaults(
        body: OrgDefaultsBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _require_rbac_manage(user)
        payload = {k: v for k, v in body.model_dump().items() if v is not None}
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            data = store.set_org_defaults(connection, payload)
            connection.commit()
        return data

    # --- Org-admin scoped RBAC (members of that org only) ---

    def _require_org_rbac(user, org_id: str):
        from ..authz import AuthzContext

        ent = rbac.entitlements(user.user_id, is_hub_admin=user.is_admin)
        ctx = AuthzContext.from_entitlements(
            user_id=user.user_id,
            is_admin=bool(user.is_admin),
            entitlements=ent,
        )
        if not ctx.can_manage_org_rbac(org_id):
            raise HTTPException(
                status_code=403,
                detail="需要本组织管理员或平台超管权限",
            )
        return ctx, ent

    def _assert_target_in_org(connection, *, org_id: str, user_id: str) -> None:
        from ..organizations import store as org_store

        org_store.ensure_organizations_schema(connection)
        if not org_store.user_is_org_member(
            connection,
            user_id=user_id,
            org_id=org_id,
        ):
            raise HTTPException(
                status_code=403,
                detail="目标用户不属于该组织",
            )
        row = connection.execute(
            "SELECT role FROM hub_users WHERE user_id = ? AND deleted_at IS NULL",
            (user_id,),
        ).fetchone()
        if row is not None and str(row["role"] or "") == "admin":
            raise HTTPException(
                status_code=403,
                detail="不能通过组织接口变更平台超管账号",
            )

    def _assert_assignable_roles(role_ids: list[str]) -> None:
        forbidden = {"bee.operator"}
        bad = [rid for rid in role_ids if rid in forbidden]
        if bad:
            raise HTTPException(
                status_code=403,
                detail=f"组织管理员不可分配角色: {', '.join(bad)}",
            )
        # Never allow granting hub-global manage via role paste of custom perms —
        # role catalog entries with rbac:manage / org_skill:manage still ok for
        # org-scoped operators; Hub admin identity cannot be granted here.

    @router.get("/api/hub/orgs/{org_id}/rbac/roles")
    def org_list_roles(
        org_id: str,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        _require_org_rbac(user, org_id)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            roles = [
                role
                for role in store.list_roles(connection)
                if str(role.get("role_id") or "") != "bee.operator"
            ]
            connection.commit()
        return {"org_id": org_id, "roles": roles}

    @router.get("/api/hub/orgs/{org_id}/rbac/users/{user_id}/entitlements")
    def org_user_entitlements(
        org_id: str,
        user_id: str,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        _require_org_rbac(user, org_id)
        with rbac._connect() as connection:
            _assert_target_in_org(connection, org_id=org_id, user_id=user_id)
            connection.commit()
        return rbac.entitlements(
            user_id,
            is_hub_admin=rbac.lookup_is_hub_admin(user_id),
        )

    @router.put("/api/hub/orgs/{org_id}/rbac/users/{user_id}/roles")
    def org_put_user_roles(
        org_id: str,
        user_id: str,
        body: UserRolesBody,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        _require_org_rbac(user, org_id)
        _assert_assignable_roles(list(body.role_ids or []))
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            _assert_target_in_org(connection, org_id=org_id, user_id=user_id)
            try:
                role_ids = store.set_user_roles(
                    connection,
                    user_id,
                    body.role_ids,
                    assigned_by=user.user_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return {"org_id": org_id, "user_id": user_id, "role_ids": role_ids}

    @router.put("/api/hub/orgs/{org_id}/rbac/users/{user_id}/overrides")
    def org_put_user_overrides(
        org_id: str,
        user_id: str,
        body: UserOverridesBody,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        _require_org_rbac(user, org_id)
        # Block org-admin from granting hub-global break-glass via overrides.
        blocked = {"*", "rbac:manage", "quota:bypass"}
        for item in body.overrides or []:
            perm = str((item or {}).get("permission") or "")
            effect = str((item or {}).get("effect") or "")
            if effect == "allow" and perm in blocked:
                raise HTTPException(
                    status_code=403,
                    detail=f"组织管理员不可授予权限: {perm}",
                )
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            _assert_target_in_org(connection, org_id=org_id, user_id=user_id)
            try:
                overrides = store.set_user_overrides(
                    connection,
                    user_id,
                    body.overrides,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return {"org_id": org_id, "user_id": user_id, "overrides": overrides}

    @router.get("/api/hub/orgs/{org_id}/quota-defaults")
    def org_get_quota_defaults(
        org_id: str,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        """Org-admin readable quota defaults for this business org."""
        _require_org_rbac(user, org_id)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            scoped = store.get_business_org_quota(connection, org_id)
            hub = store.get_org_defaults(connection)
            connection.commit()
        return {
            "org_id": org_id,
            "defaults": scoped
            or {
                **hub,
                "org_id": org_id,
                "inherited_from_hub": True,
            },
            "hub_defaults": hub,
        }

    @router.put("/api/hub/orgs/{org_id}/quota-defaults")
    def org_put_quota_defaults(
        org_id: str,
        body: OrgDefaultsBody,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        """Org-admin may set this org's daily chat/token defaults (no bypass)."""
        _require_org_rbac(user, org_id)
        payload = body.model_dump(exclude_none=True)
        with rbac._connect() as connection:
            store.ensure_rbac_schema(connection)
            try:
                defaults = store.set_business_org_quota(
                    connection,
                    org_id,
                    payload,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return {"org_id": org_id, "defaults": defaults}

    return router
