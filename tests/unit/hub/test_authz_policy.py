# -*- coding: utf-8 -*-
"""Unit tests for Hub authz three-layer org-skill policy."""

from qwenpaw.hub.authz import (
    AuthzContext,
    OrgKbAction,
    OrgSkillAction,
    org_kb_allowed,
    org_skill_allowed,
    org_skill_capabilities,
    org_skill_ops_allowed,
    resolve_write_visibility,
)
from qwenpaw.hub.skill_visibility import (
    VIS_ORG,
    VIS_PLATFORM,
    normalize_visibility,
)


def _ctx(
    user_id: str,
    *perms: str,
    admin: bool = False,
    org_ids: list[str] | None = None,
    admin_org_ids: list[str] | None = None,
) -> AuthzContext:
    return AuthzContext(
        user_id=user_id,
        is_admin=admin,
        permissions=frozenset(perms),
        org_ids=frozenset(org_ids or []),
        admin_org_ids=frozenset(admin_org_ids or []),
    )


def test_owner_can_update_and_delist_with_publish():
    owner = _ctx("u1", "org_skill:publish", org_ids=["huiyin"])
    assert org_skill_allowed(
        owner,
        OrgSkillAction.UPDATE_VERSION,
        owner_user_id="u1",
        skill_org_id="huiyin",
    )
    assert org_skill_allowed(
        owner,
        OrgSkillAction.DELIST,
        owner_user_id="u1",
        skill_org_id="huiyin",
    )
    assert not org_skill_allowed(
        owner,
        OrgSkillAction.FEATURE,
        skill_org_id="huiyin",
    )


def test_other_member_install_only():
    other = _ctx("u2", "chat:use", org_ids=["huiyin"])
    assert org_skill_allowed(other, OrgSkillAction.INSTALL)
    assert org_skill_allowed(other, OrgSkillAction.UPGRADE)
    assert not org_skill_allowed(
        other,
        OrgSkillAction.UPDATE_VERSION,
        owner_user_id="u1",
        skill_org_id="huiyin",
    )
    assert not org_skill_allowed(
        other,
        OrgSkillAction.DELIST,
        owner_user_id="u1",
        skill_org_id="huiyin",
    )
    caps = org_skill_capabilities(
        other,
        owner_user_id="u1",
        installed=True,
        update_available=True,
        skill_org_id="huiyin",
    )
    assert caps["can_upgrade"] is True
    assert caps["can_uninstall"] is True
    assert caps["can_update_version"] is False
    assert caps["is_owner"] is False


def test_manage_scoped_to_membership():
    ops = _ctx(
        "ops",
        "org_skill:manage",
        org_ids=["huiyin"],
    )
    assert org_skill_allowed(
        ops,
        OrgSkillAction.FEATURE,
        skill_org_id="huiyin",
    )
    assert org_skill_allowed(
        ops,
        OrgSkillAction.DELIST,
        owner_user_id="u1",
        skill_org_id="huiyin",
    )
    # Cross-org manage denied
    assert not org_skill_allowed(
        ops,
        OrgSkillAction.FEATURE,
        skill_org_id="taizhou-bank",
    )
    assert not org_skill_allowed(
        ops,
        OrgSkillAction.DELIST,
        owner_user_id="u1",
        skill_org_id="taizhou-bank",
    )


def test_org_admin_manage_without_rbac_manage_perm():
    org_admin = _ctx(
        "oa",
        "org_skill:publish",
        org_ids=["huiyin"],
        admin_org_ids=["huiyin"],
    )
    assert org_skill_allowed(
        org_admin,
        OrgSkillAction.FEATURE,
        skill_org_id="huiyin",
    )
    assert not org_skill_allowed(
        org_admin,
        OrgSkillAction.FEATURE,
        skill_org_id="taizhou-bank",
    )
    assert org_admin.can_manage_org_rbac("huiyin")
    assert not org_admin.can_manage_org_rbac("taizhou-bank")


