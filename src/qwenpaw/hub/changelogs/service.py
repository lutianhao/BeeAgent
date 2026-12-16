# -*- coding: utf-8 -*-
"""Hub product changelog service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..database import connect_hub_database
from . import store

_SEED_TITLE = "小蜜蜂 / 新AI 更新说明（2026-12-15）"
_SEED_BODY = """一、对话体验
1. 对话里的表格和长代码优先在气泡内自动换行，减少左右横拉才能看完的情况
2. 会话附件/交付物点击即可下载，路径更稳；大文件改为浏览器直接保存，下载更快
3. 模型长时间思考时，减少因等待超时中断的情况

二、技能与权限
1. 技能下载和源码查看加严：仅汇银组织成员和管理员可下载技能包、查看技能内部细节；其他用户不可下载，详情中的源码/文件清单会隐藏
2. 对无权限用户，助手也会按策略拒绝协助导出或复述技能源码
3. 技能市场安装后列表不再强制滚回顶部，可继续在当前位置操作

三、上传与系统
1. 已放宽上传体积限制，降低常见的大文件上传失败（如较大 xlsx）

四、说明（非服务问题）
个别账号出现「页面文字异常 / 刷新后又正常」，已确认为浏览器网页翻译导致的显示问题，不是服务故障。建议关闭浏览器对该站点的自动翻译。

使用前请强制刷新（Ctrl/Cmd + Shift + R）。如仍有异常，欢迎反馈具体页面和截图。
"""


class ChangelogsService:
    """Publish and read product update notes for Hub users."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> Any:
        return connect_hub_database(self.database_path)

    def ensure_schema(self) -> None:
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            if store.count_published(connection) == 0:
                store.create_changelog(
                    connection,
                    title=_SEED_TITLE,
                    body=_SEED_BODY,
                    version="2026-12-15",
                    created_by="system",
                    publish_now=True,
                )
            connection.commit()

    def list_for_user(self, *, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            items = store.list_changelogs(
                connection,
                published_only=True,
                limit=limit,
            )
            connection.commit()
        return items

    def list_admin(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            items = store.list_changelogs(
                connection,
                published_only=False,
                limit=limit,
            )
            connection.commit()
        return items

    def latest_for_user(self, *, user_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            item = store.latest_published(connection)
            if item is None:
                connection.commit()
                return None
            item["unseen"] = not store.is_read(
                connection,
                user_id=user_id,
                changelog_id=item["changelog_id"],
            )
            connection.commit()
        return item

    def mark_read(self, *, user_id: str, changelog_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            item = store.get_changelog(connection, changelog_id)
            if item is None or item.get("status") != "published":
                raise KeyError("changelog not found")
            store.mark_read(
                connection,
                user_id=user_id,
                changelog_id=changelog_id,
            )
            connection.commit()
        return {"ok": True, "changelog_id": changelog_id}

    def create(
        self,
        *,
        title: str,
        body: str,
        version: str = "",
        publish: bool = False,
        created_by: str = "",
    ) -> dict[str, Any]:
        title = (title or "").strip()
        body = (body or "").strip()
        if not title:
            raise ValueError("标题不能为空")
        if not body:
            raise ValueError("正文不能为空")
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            item = store.create_changelog(
                connection,
                title=title,
                body=body,
                version=version,
                created_by=created_by,
                publish_now=bool(publish),
            )
            connection.commit()
        return item

    def update(
        self,
        changelog_id: str,
        *,
        title: str | None = None,
        body: str | None = None,
        version: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as connection:
            store.ensure_changelogs_schema(connection)
            item = store.update_changelog(
                connection,
                changelog_id,
                title=title,
                body=body,
                version=version,
                status=status,
            )
            connection.commit()
        if item is None:
            raise KeyError("changelog not found")
        return item
