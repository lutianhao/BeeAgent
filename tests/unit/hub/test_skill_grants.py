# -*- coding: utf-8 -*-
"""Unit tests for platform-official skill → org grants contract."""

from __future__ import annotations

import sqlite3

from qwenpaw.hub.skill_grants import store


def _con() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    store.ensure_skill_grants_schema(connection)
    return connection


def test_no_grants_means_platform_wide():
    con = _con()
    keys = ["koujing-xiezhuan", "shuju-chuli"]
    assert store.filter_skill_keys_for_orgs(
        con,
        keys,
        org_ids=["taizhou-bank"],
        is_hub_admin=False,
    ) == keys


def test_explicit_grants_restrict_to_listed_orgs():
    con = _con()
    store.replace_grants_for_skill(
        con,
        skill_key="shuju-chuli",
        org_ids=["huiyin"],
        granted_by="admin",
    )
    keys = ["koujing-xiezhuan", "shuju-chuli", "yuqing-yanpan"]
    huiyin = store.filter_skill_keys_for_orgs(
        con,
        keys,
        org_ids=["huiyin"],
        is_hub_admin=False,
    )
    tz = store.filter_skill_keys_for_orgs(
        con,
        keys,
        org_ids=["taizhou-bank"],
        is_hub_admin=False,
    )
    assert huiyin == keys
    assert tz == ["koujing-xiezhuan", "yuqing-yanpan"]


def test_hub_admin_bypasses_grants():
    con = _con()
    store.replace_grants_for_skill(
        con,
        skill_key="shuju-chuli",
        org_ids=["huiyin"],
    )
    keys = ["shuju-chuli"]
    assert store.filter_skill_keys_for_orgs(
        con,
        keys,
        org_ids=[],
        is_hub_admin=True,
    ) == keys


def test_empty_replace_clears_to_platform_wide():
    con = _con()
    store.replace_grants_for_skill(
        con,
        skill_key="shuju-chuli",
        org_ids=["huiyin"],
    )
    store.replace_grants_for_skill(
        con,
        skill_key="shuju-chuli",
        org_ids=[],
    )
    assert store.list_grants(con, skill_key="shuju-chuli") == []
    assert store.filter_skill_keys_for_orgs(
        con,
        ["shuju-chuli"],
        org_ids=["taizhou-bank"],
        is_hub_admin=False,
    ) == ["shuju-chuli"]