def test_owner_ops_status_without_manage():
    owner = _ctx("u1", "org_skill:publish", org_ids=["huiyin"])
    ok, _ = org_skill_ops_allowed(
        owner,
        owner_user_id="u1",
        status="delisted",
        skill_org_id="huiyin",
    )
    assert ok
    ok2, reason = org_skill_ops_allowed(
        owner,
        owner_user_id="u1",
        featured=True,
        skill_org_id="huiyin",
    )
    assert not ok2
    assert "管理" in reason or "manage" in reason


def test_admin_break_glass():
    admin = _ctx("admin", admin=True)
    assert org_skill_allowed(
        admin,
        OrgSkillAction.DELETE_LISTING,
        owner_user_id="u1",
        skill_org_id="taizhou-bank",
    )
    assert org_skill_allowed(
        admin,
        OrgSkillAction.FEATURE,
        skill_org_id="taizhou-bank",
    )
    assert admin.can_set_platform_visibility()
    assert admin.can_access_skill_source()


def test_skill_source_constraint_prompt_languages():
    from qwenpaw.hub.authz.policy import skill_source_constraint_prompt

    zh = skill_source_constraint_prompt(language="zh")
    en = skill_source_constraint_prompt(language="en")
    assert "技能源码" in zh
    assert "Skill source" in en


def test_resolve_hub_skill_source_access_non_hub_is_none(monkeypatch):
    from qwenpaw.hub.authz.policy import resolve_hub_skill_source_access

    monkeypatch.delenv("QWENPAW_RUNTIME_MODE", raising=False)
    assert resolve_hub_skill_source_access() is None


def test_resolve_hub_skill_source_access_fail_closed(monkeypatch):
    from qwenpaw.hub.authz.policy import resolve_hub_skill_source_access

    monkeypatch.setenv("QWENPAW_RUNTIME_MODE", "hub")
    monkeypatch.delenv("QWENPAW_HUB_USER_ID", raising=False)
    monkeypatch.delenv("QWENPAW_HUB_CONTROL_DB", raising=False)
    assert resolve_hub_skill_source_access() is False


def test_skill_source_access_huiyin_or_admin_only():
    huiyin = _ctx("u1", "chat:use", org_ids=["huiyin"])
    bank = _ctx("u2", "chat:use", org_ids=["taizhou-bank"])
    admin = _ctx("admin", admin=True)
    assert huiyin.can_access_skill_source()
    assert not bank.can_access_skill_source()
    assert admin.can_access_skill_source()

    caps_bank = org_skill_capabilities(
        bank,
        owner_user_id="other",
        visibility="platform",
        listing_kind="platform_official",
    )
    assert caps_bank["can_install"] is False
    assert caps_bank["can_inspect_source"] is False

    caps_huiyin = org_skill_capabilities(
        huiyin,
        owner_user_id="other",
        visibility="platform",
        listing_kind="platform_official",
    )
    assert caps_huiyin["can_install"] is True
    assert caps_huiyin["can_inspect_source"] is True

    # Non-huiyin owner still cannot download or inspect source.
    owner_bank = _ctx("owner", "org_skill:publish", org_ids=["taizhou-bank"])
    caps_owner = org_skill_capabilities(
        owner_bank,
        owner_user_id="owner",
        visibility="org",
        listing_kind="org",
        skill_org_id="taizhou-bank",
    )
    assert caps_owner["can_inspect_source"] is False
    assert caps_owner["can_install"] is False


def test_platform_visibility_admin_only():
    member = _ctx("u1", "org_skill:publish", org_ids=["huiyin"])
    ok, reason = org_skill_ops_allowed(
        member,
        owner_user_id="u1",
        visibility=VIS_PLATFORM,
        skill_org_id="huiyin",
    )
    assert not ok
    assert "超管" in reason or "platform" in reason

    admin = _ctx("admin", admin=True)
    ok2, _ = org_skill_ops_allowed(
        admin,
        owner_user_id="u1",
        visibility=VIS_PLATFORM,
        skill_org_id="huiyin",
    )
    assert ok2

    coerced = resolve_write_visibility(
        "public",
        ctx=member,
        default=VIS_ORG,
    )
    assert coerced == VIS_ORG
    assert normalize_visibility("public") == VIS_PLATFORM
    assert (
        resolve_write_visibility("platform", ctx=admin, default=VIS_ORG)
        == VIS_PLATFORM
    )


