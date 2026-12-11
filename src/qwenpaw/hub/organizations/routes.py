# -*- coding: utf-8 -*-
"""Admin + org-admin + self APIs for Hub business organizations."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import HubUser
from ..authz import AuthzContext
from . import store


class OrgBody(BaseModel):
    org_id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=512)


class MemberBody(BaseModel):
    user_id: str = Field(default="", max_length=64)
    username: str = Field(default="", max_length=64)
    member_role: str = Field(default="member", max_length=16)


def organizations_router(
    *,
    database_path,
    require_user,
    require_admin,
    rbac=None,
) -> APIRouter:
    router = APIRouter(tags=["beeagent-organizations"])

    def _connect():
        import sqlite3

        connection = sqlite3.connect(
            str(database_path),
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _authz(user: HubUser) -> AuthzContext:
        if rbac is None:
            return AuthzContext(
                user_id=str(user.user_id or ""),
                is_admin=bool(user.is_admin),
                permissions=frozenset({"*"} if user.is_admin else set()),
            )
        ent = rbac.entitlements(user.user_id, is_hub_admin=bool(user.is_admin))
        return AuthzContext.from_entitlements(
            user_id=user.user_id,
            is_admin=bool(user.is_admin),
            entitlements=ent,
        )

    def _require_org_admin(user: HubUser, org_id: str) -> AuthzContext:
        ctx = _authz(user)
        if not ctx.can_manage_org_rbac(org_id):
            raise HTTPException(
                status_code=403,
                detail="需要本组织管理员或平台超管权限",
            )
        return ctx

    def _deny_hub_admin_target(connection, user_id: str) -> None:
        row = connection.execute(
            "SELECT role FROM hub_users WHERE user_id = ? AND deleted_at IS NULL",
            (user_id,),
        ).fetchone()
        if row is not None and str(row["role"] or "") == "admin":
            raise HTTPException(
                status_code=403,
                detail="不能通过组织接口变更平台超管账号",
            )

    @router.get("/api/hub/me/organizations")
    def my_organizations(user: HubUser = Depends(require_user)) -> dict[str, Any]:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            orgs = store.list_user_orgs(connection, user.user_id)
            connection.commit()
        return {"organizations": orgs}

    # --- Hub admin: full org CRUD ---

    @router.get("/api/hub/admin/organizations")
    def admin_list_orgs(
        _admin: HubUser = Depends(require_admin),
    ) -> dict[str, Any]:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            items = store.list_organizations(connection)
            connection.commit()
        return {"organizations": items}

    @router.post("/api/hub/admin/organizations", status_code=201)
    def admin_upsert_org(
        body: OrgBody,
        admin: HubUser = Depends(require_admin),
    ) -> dict[str, Any]:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            try:
                org = store.upsert_organization(
                    connection,
                    org_id=body.org_id,
                    name=body.name,
                    description=body.description,
                    created_by=admin.user_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return org

    @router.delete("/api/hub/admin/organizations/{org_id}", status_code=204)
    def admin_delete_org(
        org_id: str,
        _admin: HubUser = Depends(require_admin),
    ) -> None:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            ok = store.delete_organization(connection, org_id)
            connection.commit()
        if not ok:
            raise HTTPException(status_code=404, detail="organization not found")

    @router.get("/api/hub/admin/organizations/{org_id}/members")
    def admin_list_members(
        org_id: str,
        _admin: HubUser = Depends(require_admin),
    ) -> dict[str, Any]:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            if store.get_organization(connection, org_id) is None:
                raise HTTPException(status_code=404, detail="organization not found")
            members = store.list_members(connection, org_id)
            connection.commit()
        return {"org_id": org_id, "members": members}

    def _resolve_member_user_id(connection, body: MemberBody) -> str:
        user_id = (body.user_id or "").strip()
        username = (body.username or "").strip()
        if user_id:
            return user_id
        if not username:
            raise HTTPException(
                status_code=400,
                detail="请提供 user_id 或 username",
            )
        row = connection.execute(
            "SELECT user_id FROM hub_users "
            "WHERE username = ? AND deleted_at IS NULL",
            (username,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        return str(row["user_id"])

    @router.put("/api/hub/admin/organizations/{org_id}/members")
    def admin_set_member(
        org_id: str,
        body: MemberBody,
        admin: HubUser = Depends(require_admin),
    ) -> dict[str, Any]:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            try:
                member = store.set_member(
                    connection,
                    org_id=org_id,
                    user_id=_resolve_member_user_id(connection, body),
                    member_role=body.member_role,
                    assigned_by=admin.user_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return member

    @router.delete(
        "/api/hub/admin/organizations/{org_id}/members/{user_id}",
        status_code=204,
    )
    def admin_remove_member(
        org_id: str,
        user_id: str,
        _admin: HubUser = Depends(require_admin),
    ) -> None:
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            ok = store.remove_member(
                connection,
                org_id=org_id,
                user_id=user_id,
            )
            connection.commit()
        if not ok:
            raise HTTPException(status_code=404, detail="member not found")

    # --- Org admin: scoped member management ---

    @router.get("/api/hub/orgs/{org_id}/members")
    def org_list_members(
        org_id: str,
        user: HubUser = Depends(require_user),
    ) -> dict[str, Any]:
        _require_org_admin(user, org_id)
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            if store.get_organization(connection, org_id) is None:
                raise HTTPException(status_code=404, detail="organization not found")
            members = store.list_members(connection, org_id)
            connection.commit()
        return {"org_id": org_id, "members": members}

    @router.put("/api/hub/orgs/{org_id}/members")
    def org_set_member(
        org_id: str,
        body: MemberBody,
        user: HubUser = Depends(require_user),
    ) -> dict[str, Any]:
        _require_org_admin(user, org_id)
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            target_id = _resolve_member_user_id(connection, body)
            _deny_hub_admin_target(connection, target_id)
            # Org admin cannot appoint another Hub-level identity; member_role
            # admin/member is org-scoped only.
            try:
                member = store.set_member(
                    connection,
                    org_id=org_id,
                    user_id=target_id,
                    member_role=body.member_role,
                    assigned_by=user.user_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            connection.commit()
        return member

    @router.delete(
        "/api/hub/orgs/{org_id}/members/{user_id}",
        status_code=204,
    )
    def org_remove_member(
        org_id: str,
        user_id: str,
        user: HubUser = Depends(require_user),
    ) -> None:
        _require_org_admin(user, org_id)
        with _connect() as connection:
            store.ensure_organizations_schema(connection)
            _deny_hub_admin_target(connection, user_id)
            if not store.user_is_org_member(
                connection,
                user_id=user_id,
                org_id=org_id,
            ):
                raise HTTPException(status_code=404, detail="member not found")
            ok = store.remove_member(
                connection,
                org_id=org_id,
                user_id=user_id,
            )
            connection.commit()
        if not ok:
            raise HTTPException(status_code=404, detail="member not found")

    return router
