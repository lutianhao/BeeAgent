# -*- coding: utf-8 -*-
"""Resolve platform-official skill distribution by organization."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from ..organizations import store as org_store
from ..rbac.catalog import OFFICIAL_SKILLS
from . import store


class SkillGrantsService:
    """Org-axis gate for official skill keys (pairs with RBAC capability)."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            check_same_thread=False,
            timeout=60.0,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def ensure_schema(self) -> None:
        with self._connect() as connection:
            store.ensure_skill_grants_schema(connection)
            connection.commit()

    def list_grants(
        self,
        *,
        skill_key: str | None = None,
        org_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._connect() as connection:
            store.ensure_skill_grants_schema(connection)
            items = store.list_grants(
                connection,
                skill_key=skill_key,
                org_id=org_id,
            )
            connection.commit()
        return items

    def set_grants(
        self,
        *,
        skill_key: str,
        org_ids: list[str],
        granted_by: str = "",
        validate_orgs: bool = True,
    ) -> dict[str, Any]:
        with self._connect() as connection:
            store.ensure_skill_grants_schema(connection)
            if validate_orgs and org_ids:
                org_store.ensure_organizations_schema(connection)
                known = {
                    o["org_id"] for o in org_store.list_organizations(connection)
                }
                unknown = [oid for oid in org_ids if oid not in known]
                if unknown:
                    raise ValueError(f"未知组织: {', '.join(unknown)}")
            if skill_key not in OFFICIAL_SKILLS:
                # Allow grants for known official catalog only (strict).
                raise ValueError(
                    f"skill_key 不在官方技能目录中: {skill_key}",
                )
            wanted = store.replace_grants_for_skill(
                connection,
                skill_key=skill_key,
                org_ids=org_ids,
                granted_by=granted_by,
            )
            connection.commit()
        return {
            "skill_key": skill_key,
            "org_ids": wanted,
            "scope": "orgs" if wanted else "platform",
        }

    def filter_for_user(
        self,
        skill_keys: list[str],
        *,
        org_ids: list[str],
        is_hub_admin: bool,
    ) -> list[str]:
        with self._connect() as connection:
            store.ensure_skill_grants_schema(connection)
            filtered = store.filter_skill_keys_for_orgs(
                connection,
                skill_keys,
                org_ids=org_ids,
                is_hub_admin=is_hub_admin,
            )
            connection.commit()
        return filtered

    def catalog_with_grants(self) -> dict[str, Any]:
        """Admin overview: every official skill + current grant orgs."""
        with self._connect() as connection:
            store.ensure_skill_grants_schema(connection)
            by_skill = store.grants_by_skill(connection)
            connection.commit()
        items = []
        for key in OFFICIAL_SKILLS:
            orgs = sorted(by_skill.get(key) or [])
            items.append(
                {
                    "skill_key": key,
                    "org_ids": orgs,
                    "scope": "orgs" if orgs else "platform",
                },
            )
        return {"official_skills": list(OFFICIAL_SKILLS), "items": items}
