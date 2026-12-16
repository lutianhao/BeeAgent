# -*- coding: utf-8 -*-
"""Persistence for Hub product changelogs and per-user read markers."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hub_changelogs (
    changelog_id TEXT PRIMARY KEY,
    version TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    published_at TEXT,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hub_changelogs_status_published
    ON hub_changelogs(status, published_at);

CREATE TABLE IF NOT EXISTS hub_changelog_reads (
    user_id TEXT NOT NULL,
    changelog_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (user_id, changelog_id)
);

CREATE INDEX IF NOT EXISTS idx_hub_changelog_reads_user
    ON hub_changelog_reads(user_id);
"""


def ensure_changelogs_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(_SCHEMA_SQL)


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "changelog_id": str(row["changelog_id"]),
        "version": str(row["version"] or ""),
        "title": str(row["title"] or ""),
        "body": str(row["body"] or ""),
        "status": str(row["status"] or "draft"),
        "published_at": row["published_at"],
        "created_by": str(row["created_by"] or ""),
        "created_at": str(row["created_at"] or ""),
        "updated_at": str(row["updated_at"] or ""),
    }


def list_changelogs(
    connection: sqlite3.Connection,
    *,
    published_only: bool = True,
    limit: int = 50,
) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit or 50), 200))
    if published_only:
        rows = connection.execute(
            "SELECT * FROM hub_changelogs "
            "WHERE status = 'published' "
            "ORDER BY COALESCE(published_at, updated_at) DESC, changelog_id DESC "
            "LIMIT ?",
            (limit,),
        ).fetchall()
    else:
        rows = connection.execute(
            "SELECT * FROM hub_changelogs "
            "ORDER BY COALESCE(published_at, updated_at) DESC, changelog_id DESC "
            "LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_changelog(
    connection: sqlite3.Connection,
    changelog_id: str,
) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM hub_changelogs WHERE changelog_id = ? LIMIT 1",
        (changelog_id,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def latest_published(connection: sqlite3.Connection) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM hub_changelogs "
        "WHERE status = 'published' "
        "ORDER BY COALESCE(published_at, updated_at) DESC, changelog_id DESC "
        "LIMIT 1",
    ).fetchone()
    return _row_to_dict(row) if row else None


def create_changelog(
    connection: sqlite3.Connection,
    *,
    title: str,
    body: str,
    version: str = "",
    status: str = "draft",
    created_by: str = "",
    publish_now: bool = False,
) -> dict[str, Any]:
    now = utc_now()
    changelog_id = uuid.uuid4().hex
    st = "published" if publish_now else (status or "draft")
    if st not in {"draft", "published"}:
        st = "draft"
    published_at = now if st == "published" else None
    connection.execute(
        "INSERT INTO hub_changelogs("
        "changelog_id, version, title, body, status, published_at, "
        "created_by, created_at, updated_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            changelog_id,
            (version or "").strip(),
            (title or "").strip(),
            (body or "").strip(),
            st,
            published_at,
            (created_by or "").strip(),
            now,
            now,
        ),
    )
    item = get_changelog(connection, changelog_id)
    assert item is not None
    return item


def update_changelog(
    connection: sqlite3.Connection,
    changelog_id: str,
    *,
    title: str | None = None,
    body: str | None = None,
    version: str | None = None,
    status: str | None = None,
) -> dict[str, Any] | None:
    existing = get_changelog(connection, changelog_id)
    if existing is None:
        return None
    now = utc_now()
    next_title = existing["title"] if title is None else title.strip()
    next_body = existing["body"] if body is None else body.strip()
    next_version = (
        existing["version"] if version is None else version.strip()
    )
    next_status = existing["status"] if status is None else status.strip()
    if next_status not in {"draft", "published"}:
        next_status = existing["status"]
    published_at = existing.get("published_at")
    if next_status == "published" and not published_at:
        published_at = now
    if next_status == "draft":
        published_at = None
    connection.execute(
        "UPDATE hub_changelogs SET version = ?, title = ?, body = ?, "
        "status = ?, published_at = ?, updated_at = ? "
        "WHERE changelog_id = ?",
        (
            next_version,
            next_title,
            next_body,
            next_status,
            published_at,
            now,
            changelog_id,
        ),
    )
    return get_changelog(connection, changelog_id)


def mark_read(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    changelog_id: str,
) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO hub_changelog_reads("
        "user_id, changelog_id, read_at"
        ") VALUES (?, ?, ?)",
        (user_id, changelog_id, utc_now()),
    )


def is_read(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    changelog_id: str,
) -> bool:
    row = connection.execute(
        "SELECT 1 AS ok FROM hub_changelog_reads "
        "WHERE user_id = ? AND changelog_id = ? LIMIT 1",
        (user_id, changelog_id),
    ).fetchone()
    return row is not None


def count_published(connection: sqlite3.Connection) -> int:
    row = connection.execute(
        "SELECT COUNT(*) AS n FROM hub_changelogs WHERE status = 'published'",
    ).fetchone()
    return int(row["n"] if row else 0)
