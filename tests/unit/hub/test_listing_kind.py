# -*- coding: utf-8 -*-
"""listing_kind helpers for org skill shelf."""

from qwenpaw.hub.listing_kind import (
    LISTING_ORG,
    LISTING_ORG_OFFICIAL,
    LISTING_PERSONAL,
    LISTING_PLATFORM_OFFICIAL,
    default_listing_kind,
    resolve_write_listing_kind,
)


def test_default_from_visibility():
    assert default_listing_kind("personal") == LISTING_PERSONAL
    assert default_listing_kind("org") == LISTING_ORG
    assert default_listing_kind("platform") == LISTING_PLATFORM_OFFICIAL
    assert default_listing_kind("public") == LISTING_PLATFORM_OFFICIAL


def test_resolve_gates():
    assert (
        resolve_write_listing_kind(
            "org_official",
            visibility="org",
            can_mark_org_official=True,
            can_mark_platform_official=False,
        )
        == LISTING_ORG_OFFICIAL
    )
    assert (
        resolve_write_listing_kind(
            "org_official",
            visibility="org",
            can_mark_org_official=False,
            can_mark_platform_official=False,
        )
        == LISTING_ORG
    )
    assert (
        resolve_write_listing_kind(
            None,
            visibility="personal",
            can_mark_org_official=True,
            can_mark_platform_official=True,
        )
        == LISTING_PERSONAL
    )
