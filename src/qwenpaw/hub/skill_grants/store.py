# -*- coding: utf-8 -*-
"""Persistence for platform-official skill → organization grants.

Contract
--------
A *skill_key* is the stable official skill package name (same id used by
``OFFICIAL_SKILLS`` / runtime sync / ``skill:use:<name>``).

- If **no rows** exist for a skill_key → the skill is **platform-wide**: every
  organization may receive it (still gated by the user's RBAC ``skill:use``).
- If **one or more rows** exist → only members of the listed ``org_id`` values
  (plus Hub admin) may receive it in ``allowed_skills`` / official sync.

This is the org-axis of distribution. Capability (RBAC) remains the user-axis.
The two axes are independent and both must pass.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hub_skill_org_grants (
    skill_key TEXT NOT NULL,
    org_id TEXT NOT NULL,
    granted_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (skill_key, org_id)
);

CREATE INDEX IF NOT EXISTS idx_hub_skill_org_grants_org
    ON hub_skill_org_grants(org_id);

CREATE INDEX IF NOT EXISTS idx_hub_skill_org_grants_skill
    ON hub_skill_org_grants(skill_key);
"""


def ensure_skill_grants_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(_SCHEMA_SQL)


def list_grants(
    connection: sqlite3.Connection,
    *,
    skill_key: str | None = None,
    org_id: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if skill_key:
        clauses.append("skill_key = ?")
        params.append(skill_key.strip())
    if org_id:
        clauses.append("org_id = ?")
        params.append(org_id.strip())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = connection.execute(
        "SELECT skill_key, org_id, granted_by, created_at "
        f"FROM hub_skill_org_grants {where} "
        "ORDER BY skill_key, org_id",
        params,
    ).fetchall()
    return [
        {
            "skill_key": str(r["skill_key"]),
            "org_id": str(r["org_id"]),
            "granted_by": str(r["granted_by"] or ""),
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]


def grants_by_skill(
    connection: sqlite3.Connection,
) -> dict[str, set[str]]:
    """Map skill_key → set of org_ids that have an explicit grant."""
    rows = connection.execute(
        "SELECT skill_key, org_id FROM hub_skill_org_grants",
    ).fetchall()
    out: dict[str, set[str]] = {}
    for row in rows:
        out.setdefault(str(row["skill_key"]), set()).add(str(row["org_id"]))
    return out


def replace_grants_for_skill(
    connection: sqlite3.Connection,
    *,
    skill_key: str,
    org_ids: list[str],
    granted_by: str = "",
) -> list[str]:
    """Replace the full org grant set for one skill_key (empty = platform-wide)."""
    key = (skill_key or "").strip()
    if not key:
        raise ValueError("skill_key 不能为空")
    wanted = sorted(
        {
            oid.strip()
            for oid in org_ids
            if isinstance(oid, str) and oid.strip()
        },
    )
    connection.execute(
        "DELETE FROM hub_skill_org_grants WHERE skill_key = ?",
        (key,),
    )
    now = utc_now()
    for oid in wanted:
        connection.execute(
            "INSERT INTO hub_skill_org_grants("
            "skill_key, org_id, granted_by, created_at) "
            "VALUES (?, ?, ?, ?)",
            (key, oid, granted_by, now),
        )
    return wanted


def filter_skill_keys_for_orgs(
    connection: sqlite3.Connection,
    skill_keys: list[str],
    *,
    org_ids: list[str],
    is_hub_admin: bool,
) -> list[str]:
    """Apply the grant contract to a candidate skill_key list (order preserved)."""
    if is_hub_admin or not skill_keys:
        return list(skill_keys)
    grants = grants_by_skill(connection)
    if not grants:
        return list(skill_keys)
    member = {oid.strip() for oid in org_ids if oid and str(oid).strip()}
    out: list[str] = []
    for name in skill_keys:
        allowed_orgs = grants.get(name)
        if not allowed_orgs:
            # No grant rows → platform-wide.
            out.append(name)
            continue
        if member & allowed_orgs:
            out.append(name)
    return out
