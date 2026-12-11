# -*- coding: utf-8 -*-
"""Org KB listing visibility: personal vs org scoping."""

from __future__ import annotations

import sqlite3
import uuid

from qwenpaw.hub.org_kb import store as kb_store


def _conn() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    kb_store.ensure_org_kb_schema(connection)
    return connection


def test_list_kbs_personal_only_for_creator():
    connection = _conn()
    mine = kb_store.create_kb(
        connection,
        kb_id=uuid.uuid4().hex,
        slug="my-notes",
        name="我的笔记",
        kb_type="other",
        description="",
        visibility="personal",
        created_by="u1",
        org_id="",
    )
    kb_store.create_kb(
        connection,
        kb_id=uuid.uuid4().hex,
        slug="their-notes",
        name="别人的笔记",
        kb_type="other",
        description="",
        visibility="personal",
        created_by="u2",
        org_id="",
    )
    connection.commit()

    visible = kb_store.list_kbs(
        connection,
        viewer_org_ids=["huiyin"],
        viewer_user_id="u1",
    )
    ids = {item["kb_id"] for item in visible}
    assert mine["kb_id"] in ids
    assert not any(
        item["visibility"] == "personal" and item["created_by"] == "u2"
        for item in visible
    )


def test_list_kbs_org_scoped_hides_other_org():
    connection = _conn()
    home = kb_store.create_kb(
        connection,
        kb_id=uuid.uuid4().hex,
        slug="huiyin-kb",
        name="汇银库",
        kb_type="koujing",
        description="",
        visibility="org",
        created_by="u1",
        org_id="huiyin",
    )
    kb_store.create_kb(
        connection,
        kb_id=uuid.uuid4().hex,
        slug="tz-kb",
        name="台州库",
        kb_type="koujing",
        description="",
        visibility="org",
        created_by="u9",
        org_id="taizhou-bank",
    )
    connection.commit()

    visible = kb_store.list_kbs(
        connection,
        viewer_org_ids=["huiyin"],
        viewer_user_id="u1",
    )
    ids = {item["kb_id"] for item in visible}
    assert home["kb_id"] in ids
    assert not any(item["org_id"] == "taizhou-bank" for item in visible)
