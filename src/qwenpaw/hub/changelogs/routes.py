# -*- coding: utf-8 -*-
"""HTTP routes for Hub product changelogs."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .service import ChangelogsService


class ChangelogCreateBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    version: str = Field(default="", max_length=64)
    publish: bool = False


class ChangelogUpdateBody(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, max_length=20000)
    version: str | None = Field(default=None, max_length=64)
    status: str | None = Field(default=None, max_length=16)


def changelogs_router(
    service: ChangelogsService,
    require_user: Callable,
    require_admin: Callable,
) -> APIRouter:
    router = APIRouter(tags=["beeagent-changelogs"])

    @router.get("/api/hub/changelogs")
    def list_published(
        limit: int = 50,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        _ = user
        return {"items": service.list_for_user(limit=limit)}

    @router.get("/api/hub/changelogs/latest")
    def latest_for_me(user=Depends(require_user)) -> dict[str, Any]:
        item = service.latest_for_user(user_id=str(user.user_id or ""))
        return {"item": item}

    @router.post("/api/hub/changelogs/{changelog_id}/read")
    def mark_read(
        changelog_id: str,
        user=Depends(require_user),
    ) -> dict[str, Any]:
        try:
            return service.mark_read(
                user_id=str(user.user_id or ""),
                changelog_id=changelog_id,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="更新日志不存在") from exc

    @router.get("/api/hub/admin/changelogs")
    def admin_list(
        limit: int = 100,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _ = user
        return {"items": service.list_admin(limit=limit)}

    @router.post("/api/hub/admin/changelogs", status_code=201)
    def admin_create(
        body: ChangelogCreateBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        try:
            return service.create(
                title=body.title,
                body=body.body,
                version=body.version,
                publish=body.publish,
                created_by=str(getattr(user, "user_id", "") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.patch("/api/hub/admin/changelogs/{changelog_id}")
    def admin_update(
        changelog_id: str,
        body: ChangelogUpdateBody,
        user=Depends(require_admin),
    ) -> dict[str, Any]:
        _ = user
        try:
            return service.update(
                changelog_id,
                title=body.title,
                body=body.body,
                version=body.version,
                status=body.status,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="更新日志不存在") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