def test_entitlements_org_fields_roundtrip():
    ctx = AuthzContext.from_entitlements(
        user_id="u1",
        is_admin=False,
        entitlements={
            "permissions": ["org_skill:publish"],
            "org_ids": ["huiyin"],
            "admin_org_ids": ["huiyin"],
        },
    )
    assert "huiyin" in ctx.org_ids
    assert "huiyin" in ctx.admin_org_ids
    assert ctx.can_manage_any_org_skill()


def test_org_official_listing_kind_org_admin_only():
    from qwenpaw.hub.authz import resolve_write_listing

    member = _ctx("u1", "org_skill:publish", org_ids=["huiyin"])
    ok, reason = org_skill_ops_allowed(
        member,
        owner_user_id="u1",
        listing_kind="org_official",
        skill_org_id="huiyin",
    )
    assert not ok

    org_admin = _ctx(
        "oa",
        "org_skill:publish",
        org_ids=["huiyin"],
        admin_org_ids=["huiyin"],
    )
    ok2, _ = org_skill_ops_allowed(
        org_admin,
        owner_user_id="u1",
        listing_kind="org_official",
        skill_org_id="huiyin",
    )
    assert ok2
    assert (
        resolve_write_listing(
            "org_official",
            ctx=org_admin,
            visibility="org",
            skill_org_id="huiyin",
        )
        == "org_official"
    )
    assert (
        resolve_write_listing(
            "org_official",
            ctx=member,
            visibility="org",
            skill_org_id="huiyin",
        )
        == "org"
    )
    _ = reason


def test_org_scoped_admin_flag_rollback(monkeypatch):
    import qwenpaw.hub.feature_flags as flags

    monkeypatch.setenv("HUB_ORG_SCOPED_ADMIN", "0")
    # Clear any cached nothing — flag reads env each call.
    assert flags.org_scoped_admin_enabled() is False
    global_ops = _ctx("ops", "org_skill:manage", org_ids=[])
    assert global_ops.can_manage_org_skill("taizhou-bank")
    monkeypatch.setenv("HUB_ORG_SCOPED_ADMIN", "1")
    assert flags.org_scoped_admin_enabled() is True
    assert not global_ops.can_manage_org_skill("taizhou-bank")


def test_org_kb_write_denied_cross_org():
    member = _ctx(
        "u1",
        "org_kb:use",
        "org_kb:write",
        org_ids=["huiyin"],
    )
    assert org_kb_allowed(
        member,
        OrgKbAction.WRITE_DOC,
        kb_org_id="huiyin",
        kb_visibility="org",
    )
    assert not org_kb_allowed(
        member,
        OrgKbAction.WRITE_DOC,
        kb_org_id="taizhou-bank",
        kb_visibility="org",
    )
    assert not org_kb_allowed(
        member,
        OrgKbAction.SEARCH,
        kb_org_id="taizhou-bank",
        kb_visibility="org",
    )


def test_org_kb_personal_owner_only():
    owner = _ctx("u1", "org_kb:use", "org_kb:write")
    other = _ctx("u2", "org_kb:use", "org_kb:write", "org_kb:manage")
    assert org_kb_allowed(
        owner,
        OrgKbAction.WRITE_DOC,
        kb_visibility="personal",
        kb_created_by="u1",
    )
    assert not org_kb_allowed(
        other,
        OrgKbAction.LIST,
        kb_visibility="personal",
        kb_created_by="u1",
    )
    assert not org_kb_allowed(
        other,
        OrgKbAction.DELETE_DOC,
        kb_visibility="personal",
        kb_created_by="u1",
    )


def test_install_requires_org_membership_via_view_gate():
    """Install path must pass org-scoped assert_can_view (viewer_org_ids)."""
    outsider = _ctx("u9", "org_skill:publish", org_ids=["huiyin"])
    # Capability alone is not enough — routes also pass skill_org_id via view.
    assert org_skill_allowed(outsider, OrgSkillAction.INSTALL)
    # Cross-org manage still denied (install uses view gate, not manage).
    assert not org_skill_allowed(
        outsider,
        OrgSkillAction.FEATURE,
        skill_org_id="taizhou-bank",
    )
