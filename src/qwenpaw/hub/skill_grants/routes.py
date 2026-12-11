# -*- coding: utf-8 -*-
"""Hub-admin APIs for platform-official skill → organization grants."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .service import SkillGrantsService


class SkillOrgGrantsBody(BaseModel):
    skill_key: str = Field(min_length=1, max_length=128)
    org_ids: list[str] = Field(default_factory=list)


def skill_grants_router(
    grants: SkillGrantsService,
    require_admin: Callable,
    *,
    require_rbac_manage: Callable | None = None,
) -> APIRouter:
    router = APIRouter(tags=["beeagent-skill-grants"])

    def _gate(user) -> Any:
        if require_rbac_manage is not None:
            return require_rbac_manage(user)
        return user

    @router.get("/api/hub/admin/skill-org-grants")
    def admin_list_grants(
        skill_key: str | None = None,
        org_id: str | None = None,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _gate(user)
        if skill_key or org_id:
            return {
                "grants": grants.list_grants(
                    skill_key=skill_key,
                    org_id=org_id,
                ),
            }
        return grants.catalog_with_grants()

    @router.put("/api/hub/admin/skill-org-grants")
    def admin_put_grants(
        body: SkillOrgGrantsBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _gate(user)
        try:
            return grants.set_grants(
                skill_key=body.skill_key,
                org_ids=list(body.org_ids or []),
                granted_by=str(getattr(user, "user_id", "") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
