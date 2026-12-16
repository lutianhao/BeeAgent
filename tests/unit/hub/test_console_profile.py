# -*- coding: utf-8 -*-
"""Console profile nav/feature derivation."""

from qwenpaw.hub.rbac.console_profile import build_console_profile


def test_member_hides_kb_without_perm():
    profile = build_console_profile(
        {
            "is_hub_admin": False,
            "permissions": ["chat:use", "skill:use:koujing-xiezhuan"],
            "org_ids": ["taizhou-bank"],
            "admin_org_ids": [],
        },
        username="tzbank",
    )
    assert profile["nav"]["mode"] == "member"
    assert "core.knowledge-base" in profile["nav"]["hide"]
    assert "core.workspace-group" in profile["nav"]["hide"]
    assert "core.knowledge-base" not in (profile["nav"]["show"] or [])
    assert profile["features"]["org_kb_use"] is False
    assert profile["features"]["platform_visibility"] is False
    assert profile["features"]["restricted_customer"] is True
    assert profile["features"]["skill_source_access"] is False


def test_member_keeps_workspace_with_tool_wildcard():
    profile = build_console_profile(
        {
            "is_hub_admin": False,
            "permissions": [
                "chat:use",
                "skill:use:*",
                "tool:use:*",
                "org_skill:publish",
            ],
            "org_ids": ["huiyin"],
            "admin_org_ids": [],
        },
        username="lutianhao",
    )
    assert "core.workspace-group" not in profile["nav"]["hide"]
    assert "core.workspace-group" in (profile["nav"]["show"] or [])
    assert profile["features"]["restricted_customer"] is False
    assert profile["features"]["skill_source_access"] is True


def test_org_admin_operator_mode():
    profile = build_console_profile(
        {
            "is_hub_admin": False,
            "permissions": [
                "chat:use",
                "org_skill:publish",
                "org_kb:use",
                "org_kb:write",
            ],
            "org_ids": ["huiyin"],
            "admin_org_ids": ["huiyin"],
        },
        username="dengshan",
    )
    assert profile["nav"]["mode"] == "operator"
    assert profile["features"]["org_governance"] is True
    assert profile["features"]["org_kb_use"] is True
    assert "core.knowledge-base" not in profile["nav"]["hide"]
    assert profile["features"]["skill_source_access"] is True


def test_hub_admin_shows_all():
    profile = build_console_profile(
        {
            "is_hub_admin": True,
            "permissions": ["*"],
            "org_ids": [],
            "admin_org_ids": [],
        },
        username="admin",
    )
    assert profile["nav"]["mode"] == "admin"
    assert profile["nav"]["show"] is None
    assert profile["features"]["hub_governance"] is True
    assert profile["features"]["platform_visibility"] is True
    assert profile["features"]["skill_source_access"] is True
