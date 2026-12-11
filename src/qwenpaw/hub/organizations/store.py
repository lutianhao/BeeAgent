# -*- coding: utf-8 -*-
"""SQLite persistence for Hub business organizations (skill visibility scope)."""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


_ORG_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hub_organizations (
    org_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hub_org_members (
    org_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    member_role TEXT NOT NULL DEFAULT 'member'
        CHECK(member_role IN ('member', 'admin')),
    assigned_at TEXT NOT NULL,
    assigned_by TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (org_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_hub_org_members_user
    ON hub_org_members(user_id);
"""


def ensure_organizations_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(_SCHEMA_SQL)


def validate_org_id(org_id: str) -> str:
    value = (org_id or "").strip().lower()
    if not _ORG_ID_RE.match(value):
        raise ValueError(
            "org_id 须为 2–64 位小写字母开头，仅含 a-z / 0-9 / _ / -",
        )
    return value


def list_organizations(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT o.org_id, o.name, o.description, o.created_by, "
        "o.created_at, o.updated_at, "
        "COUNT(m.user_id) AS member_count "
        "FROM hub_organizations o "
        "LEFT JOIN hub_org_members m ON m.org_id = o.org_id "
        "GROUP BY o.org_id "
        "ORDER BY o.created_at ASC",
    ).fetchall()
    return [
        {
            "org_id": str(r["org_id"]),
            "name": str(r["name"]),
            "description": str(r["description"] or ""),
            "created_by": str(r["created_by"] or ""),
            "created_at": str(r["created_at"]),
            "updated_at": str(r["updated_at"]),
            "member_count": int(r["member_count"] or 0),
        }
        for r in rows
    ]


def get_organization(
    connection: sqlite3.Connection,
    org_id: str,
) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT org_id, name, description, created_by, created_at, updated_at "
        "FROM hub_organizations WHERE org_id = ?",
        (org_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "org_id": str(row["org_id"]),
        "name": str(row["name"]),
        "description": str(row["description"] or ""),
        "created_by": str(row["created_by"] or ""),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def upsert_organization(
    connection: sqlite3.Connection,
    *,
    org_id: str,
    name: str,
    description: str = "",
    created_by: str = "",
) -> dict[str, Any]:
    org_id = validate_org_id(org_id)
    name = (name or "").strip()
    if not name:
        raise ValueError("组织名称不能为空")
    description = (description or "").strip()
    now = utc_now()
    existing = get_organization(connection, org_id)
    if existing is None:
        connection.execute(
            "INSERT INTO hub_organizations("
            "org_id, name, description, created_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (org_id, name, description, created_by, now, now),
        )
    else:
        connection.execute(
            "UPDATE hub_organizations SET name = ?, description = ?, "
            "updated_at = ? WHERE org_id = ?",
            (name, description, now, org_id),
        )
    org = get_organization(connection, org_id)
    assert org is not None
    return org


def delete_organization(connection: sqlite3.Connection, org_id: str) -> bool:
    connection.execute(
        "DELETE FROM hub_org_members WHERE org_id = ?",
        (org_id,),
    )
    cur = connection.execute(
        "DELETE FROM hub_organizations WHERE org_id = ?",
        (org_id,),
    )
    return cur.rowcount > 0


def list_members(
    connection: sqlite3.Connection,
    org_id: str,
) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT m.org_id, m.user_id, m.member_role, m.assigned_at, "
        "m.assigned_by, u.username "
        "FROM hub_org_members m "
        "LEFT JOIN hub_users u ON u.user_id = m.user_id "
        "WHERE m.org_id = ? "
        "ORDER BY m.member_role DESC, u.username COLLATE NOCASE",
        (org_id,),
    ).fetchall()
    return [
        {
            "org_id": str(r["org_id"]),
            "user_id": str(r["user_id"]),
            "username": str(r["username"] or ""),
            "member_role": str(r["member_role"]),
            "assigned_at": str(r["assigned_at"]),
            "assigned_by": str(r["assigned_by"] or ""),
        }
        for r in rows
    ]


def set_member(
    connection: sqlite3.Connection,
    *,
    org_id: str,
    user_id: str,
    member_role: str = "member",
    assigned_by: str = "",
) -> dict[str, Any]:
    if get_organization(connection, org_id) is None:
        raise ValueError(f"Unknown organization: {org_id}")
    user = connection.execute(
        "SELECT user_id, username FROM hub_users "
        "WHERE user_id = ? AND deleted_at IS NULL",
        (user_id,),
    ).fetchone()
    if user is None:
        raise ValueError("User not found")
    role = (member_role or "member").strip().lower()
    if role not in {"member", "admin"}:
        raise ValueError("member_role 只能是 member 或 admin")
    now = utc_now()
    connection.execute(
        "INSERT INTO hub_org_members("
        "org_id, user_id, member_role, assigned_at, assigned_by) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(org_id, user_id) DO UPDATE SET "
        "member_role = excluded.member_role, "
        "assigned_at = excluded.assigned_at, "
        "assigned_by = excluded.assigned_by",
        (org_id, user_id, role, now, assigned_by),
    )
    return {
        "org_id": org_id,
        "user_id": user_id,
        "username": str(user["username"]),
        "member_role": role,
        "assigned_at": now,
        "assigned_by": assigned_by,
    }


def remove_member(
    connection: sqlite3.Connection,
    *,
    org_id: str,
    user_id: str,
) -> bool:
    cur = connection.execute(
        "DELETE FROM hub_org_members WHERE org_id = ? AND user_id = ?",
        (org_id, user_id),
    )
    return cur.rowcount > 0


def list_user_orgs(
    connection: sqlite3.Connection,
    user_id: str,
) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT o.org_id, o.name, o.description, m.member_role, m.assigned_at "
        "FROM hub_org_members m "
        "JOIN hub_organizations o ON o.org_id = m.org_id "
        "WHERE m.user_id = ? "
        "ORDER BY o.name COLLATE NOCASE",
        (user_id,),
    ).fetchall()
    return [
        {
            "org_id": str(r["org_id"]),
            "name": str(r["name"]),
            "description": str(r["description"] or ""),
            "member_role": str(r["member_role"]),
            "assigned_at": str(r["assigned_at"]),
        }
        for r in rows
    ]


def user_org_ids(connection: sqlite3.Connection, user_id: str) -> list[str]:
    return [item["org_id"] for item in list_user_orgs(connection, user_id)]


def user_admin_org_ids(connection: sqlite3.Connection, user_id: str) -> list[str]:
    return [
        item["org_id"]
        for item in list_user_orgs(connection, user_id)
        if str(item.get("member_role") or "") == "admin"
    ]


def user_is_org_member(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    org_id: str,
) -> bool:
    if not org_id:
        return False
    row = connection.execute(
        "SELECT 1 FROM hub_org_members WHERE org_id = ? AND user_id = ?",
        (org_id, user_id),
    ).fetchone()
    return row is not None


def user_is_org_admin(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    org_id: str,
) -> bool:
    if not org_id:
        return False
    row = connection.execute(
        "SELECT 1 FROM hub_org_members "
        "WHERE org_id = ? AND user_id = ? AND member_role = 'admin'",
        (org_id, user_id),
    ).fetchone()
    return row is not None


def new_org_id_from_name(name: str) -> str:
    """Suggest a slug; caller may override."""
    base = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    base = base[:40] or "org"
    if not base[0].isalpha():
        base = f"org-{base}"
    return f"{base}-{uuid.uuid4().hex[:6]}"
